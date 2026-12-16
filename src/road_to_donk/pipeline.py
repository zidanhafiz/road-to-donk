"""Ingest one demo: decompress -> parse (needs the .dem) -> analyze: visibility -> engagement -> metrics -> store
(from the stored parse tables only, see config.ANALYSIS_VERSION)."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

import polars as pl
import zstandard as zstd
from awpy import VisibilityChecker

from road_to_donk import config, store
from road_to_donk.config import DEMOS_DIR, PLAYERS
from road_to_donk import deaths as deaths_mod
from road_to_donk import snapshots
from road_to_donk.engagement import build_engagements, label
from road_to_donk.metrics import engagement_metrics
from road_to_donk.parse import demo_id_from_path, parse_demo
from road_to_donk.visibility import build_pairs, build_seen_by

_checkers: dict[str, VisibilityChecker] = {}


def decompress(src: Path) -> Path:
    """x.dem.zst -> x.dem di folder yang sama (dilewati bila sudah ada)."""
    dst = src.with_suffix("")
    if dst.exists() and dst.stat().st_size > 0:
        return dst
    tmp = dst.with_suffix(".dem.part")
    with src.open("rb") as fi, tmp.open("wb") as fo:
        zstd.ZstdDecompressor().copy_stream(fi, fo, read_size=1 << 22, write_size=1 << 22)
    tmp.replace(dst)
    return dst


def discover(root: Path = DEMOS_DIR) -> list[Path]:
    """Semua demo di bawah root (rekursif), satu file per demo_id; .dem diutamakan atas .zst."""
    found: dict[str, Path] = {}
    for p in sorted(root.rglob("*.dem")) + sorted(root.rglob("*.dem.zst")):
        found.setdefault(demo_id_from_path(p), p)
    return list(found.values())


def _checker(map_name: str) -> VisibilityChecker:
    if map_name not in _checkers:
        _checkers[map_name] = VisibilityChecker(map_name)
    return _checkers[map_name]


def ingest(path: Path, players: list[str] | None = None, source: str | None = None,
           force: bool = False, log=print) -> str:
    """Process one demo file: parse it unless its parse tables are current, then `analyze`.

    Idempotent: a demo whose parse and analysis are current for the wanted players is skipped.
    players: keys of config.PLAYERS; default = every target player in the demo.
    Returns a short status line to print (starting with "<demo_id>: ", read by jobs.py).
    """
    demo_id = demo_id_from_path(path)
    meta = None if force else store.read_meta(demo_id)
    tables = None
    if not (store.parse_current(meta) and (source is None or meta["source"] == source)):
        meta, tables = _parse(path, demo_id, source, log)
    return analyze(demo_id, players=players, meta=meta, tables=tables, force=force, log=log)


def _parse(path: Path, demo_id: str, source: str | None, log) -> tuple[dict, dict[str, pl.DataFrame]]:
    """Parse the .dem (or .dem.zst) and write the demo tables, meta.json (no analysis yet) and snapshots."""
    t0 = time.time()
    # A demo holds no date; the original .zst's mtime = download time (approximate match order)
    zst = path if path.suffix == ".zst" else path.with_name(path.name + ".zst")
    src = zst if zst.exists() else path
    file_time = datetime.fromtimestamp(src.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    if path.suffix == ".zst":
        log(f"{demo_id}: dekompresi {path.name}")
        path = decompress(path)
    log(f"{demo_id}: parse {path.name}")
    pd = parse_demo(path, source=source, file_time=file_time)
    store.write_demo_tables(demo_id, pd.tables)
    meta = {**pd.meta(), "parse_version": config.PARSE_VERSION, "analysis_version": None, "players_done": []}
    store.write_meta(demo_id, meta)
    snapshots.build_for_demo(demo_id, meta=meta, tables=pd.tables)  # Phase 7 G1, ~0.5 s per demo
    log(f"{demo_id}: parse selesai ({time.time() - t0:.0f}s), {meta['map_name']}, "
        f"sumber={meta['source']}, target={meta['targets']}")
    return meta, pd.tables


def analyze(demo_id: str, players: list[str] | None = None, meta: dict | None = None,
            tables: dict[str, pl.DataFrame] | None = None, force: bool = False, log=print) -> str:
    """Per player visibility, engagements, metrics and deaths, from the stored parse tables only
    (no .dem needed; config.ANALYSIS_VERSION).

    An analysis from an older version is redone for every wanted player; a current one only for the
    players it misses (all of them with force). Raises ValueError when the demo is not parsed or its
    parse tables are older than config.MIN_PARSE_VERSION.
    """
    meta = meta or store.read_meta(demo_id)
    if not meta:
        raise ValueError(f"{demo_id}: belum di-parse (tidak ada meta.json)")
    if not store.can_analyze(meta):
        raise ValueError(f"{demo_id}: tabel parse versi {store.parse_version(meta)} lebih tua dari "
                         f"MIN_PARSE_VERSION {config.MIN_PARSE_VERSION}; perlu file demo untuk di-parse ulang")
    wanted = players or meta["targets"]
    if not wanted:
        return f"{demo_id}: tidak ada pemain target di demo ini"
    for key in wanted:
        if key not in meta["targets"]:
            raise ValueError(f"{key} tidak ada di demo {demo_id} (target: {meta['targets']})")
    if not store.is_current(meta):
        # older analysis: its players count as not done; meta is written after the first one is redone
        meta = {**meta, "analysis_version": config.ANALYSIS_VERSION, "players_done": []}
    done = [] if force else meta.get("players_done", [])
    missing = [p for p in wanted if p not in done]
    if not missing:
        return f"{demo_id}: dilewati (sudah diproses: {', '.join(wanted)})"
    tables = tables or store.read_demo_tables(demo_id)

    slots = {int(k): v for k, v in meta["slots"].items()}
    roster = {int(k): v for k, v in meta["roster"].items()}
    for key in missing:
        t0 = time.time()
        sid = PLAYERS[key].steamid
        pairs = build_pairs(tables["ticks"], sid, slots[sid], _checker(meta["map_name"]), tables["smokes"])
        seen_by = build_seen_by(tables["ticks"], sid, _checker(meta["map_name"]), tables["smokes"])
        eng = build_engagements(pairs, tables["kills"], tables["damages"], tables["shots"], seen_by=seen_by,
                                target_steamid=sid, tick_rate=meta["tick_rate"])
        eng = label(eng, demo_id=demo_id, source=meta["source"], map_name=meta["map_name"],
                    player=key, player_steamid=sid, roster=roster)
        met = engagement_metrics(eng, meta["tick_rate"])
        dth = deaths_mod.build_deaths(
            player_steamid=sid, kills=tables["kills"], ticks=tables["ticks"], shots=tables["shots"],
            blinds=tables["blinds"], rounds=tables["rounds"], eng=eng, seen_by=seen_by, tick_rate=meta["tick_rate"],
        )
        dth = deaths_mod.label(dth, demo_id=demo_id, source=meta["source"], map_name=meta["map_name"], player=key)
        store.write_player_table(demo_id, "pairs", key, pairs)
        store.write_player_table(demo_id, "engagements", key, eng)
        store.write_player_table(demo_id, "metrics", key, met)
        store.write_player_table(demo_id, "seen_by", key, seen_by)
        store.write_player_table(demo_id, "deaths", key, dth)
        meta["players_done"] = sorted(set(meta.get("players_done", [])) | {key})
        store.write_meta(demo_id, meta)
        log(f"{demo_id}: {key} -> {eng.height} engagement, "
            f"{eng.filter(pl.col('engaged')).height} engaged, {dth.height} kematian ({time.time() - t0:.0f}s)")
    return f"{demo_id}: selesai ({', '.join(missing)})"

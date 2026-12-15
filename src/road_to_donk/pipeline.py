"""Ingest satu demo: dekompresi -> parse -> visibility -> engagement -> metrik -> simpan."""

from __future__ import annotations

import time
from pathlib import Path

import polars as pl
import zstandard as zstd
from awpy import VisibilityChecker

from road_to_donk import store
from road_to_donk.config import DEMOS_DIR, PIPELINE_VERSION, PLAYERS
from road_to_donk.engagement import build_engagements, label
from road_to_donk.metrics import engagement_metrics
from road_to_donk.parse import demo_id_from_path, parse_demo
from road_to_donk.visibility import build_pairs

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
    """Proses satu demo. Idempoten: pemain yang sudah selesai di versi pipeline ini dilewati.

    players: key di config.PLAYERS; default = semua pemain target yang ada di demo.
    Mengembalikan status singkat untuk dicetak.
    """
    demo_id = demo_id_from_path(path)
    meta = None if force else store.read_meta(demo_id)

    if meta and store.is_current(meta) and (source is None or meta["source"] == source):
        wanted = players or meta["targets"]
        missing = [p for p in wanted if p not in meta.get("players_done", [])]
        if not missing:
            return f"{demo_id}: dilewati (sudah diproses: {', '.join(wanted) or '-'})"
        tables = store.read_demo_tables(demo_id)
    else:
        t0 = time.time()
        if path.suffix == ".zst":
            log(f"{demo_id}: dekompresi {path.name}")
            path = decompress(path)
        log(f"{demo_id}: parse {path.name}")
        pd = parse_demo(path, source=source)
        store.write_demo_tables(demo_id, pd.tables)
        meta = {**pd.meta(), "pipeline_version": PIPELINE_VERSION, "players_done": []}
        store.write_meta(demo_id, meta)
        tables = pd.tables
        log(f"{demo_id}: parse selesai ({time.time() - t0:.0f}s), {meta['map_name']}, "
            f"sumber={meta['source']}, target={meta['targets']}")
        wanted = players or meta["targets"]
        missing = wanted

    if not wanted:
        return f"{demo_id}: tidak ada pemain target di demo ini"
    for key in missing:
        if key not in meta["targets"]:
            raise ValueError(f"{key} tidak ada di demo {demo_id} (target: {meta['targets']})")

    slots = {int(k): v for k, v in meta["slots"].items()}
    roster = {int(k): v for k, v in meta["roster"].items()}
    for key in missing:
        t0 = time.time()
        sid = PLAYERS[key].steamid
        pairs = build_pairs(tables["ticks"], sid, slots[sid], _checker(meta["map_name"]), tables["smokes"])
        eng = build_engagements(pairs, tables["kills"], tables["damages"], tables["shots"],
                                target_steamid=sid, tick_rate=meta["tick_rate"])
        eng = label(eng, demo_id=demo_id, source=meta["source"], map_name=meta["map_name"],
                    player=key, player_steamid=sid, roster=roster)
        met = engagement_metrics(eng, meta["tick_rate"])
        store.write_player_table(demo_id, "pairs", key, pairs)
        store.write_player_table(demo_id, "engagements", key, eng)
        store.write_player_table(demo_id, "metrics", key, met)
        meta["players_done"] = sorted(set(meta.get("players_done", [])) | {key})
        store.write_meta(demo_id, meta)
        log(f"{demo_id}: {key} -> {eng.height} engagement, "
            f"{eng.filter(pl.col('engaged')).height} engaged ({time.time() - t0:.0f}s)")
    return f"{demo_id}: selesai ({', '.join(missing)})"

"""Baca/tulis Parquet dan indeks demo yang sudah diproses.

data/parsed/<demo_id>/
  meta.json                     info demo + parse_version + analysis_version + pemain yang selesai
  rounds|kills|damages|shots|smokes|blinds|ticks|economy|bomb.parquet   tabel tingkat demo
  pairs_<player>.parquet        visibility per tick (mahal: ray-cast)
  engagements_<player>.parquet
  metrics_<player>.parquet
  seen_by_<player>.parquet      tick di mana musuh melihat pemain (untuk death review)
  deaths_<player>.parquet       kematian pemain + tag
data/engagements.parquet        gabungan semua demo & pemain
data/metrics.parquet            gabungan, baris sama dengan engagements
data/deaths.parquet             gabungan kematian
data/matches.parquet            satu baris per (demo, pemain): map, sumber, urutan, skor
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl

from road_to_donk import config
from road_to_donk.config import DATA_DIR, PARSED_DIR

DEMO_TABLES = ("rounds", "kills", "damages", "shots", "smokes", "blinds", "ticks", "economy", "bomb")


def demo_dir(demo_id: str) -> Path:
    return PARSED_DIR / demo_id


def read_meta(demo_id: str) -> dict | None:
    f = demo_dir(demo_id) / "meta.json"
    return normalize_meta(json.loads(f.read_text(encoding="utf-8"))) if f.exists() else None


def normalize_meta(meta: dict) -> dict:
    """A meta.json from before the version split: its `pipeline_version` covered parse and analysis
    (config.py), so it becomes both. The next write_meta stores the new keys."""
    if "pipeline_version" in meta:
        v = meta.pop("pipeline_version")
        meta.setdefault("parse_version", v)
        meta.setdefault("analysis_version", v)
    return meta


def write_meta(demo_id: str, meta: dict) -> None:
    f = demo_dir(demo_id) / "meta.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def parse_version(meta: dict | None) -> int | None:
    return None if not meta else meta.get("parse_version", meta.get("pipeline_version"))


def analysis_version(meta: dict | None) -> int | None:
    return None if not meta else meta.get("analysis_version", meta.get("pipeline_version"))


def is_current(meta: dict | None) -> bool:
    """The demo's analysis is from this code, so it counts everywhere (combined tables, ghost, references,
    moments). Its parse version does not matter: a demo whose .dem is gone keeps older parse tables."""
    return bool(meta) and analysis_version(meta) == config.ANALYSIS_VERSION


def parse_current(meta: dict | None) -> bool:
    return bool(meta) and parse_version(meta) == config.PARSE_VERSION


def can_analyze(meta: dict | None) -> bool:
    """Its parse tables are new enough for pipeline.analyze, without the .dem."""
    v = parse_version(meta)
    return v is not None and v >= config.MIN_PARSE_VERSION


def needs_analysis(meta: dict | None) -> bool:
    """Parsed, but the analysis is from an older version or misses a target player."""
    if not meta:
        return False
    return not is_current(meta) or bool(set(meta.get("targets", [])) - set(meta.get("players_done", [])))


def player_done(meta: dict | None, player: str) -> bool:
    return is_current(meta) and player in meta.get("players_done", [])


def write_demo_tables(demo_id: str, tables: dict[str, pl.DataFrame]) -> None:
    d = demo_dir(demo_id)
    d.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.write_parquet(d / f"{name}.parquet")


def read_demo_tables(demo_id: str, names=DEMO_TABLES) -> dict[str, pl.DataFrame]:
    """The demo's parse tables. A table added by a later PARSE_VERSION is absent from a demo parsed
    before it (its .dem may be gone): it is left out of the dict, never an error."""
    d = demo_dir(demo_id)
    return {n: pl.read_parquet(d / f"{n}.parquet") for n in names if (d / f"{n}.parquet").exists()}


def write_player_table(demo_id: str, name: str, player: str, df: pl.DataFrame) -> None:
    df.write_parquet(demo_dir(demo_id) / f"{name}_{player}.parquet")


def all_metas() -> list[dict]:
    if not PARSED_DIR.exists():
        return []
    out = []
    for d in sorted(PARSED_DIR.iterdir()):
        m = read_meta(d.name) if d.is_dir() else None
        if m:
            out.append(m)
    return out


def _match_row(m: dict, player: str) -> dict:
    """Ringkasan match untuk satu pemain: skor tim pemain dihitung dari pemenang tiap ronde."""
    from road_to_donk.config import PLAYERS

    d = demo_dir(m["demo_id"])
    rounds = pl.read_parquet(d / "rounds.parquet").filter(~pl.col("is_knife_round"))
    sid = PLAYERS[player].steamid
    team = (
        pl.read_parquet(d / "ticks.parquet", columns=["tick", "steamid", "team_num", "round_num"])
        .filter(pl.col("steamid") == sid)
        .group_by("round_num").agg(pl.col("team_num").mode().first().alias("team"))
    )
    r = rounds.join(team, on="round_num", how="left")
    won = r.filter(pl.col("winner") == pl.col("team")).height
    from road_to_donk import faceit

    fid = faceit.faceit_match_id(m.get("path", ""))
    fm = faceit.matches().get(fid, {}) if fid else {}
    return {
        "faceit_match_id": fid, "started_at": fm.get("started_at"), "faceit_url": fm.get("faceit_url"),
        "demo_id": m["demo_id"], "player": player, "source": m["source"],
        "map": m["map_name"].removeprefix("de_"), "build_num": m.get("build_num", 0),
        "file_time": m.get("file_time", ""), "rounds": r.height, "rounds_won": won,
        "rounds_lost": r.filter(pl.col("winner").is_not_null() & (pl.col("winner") != pl.col("team"))).height,
    }


def rebuild_combined() -> tuple[pl.DataFrame, pl.DataFrame]:
    """Gabungkan tabel semua demo versi terkini ke data/*.parquet."""
    engs, mets, dths, matches = [], [], [], []
    for m in all_metas():
        if not is_current(m):
            continue
        d = demo_dir(m["demo_id"])
        for player in m.get("players_done", []):
            engs.append(pl.read_parquet(d / f"engagements_{player}.parquet"))
            mets.append(pl.read_parquet(d / f"metrics_{player}.parquet"))
            dths.append(pl.read_parquet(d / f"deaths_{player}.parquet"))
            matches.append(_match_row(m, player))
    E = pl.concat(engs, how="diagonal_relaxed") if engs else pl.DataFrame()
    M = pl.concat(mets, how="diagonal_relaxed") if mets else pl.DataFrame()
    D = pl.concat(dths, how="diagonal_relaxed") if dths else pl.DataFrame()
    # Urutan match: tanggal FACEIT bila sudah di-sync; selain itu build game lalu waktu unduh (perkiraan)
    X = (
        pl.DataFrame(matches, schema_overrides={"started_at": pl.String, "faceit_url": pl.String,
                                                "faceit_match_id": pl.String})
        .with_columns(pl.col("started_at").is_not_null().alias("date_known"))
        .sort("player", "started_at", "build_num", "file_time", nulls_last=True)
        if matches else pl.DataFrame()
    )
    if matches:
        X = X.with_columns(pl.int_range(1, pl.len() + 1).over("player").alias("match_no"))
    DATA_DIR.mkdir(exist_ok=True)
    E.write_parquet(DATA_DIR / "engagements.parquet")
    M.write_parquet(DATA_DIR / "metrics.parquet")
    D.write_parquet(DATA_DIR / "deaths.parquet")
    X.write_parquet(DATA_DIR / "matches.parquet")
    return E, M


def load_combined() -> pl.DataFrame:
    """Engagements + metrics digabung per engagement_id (keduanya punya n yang sama)."""
    E = pl.read_parquet(DATA_DIR / "engagements.parquet")
    M = pl.read_parquet(DATA_DIR / "metrics.parquet")
    assert E.height == M.height, f"n engagements {E.height} != n metrics {M.height}"
    return E.join(M, on="engagement_id", how="left")


def load_deaths() -> pl.DataFrame:
    return pl.read_parquet(DATA_DIR / "deaths.parquet")


def load_matches() -> pl.DataFrame:
    return pl.read_parquet(DATA_DIR / "matches.parquet")

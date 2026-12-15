"""Baca/tulis Parquet dan indeks demo yang sudah diproses.

data/parsed/<demo_id>/
  meta.json                     info demo + pipeline_version + pemain yang selesai
  rounds|kills|damages|shots|smokes|ticks.parquet   tabel tingkat demo
  pairs_<player>.parquet        visibility per tick (mahal: ray-cast)
  engagements_<player>.parquet
  metrics_<player>.parquet
data/engagements.parquet        gabungan semua demo & pemain
data/metrics.parquet            gabungan, baris sama dengan engagements
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl

from road_to_donk.config import DATA_DIR, PARSED_DIR, PIPELINE_VERSION

DEMO_TABLES = ("rounds", "kills", "damages", "shots", "smokes", "ticks")


def demo_dir(demo_id: str) -> Path:
    return PARSED_DIR / demo_id


def read_meta(demo_id: str) -> dict | None:
    f = demo_dir(demo_id) / "meta.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def write_meta(demo_id: str, meta: dict) -> None:
    f = demo_dir(demo_id) / "meta.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def is_current(meta: dict | None) -> bool:
    return bool(meta) and meta.get("pipeline_version") == PIPELINE_VERSION


def player_done(meta: dict | None, player: str) -> bool:
    return is_current(meta) and player in meta.get("players_done", [])


def write_demo_tables(demo_id: str, tables: dict[str, pl.DataFrame]) -> None:
    d = demo_dir(demo_id)
    d.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.write_parquet(d / f"{name}.parquet")


def read_demo_tables(demo_id: str, names=DEMO_TABLES) -> dict[str, pl.DataFrame]:
    d = demo_dir(demo_id)
    return {n: pl.read_parquet(d / f"{n}.parquet") for n in names}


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


def rebuild_combined() -> tuple[pl.DataFrame, pl.DataFrame]:
    """Gabungkan engagements/metrics semua demo versi terkini ke data/*.parquet."""
    engs, mets = [], []
    for m in all_metas():
        if not is_current(m):
            continue
        d = demo_dir(m["demo_id"])
        for player in m.get("players_done", []):
            engs.append(pl.read_parquet(d / f"engagements_{player}.parquet"))
            mets.append(pl.read_parquet(d / f"metrics_{player}.parquet"))
    E = pl.concat(engs, how="diagonal_relaxed") if engs else pl.DataFrame()
    M = pl.concat(mets, how="diagonal_relaxed") if mets else pl.DataFrame()
    DATA_DIR.mkdir(exist_ok=True)
    E.write_parquet(DATA_DIR / "engagements.parquet")
    M.write_parquet(DATA_DIR / "metrics.parquet")
    return E, M


def load_combined() -> pl.DataFrame:
    """Engagements + metrics digabung per engagement_id (keduanya punya n yang sama)."""
    E = pl.read_parquet(DATA_DIR / "engagements.parquet")
    M = pl.read_parquet(DATA_DIR / "metrics.parquet")
    assert E.height == M.height, f"n engagements {E.height} != n metrics {M.height}"
    return E.join(M, on="engagement_id", how="left")

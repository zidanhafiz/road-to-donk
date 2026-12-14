"""Langkah 3 spike: parse kills, damages, shots, dan ticks untuk satu pemain target.

Output per demo ke data/parsed/<demo_id>/:
  kills.parquet, damages.parquet, shots.parquet  -> event yang melibatkan target
  ticks.parquet                                  -> SEMUA pemain, tick live ronde saja
                                                    (dibutuhkan untuk visibility musuh)
  meta.json                                      -> map, tick rate, steamid target, slot pemain
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import polars as pl
from awpy import Demo

# Nama field mentah yang terbukti terisi (alias awpy seperti "pitch"/"spotted" kosong
# di ticks(), lihat scripts/probe2.py dan probe3.py).
TICK_PROPS = {
    "X": "x",
    "Y": "y",
    "Z": "z",
    "velocity_x": "vx",
    "velocity_y": "vy",
    "velocity_z": "vz",
    "health": "health",
    "team_num": "team_num",
    "m_angEyeAngles": "eye_angles",
    "m_vecViewOffset.m_vecZ": "view_z",
    "m_pMovementServices.m_bDucked": "ducked",
    "m_bIsScoped": "scoped",
    "m_flFlashDuration": "flash_duration",
    "m_entitySpottedState.m_bSpotted": "spotted",
    "m_entitySpottedState.m_bSpottedByMask.0000": "spotted_mask",
}

_NUM = r"(-?[\d.]+(?:e-?\d+)?)"
_QANGLE = rf"QAngle\({_NUM},\s*{_NUM},\s*{_NUM}\)"


@dataclass
class Parsed:
    demo_id: str
    map_name: str
    tick_rate: float
    target_name: str
    target_steamid: int
    slots: dict[int, int]  # steamid -> bit index di spotted_mask
    slot_agreement: float  # % kill di mana bit pembunuh menyala di mask korban
    rounds: pl.DataFrame
    kills: pl.DataFrame
    damages: pl.DataFrame
    shots: pl.DataFrame
    ticks: pl.DataFrame


def _live_ticks(ticks: pl.DataFrame, rounds: pl.DataFrame) -> pl.DataFrame:
    """Simpan hanya tick antara freeze_end dan end tiap ronde, beri kolom round_num."""
    live = rounds.filter(~pl.col("is_knife_round")).select(
        "round_num", pl.col("freeze_end_tick").alias("_s"), pl.col("end_tick").alias("_e")
    )
    out = ticks.sort("tick").join_asof(
        live.sort("_s"), left_on="tick", right_on="_s", strategy="backward"
    )
    return out.filter(pl.col("tick") <= pl.col("_e")).drop("_s", "_e")


def _infer_slots(ticks: pl.DataFrame, kills: pl.DataFrame) -> tuple[dict[int, int], float]:
    """Tebak bit slot tiap pemain: modus bit yang menyala di mask korban 1 tick sebelum mati,
    yang tidak ada di kill lain dengan pembunuh berbeda. Dikembalikan juga tingkat kecocokan."""
    k = kills.filter(
        pl.col("attacker_steamid").is_not_null()
        & (pl.col("attacker_steamid") != pl.col("victim_steamid"))
    ).select(
        (pl.col("tick") - 1).alias("tick"),
        pl.col("victim_steamid").alias("steamid"),
        "attacker_steamid",
    )
    m = k.join(ticks.select("tick", "steamid", "spotted_mask"), on=["tick", "steamid"])
    votes: dict[int, dict[int, int]] = {}
    for att, mask in m.select("attacker_steamid", "spotted_mask").iter_rows():
        if not mask:
            continue
        for b in range(64):
            if mask >> b & 1:
                votes.setdefault(att, {}).setdefault(b, 0)
                votes[att][b] += 1
    # Pilih bit dengan suara terbanyak; selesaikan konflik secara rakus.
    slots: dict[int, int] = {}
    taken: set[int] = set()
    for att, v in sorted(votes.items(), key=lambda kv: -max(kv[1].values())):
        for b, _ in sorted(v.items(), key=lambda bv: -bv[1]):
            if b not in taken:
                slots[att] = b
                taken.add(b)
                break
    ok = [
        bool(mask >> slots[att] & 1)
        for att, mask in m.select("attacker_steamid", "spotted_mask").iter_rows()
        if att in slots
    ]
    return slots, (sum(ok) / len(ok) if ok else float("nan"))


def parse_demo(path: Path, target_name: str) -> Parsed:
    demo = Demo(path)
    demo.load("rounds", "kills", "damages", "shots", "players")

    players = demo.players
    match = players.filter(pl.col("name").str.to_lowercase() == target_name.lower())
    if match.is_empty():
        raise ValueError(f"{target_name} tidak ada di {path.name}: {players['name'].to_list()}")
    sid = int(match["steamid"][0])

    raw = demo.ticks(list(TICK_PROPS))
    ticks = raw.rename(TICK_PROPS).with_columns(
        pl.col("eye_angles").str.extract(_QANGLE, 1).cast(pl.Float64).alias("pitch"),
        pl.col("eye_angles").str.extract(_QANGLE, 2).cast(pl.Float64).alias("yaw"),
        pl.col("spotted_mask").cast(pl.UInt64),
    ).drop("eye_angles")
    ticks = _live_ticks(ticks, demo.rounds)

    slots, agree = _infer_slots(ticks, demo.kills)

    involves = (pl.col("attacker_steamid") == sid) | (pl.col("victim_steamid") == sid)
    return Parsed(
        demo_id=path.stem.split("-")[1] if "-" in path.stem else path.stem,
        map_name=demo.header.get("map_name", "?"),
        tick_rate=demo.tick_rate,
        target_name=target_name,
        target_steamid=sid,
        slots=slots,
        slot_agreement=agree,
        rounds=demo.rounds,
        kills=demo.kills.filter(involves),
        damages=demo.damages.filter(involves),
        shots=demo.shots.filter(pl.col("steamid") == sid),
        ticks=ticks,
    )


def save(p: Parsed, out_root: Path = Path("data/parsed")) -> Path:
    out = out_root / f"{p.target_name}_{p.map_name}_{p.demo_id}"
    out.mkdir(parents=True, exist_ok=True)
    for name in ("rounds", "kills", "damages", "shots", "ticks"):
        getattr(p, name).write_parquet(out / f"{name}.parquet")
    (out / "meta.json").write_text(
        json.dumps(
            {
                "demo_id": p.demo_id,
                "map_name": p.map_name,
                "tick_rate": p.tick_rate,
                "target_name": p.target_name,
                "target_steamid": str(p.target_steamid),
                "slots": {str(k): v for k, v in p.slots.items()},
                "slot_agreement": p.slot_agreement,
            },
            indent=2,
        )
    )
    return out


def load(dir_: Path) -> dict:
    meta = json.loads((dir_ / "meta.json").read_text())
    meta["target_steamid"] = int(meta["target_steamid"])
    meta["slots"] = {int(k): v for k, v in meta["slots"].items()}
    frames = {n: pl.read_parquet(dir_ / f"{n}.parquet") for n in ("rounds", "kills", "damages", "shots", "ticks")}
    return {**meta, **frames}

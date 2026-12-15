"""Data radar replay 2D per ronde + HTML canvas player.

Koordinat dunia -> piksel radar (1024 px) memakai transform awpy-data:
  px = (x - pos_x) / scale,  py = (pos_y - y) / scale
Map dua lantai (Nuke, Train, Vertigo): pemain dengan z < batas lantai bawah digambar di
radar lantai bawah (ditampilkan berdampingan).

Bot (steamid 0) tidak ditampilkan: identitasnya tidak unik di data tick.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

import awpy.data
import polars as pl

from road_to_donk import store
from road_to_donk.config import PLAYERS

STEP = 4  # sampel setiap 4 tick (16 Hz di 64 tick); player menginterpolasi di antaranya
HTML = Path(__file__).with_name("replay_player.html")


def _map(map_name: str) -> dict:
    md = awpy.data.map_data()[map_name]
    lower = (md.get("verticalsections") or {}).get("lower")
    out = {"pos_x": md["pos_x"], "pos_y": md["pos_y"], "scale": md["scale"],
           "lower_max": float(lower["AltitudeMax"]) if lower else None}
    out["radar"] = base64.b64encode(awpy.data.radar_path(map_name).read_bytes()).decode()
    out["radar_lower"] = (base64.b64encode(awpy.data.radar_path(map_name, lower=True).read_bytes()).decode()
                          if lower else None)
    return out


def _px(df: pl.DataFrame, m: dict, x="x", y="y", z="z") -> pl.DataFrame:
    lvl = (pl.col(z) < m["lower_max"]).cast(pl.Int8) if m["lower_max"] is not None else pl.lit(0, pl.Int8)
    return df.with_columns(
        ((pl.col(x) - m["pos_x"]) / m["scale"]).round(1).alias("px"),
        ((m["pos_y"] - pl.col(y)) / m["scale"]).round(1).alias("py"),
        lvl.alias("lvl"),
    )


def build_payload(demo_id: str, round_num: int, player: str, start_tick: int | None = None) -> dict:
    meta = store.read_meta(demo_id)
    m = _map(meta["map_name"])
    roster = {int(k): v for k, v in meta["roster"].items()}
    target = PLAYERS[player].steamid
    d = store.demo_dir(demo_id)
    rounds = pl.read_parquet(d / "rounds.parquet")
    r = rounds.filter(pl.col("round_num") == round_num).row(0, named=True)
    t0, t1 = r["freeze_end_tick"], r["end_tick"]

    ticks = pl.scan_parquet(d / "ticks.parquet").filter(
        (pl.col("round_num") == round_num) & (pl.col("steamid") > 0) & ((pl.col("tick") - t0) % STEP == 0)
    ).select("tick", "steamid", "team_num", "x", "y", "z", "yaw", "health").collect()
    ticks = _px(ticks, m)
    frame_ticks = sorted(ticks["tick"].unique().to_list())
    idx = {t: i for i, t in enumerate(frame_ticks)}
    players = []
    for sid in sorted(ticks["steamid"].unique().to_list(), key=lambda s: (s != target, s)):
        p = ticks.filter(pl.col("steamid") == sid).sort("tick")
        team = int(p["team_num"].mode()[0])
        arr = [None] * len(frame_ticks)
        for t, px, py, yaw, hp, lvl in p.select("tick", "px", "py", "yaw", "health", "lvl").iter_rows():
            if hp and hp > 0:
                arr[idx[t]] = [px, py, round(yaw or 0, 1), int(hp), int(lvl)]
        players.append({"sid": str(sid), "name": roster.get(sid, "?"), "team": "CT" if team == 3 else "T",
                        "target": sid == target, "pos": arr})

    win = (pl.col("tick") >= t0) & (pl.col("tick") <= r["official_end_tick"])
    kills = _px(pl.read_parquet(d / "kills.parquet").filter(win), m, "victim_x", "victim_y", "victim_z").select(
        "tick", pl.col("attacker_name").fill_null("").alias("a"), pl.col("victim_name").alias("v"),
        pl.col("attacker_steamid").cast(pl.String).alias("as"), pl.col("victim_steamid").cast(pl.String).alias("vs"),
        pl.col("weapon").alias("w"), pl.col("headshot").alias("hs"), "px", "py", "lvl",
    )
    shots = pl.read_parquet(d / "shots.parquet", columns=["tick", "steamid", "weapon"]).filter(
        win & (pl.col("steamid") > 0) & ~pl.col("weapon").str.contains("knife|grenade|flashbang|smoke|molotov|decoy|c4")
    ).select("tick", pl.col("steamid").cast(pl.String).alias("s"))
    smokes = _px(pl.read_parquet(d / "smokes.parquet").filter(
        (pl.col("end_tick") >= t0) & (pl.col("start_tick") <= t1)), m).select("start_tick", "end_tick", "px", "py", "lvl")

    deaths_f = d / f"deaths_{player}.parquet"
    tags = []
    if deaths_f.exists():
        dd = pl.read_parquet(deaths_f).filter(pl.col("round_num") == round_num)
        tags = [{"tick": t, "tags": tg} for t, tg in dd.select("death_tick", "tags").iter_rows()]

    return {
        "map": meta["map_name"], "round": round_num, "tick_rate": meta["tick_rate"],
        "t0": t0, "t1": r["official_end_tick"], "round_end": t1,
        "start": max(t0, min(start_tick or t0, t1)),
        "frames": frame_ticks, "players": players,
        "kills": kills.to_dicts(), "shots": shots.to_dicts(), "smokes": smokes.to_dicts(),
        "target_deaths": tags, "target_name": roster.get(target, player),
        "radar": m["radar"], "radar_lower": m["radar_lower"], "smoke_r": 144.0 / m["scale"],
    }


def render_html(payload: dict) -> str:
    # Nama pemain berasal dari demo (input orang lain): escape "<" supaya tidak bisa menutup <script>
    data = json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c")
    return HTML.read_text(encoding="utf-8").replace("__PAYLOAD__", data)

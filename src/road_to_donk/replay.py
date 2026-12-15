"""2D radar replay data per round (no UI: used by the Streamlit player and the API).

World coordinates -> radar pixels (1024 px) use the awpy-data transform:
  px = (x - pos_x) / scale,  py = (pos_y - y) / scale
Two-level maps (Nuke, Train, Vertigo): a player with z below the lower-level boundary is
drawn on the lower-level radar (shown side by side).

Bots (steamid 0) are not shown: their identity is not unique in the tick data.

GHOST DONK (optional, see ghost.py)
  One donk engagement from another demo is played over this round. Its time is shifted so
  that donk's first_seen_tick lands on the first_seen_tick of the selected player engagement:
    tick_replay = query_seen + (tick_ghost - ghost_seen) * tick_rate_replay / tick_rate_ghost
  The ghost track holds donk and the enemy of that engagement, from GHOST_PRE_S seconds before
  first-seen until GHOST_POST_S seconds after the engagement ends (within the ghost round).
"""

from __future__ import annotations

import base64

import awpy.data
import polars as pl

from road_to_donk import store
from road_to_donk.config import PLAYERS
from road_to_donk.ghost import GHOST_PLAYER

STEP = 4  # sample every 4 ticks (16 Hz at 64 tick); the player interpolates in between
GHOST_PRE_S = 5.0
GHOST_POST_S = 3.0


def _map(map_name: str, embed_radar: bool = True) -> dict:
    """Radar transform for a map; with embed_radar, the radar PNGs as base64 (Streamlit player)."""
    md = awpy.data.map_data()[map_name]
    lower = (md.get("verticalsections") or {}).get("lower")
    out = {"pos_x": md["pos_x"], "pos_y": md["pos_y"], "scale": md["scale"],
           "lower_max": float(lower["AltitudeMax"]) if lower else None}
    if embed_radar:
        out["radar"] = base64.b64encode(awpy.data.radar_path(map_name).read_bytes()).decode()
        out["radar_lower"] = (base64.b64encode(awpy.data.radar_path(map_name, lower=True).read_bytes()).decode()
                              if lower else None)
    return out


def radar_file(map_name: str, lower: bool = False):
    """Path of a radar PNG, or None for an unknown map or a lower level the map does not have."""
    md = awpy.data.map_data().get(map_name)
    if md is None or (lower and not (md.get("verticalsections") or {}).get("lower")):
        return None
    path = awpy.data.radar_path(map_name, lower=lower)
    return path if path.exists() else None


def _px(df: pl.DataFrame, m: dict, x="x", y="y", z="z") -> pl.DataFrame:
    lvl = (pl.col(z) < m["lower_max"]).cast(pl.Int8) if m["lower_max"] is not None else pl.lit(0, pl.Int8)
    return df.with_columns(
        ((pl.col(x) - m["pos_x"]) / m["scale"]).round(1).alias("px"),
        ((m["pos_y"] - pl.col(y)) / m["scale"]).round(1).alias("py"),
        lvl.alias("lvl"),
    )


def ghost_to_replay_tick(tick, ghost_seen: int, query_seen: int, tick_rate: float, ghost_tick_rate: float):
    """Ghost demo tick -> replay tick: the ghost's first-seen lands on the player engagement's first-seen.

    Works for plain numbers and for polars Expr.
    """
    return query_seen + (tick - ghost_seen) * tick_rate / ghost_tick_rate


def build_ghost(ghost: dict, query_seen_tick: int, tick_rate: float, m: dict) -> dict:
    """Ghost track for one ghost_table row (ghost_* columns), already in replay ticks."""
    gid, gdemo = ghost["ghost_id"], ghost["ghost_demo"]
    gmeta = store.read_meta(gdemo)
    gd = store.demo_dir(gdemo)
    row = pl.read_parquet(gd / f"context_{GHOST_PLAYER}.parquet").filter(
        pl.col("engagement_id") == gid).row(0, named=True)
    gtr, g_seen, g_round = gmeta["tick_rate"], row["first_seen_tick"], row["round_num"]
    donk, opp = PLAYERS[GHOST_PLAYER].steamid, int(row["opponent_steamid"])
    rr = pl.read_parquet(gd / "rounds.parquet").filter(pl.col("round_num") == g_round).row(0, named=True)
    lo = max(rr["freeze_end_tick"], int(g_seen - GHOST_PRE_S * gtr))
    hi = min(rr["official_end_tick"], int(row["end_tick"] + GHOST_POST_S * gtr))

    def rt(col: str = "tick") -> pl.Expr:
        return ghost_to_replay_tick(pl.col(col), g_seen, query_seen_tick, tick_rate, gtr).round(1)

    ticks = pl.scan_parquet(gd / "ticks.parquet").filter(
        (pl.col("round_num") == g_round) & pl.col("steamid").is_in([donk, opp])
        & pl.col("tick").is_between(lo, hi) & ((pl.col("tick") - lo) % STEP == 0)
    ).select("tick", "steamid", "team_num", "x", "y", "z", "yaw", "health").collect()
    ticks = _px(ticks, m).with_columns(rt().alias("rt"))
    frames = sorted(ticks["rt"].unique().to_list())
    idx = {t: i for i, t in enumerate(frames)}
    tracks = {}
    for sid in (donk, opp):
        p = ticks.filter(pl.col("steamid") == sid)
        arr = [None] * len(frames)
        for t, px, py, yaw, hp, lvl in p.select("rt", "px", "py", "yaw", "health", "lvl").iter_rows():
            if hp and hp > 0:
                arr[idx[t]] = [px, py, round(yaw or 0, 1), int(hp), int(lvl)]
        team = p["team_num"].mode()
        tracks[sid] = {"team": "CT" if team.len() and int(team[0]) == 3 else "T", "pos": arr}

    win = pl.col("tick").is_between(lo, hi)
    kills = _px(pl.read_parquet(gd / "kills.parquet").filter(
        win & ((pl.col("attacker_steamid") == donk) | (pl.col("victim_steamid") == donk))),
        m, "victim_x", "victim_y", "victim_z").select(
        rt().alias("t"), (pl.col("victim_steamid") == donk).alias("donk_died"), pl.col("weapon").alias("w"),
        "px", "py", "lvl")
    shots = pl.read_parquet(gd / "shots.parquet", columns=["tick", "steamid", "weapon"]).filter(
        win & (pl.col("steamid") == donk)
        & ~pl.col("weapon").str.contains("knife|grenade|flashbang|smoke|molotov|decoy|c4")
    ).select(rt().alias("t"))
    return {
        "frames": frames, "step": STEP * tick_rate / gtr, "seen": query_seen_tick,
        "donk": tracks[donk], "enemy": tracks[opp],
        "kills": kills.to_dicts(), "shots": shots["t"].to_list(),
        # where the ghost comes from and how close the situation is (see GHOST_FIELDS)
        "source": ghost["ghost_source"], "demo_id": gdemo, "round": g_round,
        "outcome": ghost["ghost_outcome"], "distance": ghost["distance"],
    }


GHOST_FIELDS = ("source", "demo_id", "round", "outcome", "distance")


def build_payload(demo_id: str, round_num: int, player: str, start_tick: int | None = None,
                  ghost: dict | None = None, embed_radar: bool = True) -> dict:
    """One round for the radar player. Without embed_radar (API) the radar images are left out and
    `has_lower` says whether the map has a lower-level radar (fetched from /api/maps/...)."""
    meta = store.read_meta(demo_id)
    m = _map(meta["map_name"], embed_radar)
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
        **({"radar": m["radar"], "radar_lower": m["radar_lower"]} if embed_radar
           else {"has_lower": m["lower_max"] is not None}),
        "smoke_r": 144.0 / m["scale"],
        "ghost": build_ghost(ghost, ghost["first_seen_tick"], meta["tick_rate"], m) if ghost else None,
    }

"""2D radar replay data per round (no UI: served by the API to the React radar player).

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

GHOST REFERENCE EXAMPLE (Phase 7 G10c, build_ref_ghost)
  An example of a G5 reference case (references_match: a pro or donk who made the suggested choice
  from a similar situation and did well) is played the same way, but synced at the decision point:
  the example's decision tick (its snapshot) lands on the case's decision tick (the player's):
    tick_replay = case_decision + (tick_ghost - example_tick) * tick_rate_replay / tick_rate_ghost
  (ghost_to_replay_tick with other sync ticks). The track holds the example player and the enemy of
  the example's first contact in the choice window (two-way spotted flag, as references.py reads
  contact; the nearest one when several), else the nearest alive enemy at the decision tick, from
  REF_GHOST_PRE_SECONDS before the decision tick until REF_GHOST_POST_SECONDS after it (within the
  round). Only for examples of the case's own map: an L3 example of another map cannot be drawn on
  this radar.

FOG OF WAR (Phase 7 G10, build_fog)
  What the target player knew about each enemy at each frame, one state per frame:
    3 seen      the player saw the enemy (ray-cast + FOV, pairs_<player>.ray_vis) on a tick in
                (frame - STEP, frame]
    2 radar     else: the enemy was on the team radar on such a tick: its spotted_mask had the bit of
                an alive player of the player's team (the player included), the team-level OR of the
                in-game radar (as snapshots.py)
    1 memory    else: the enemy was seen or on the radar within RADAR_MEMORY_SECONDS before the frame;
                it is drawn at its LAST KNOWN position (where it stood on the last such tick), faded
                with age
    0 unknown   otherwise, and for dead enemies
  States 3 and 2 are drawn at the true position. `memory` lists the last known position at the
  start of each memory stretch and wherever it changes inside one. Every tick counts (not only the
  16 Hz frames), so a sighting between two frames is not lost. After the player's death only the
  team radar remains (no ray-cast). Bots have no spotter bit (controller slot unknown) and are not
  drawn. Only for target players: other players have no pairs table, so the fog is null.
"""

from __future__ import annotations

import awpy.data
import numpy as np
import polars as pl

from road_to_donk import store
from road_to_donk.config import (
    CHOICE_HORIZON_SECONDS, PLAYERS, RADAR_MEMORY_SECONDS, REF_GHOST_POST_SECONDS, REF_GHOST_PRE_SECONDS,
)
from road_to_donk.ghost import GHOST_PLAYER

STEP = 4  # sample every 4 ticks (16 Hz at 64 tick); the player interpolates in between
GHOST_PRE_S = 5.0
GHOST_POST_S = 3.0


def _map(map_name: str) -> dict:
    """Radar transform for a map (the radar images themselves are served by /api/maps/...)."""
    md = awpy.data.map_data()[map_name]
    lower = (md.get("verticalsections") or {}).get("lower")
    return {"pos_x": md["pos_x"], "pos_y": md["pos_y"], "scale": md["scale"],
            "lower_max": float(lower["AltitudeMax"]) if lower else None}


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


def ghost_to_replay_tick(tick, ghost_sync: int, replay_sync: int, tick_rate: float, ghost_tick_rate: float):
    """Ghost demo tick -> replay tick, so that the ghost's sync tick lands on the replay's sync tick.

    Engagement ghosts sync first-seen on first-seen; reference examples sync decision point on
    decision point (module docstring). Works for plain numbers and for polars Expr.
    """
    return replay_sync + (tick - ghost_sync) * tick_rate / ghost_tick_rate


def _ghost_tracks(gdemo: str, g_round: int, lo: int, hi: int, main: int, other: int | None,
                  ghost_sync: int, replay_sync: int, tick_rate: float, m: dict) -> dict:
    """Frames, the two tracks (`main` -> "donk", `other` -> "enemy"), kills and shots of `main`
    between ghost ticks lo and hi of one round, in replay ticks (ghost_to_replay_tick)."""
    gd = store.demo_dir(gdemo)
    gtr = store.read_meta(gdemo)["tick_rate"]

    def rt(col: str = "tick") -> pl.Expr:
        return ghost_to_replay_tick(pl.col(col), ghost_sync, replay_sync, tick_rate, gtr).round(1)

    sids = [main] + ([other] if other is not None else [])
    ticks = pl.scan_parquet(gd / "ticks.parquet").filter(
        (pl.col("round_num") == g_round) & pl.col("steamid").is_in(sids)
        & pl.col("tick").is_between(lo, hi) & ((pl.col("tick") - lo) % STEP == 0)
    ).select("tick", "steamid", "team_num", "x", "y", "z", "yaw", "health").collect()
    ticks = _px(ticks, m).with_columns(rt().alias("rt"))
    frames = sorted(ticks["rt"].unique().to_list())
    idx = {t: i for i, t in enumerate(frames)}
    tracks = {}
    for sid in sids:
        p = ticks.filter(pl.col("steamid") == sid)
        arr = [None] * len(frames)
        for t, px, py, yaw, hp, lvl in p.select("rt", "px", "py", "yaw", "health", "lvl").iter_rows():
            if hp and hp > 0:
                arr[idx[t]] = [px, py, round(yaw or 0, 1), int(hp), int(lvl)]
        team = p["team_num"].mode()
        tracks[sid] = {"team": "CT" if team.len() and int(team[0]) == 3 else "T", "pos": arr}
    if other is None:  # no enemy to show: an empty track of the other team
        tracks[None] = {"team": "T" if tracks[main]["team"] == "CT" else "CT", "pos": [None] * len(frames)}

    win = pl.col("tick").is_between(lo, hi)
    kills = _px(pl.read_parquet(gd / "kills.parquet").filter(
        win & ((pl.col("attacker_steamid") == main) | (pl.col("victim_steamid") == main))),
        m, "victim_x", "victim_y", "victim_z").select(
        rt().alias("t"), (pl.col("victim_steamid") == main).alias("donk_died"), pl.col("weapon").alias("w"),
        "px", "py", "lvl")
    shots = pl.read_parquet(gd / "shots.parquet", columns=["tick", "steamid", "weapon"]).filter(
        win & (pl.col("steamid") == main)
        & ~pl.col("weapon").str.contains("knife|grenade|flashbang|smoke|molotov|decoy|c4")
    ).select(rt().alias("t"))
    return {"frames": frames, "step": STEP * tick_rate / gtr, "seen": replay_sync,
            "donk": tracks[main], "enemy": tracks[other], "kills": kills.to_dicts(), "shots": shots["t"].to_list()}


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
    return {
        **_ghost_tracks(gdemo, g_round, lo, hi, donk, opp, g_seen, query_seen_tick, tick_rate, m),
        # where the ghost comes from and how close the situation is
        "source": ghost["ghost_source"], "demo_id": gdemo, "round": g_round,
        "outcome": ghost["ghost_outcome"], "distance": ghost["distance"],
        "kind": "engagement", "sync": "first_seen", "name": gmeta["roster"].get(str(donk), GHOST_PLAYER),
        "is_donk": True, "choice": None, "wp_delta": None,
    }


def contact_enemy(ticks: pl.DataFrame, steamid: int, slots: dict[int, int], t0: int, t1: int) -> int | None:
    """The enemy of a player's first contact in (t0, t1] (two-way spotted flag, as references.py),
    the nearest one when several; else the nearest alive enemy at the last tick <= t0; None without one.

    ticks: tick, steamid, team_num, health, x, y, z, spotted_mask of the round (any sampling).
    """
    me = ticks.filter(pl.col("steamid") == steamid).select(
        "tick", pl.col("team_num").alias("my_team"), pl.col("spotted_mask").alias("my_mask"),
        pl.col("x").alias("mx"), pl.col("y").alias("my"), pl.col("z").alias("mz"))
    if me.is_empty() or steamid not in slots:
        return None
    my_bit = 1 << slots[steamid]
    bits = pl.DataFrame({"steamid": list(slots), "bit": [1 << v for v in slots.values()]},
                        schema={"steamid": ticks.schema["steamid"], "bit": pl.UInt64})
    e = (ticks.filter((pl.col("steamid") != steamid) & (pl.col("steamid") > 0) & (pl.col("health") > 0))
         .join(me, on="tick").filter((pl.col("team_num") != pl.col("my_team")) & pl.col("team_num").is_in([2, 3]))
         .join(bits, on="steamid", how="left")
         .with_columns((((pl.col("x") - pl.col("mx")) ** 2 + (pl.col("y") - pl.col("my")) ** 2
                         + (pl.col("z") - pl.col("mz")) ** 2).sqrt()).alias("dist")))
    contact = e.filter(pl.col("tick").is_between(t0 + 1, t1) & (
        ((pl.col("my_mask").cast(pl.UInt64) & pl.col("bit").fill_null(0)) != 0)
        | ((pl.col("spotted_mask").cast(pl.UInt64) & my_bit) != 0))).sort("tick", "dist")
    if contact.height:
        return int(contact["steamid"][0])
    before = e.filter(pl.col("tick") <= t0)
    if before.is_empty():
        return None
    last = before.filter(pl.col("tick") == before["tick"].max()).sort("dist")
    return int(last["steamid"][0])


def build_ref_ghost(example: dict, replay_sync: int, tick_rate: float, m: dict) -> dict:
    """Ghost track of one reference example (references_match RefExample: demo_id, round, tick,
    steamid, ...), synced so its decision tick lands on `replay_sync` (module docstring)."""
    gdemo, g_round, g_tick, sid = example["demo_id"], int(example["round"]), int(example["tick"]), int(example["steamid"])
    gmeta = store.read_meta(gdemo)
    gd = store.demo_dir(gdemo)
    gtr = gmeta["tick_rate"]
    rr = pl.read_parquet(gd / "rounds.parquet").filter(pl.col("round_num") == g_round).row(0, named=True)
    lo = max(rr["freeze_end_tick"], int(g_tick - REF_GHOST_PRE_SECONDS * gtr))
    hi = min(rr["official_end_tick"], int(g_tick + REF_GHOST_POST_SECONDS * gtr))
    window = pl.scan_parquet(gd / "ticks.parquet").filter(
        (pl.col("round_num") == g_round) & pl.col("tick").is_between(lo, int(g_tick + CHOICE_HORIZON_SECONDS * gtr))
    ).select(FOG_TICK_COLS).collect()
    slots = {int(k): int(v) for k, v in gmeta["slots"].items()}
    enemy = contact_enemy(window, sid, slots, g_tick, int(g_tick + CHOICE_HORIZON_SECONDS * gtr))
    return {
        **_ghost_tracks(gdemo, g_round, lo, hi, sid, enemy, g_tick, replay_sync, tick_rate, m),
        "source": example["source"], "demo_id": gdemo, "round": g_round,
        "outcome": example["choice"], "distance": example["distance"],
        "kind": "reference", "sync": "decision", "name": gmeta["roster"].get(str(sid), "?"),
        "is_donk": bool(example["is_donk"]), "choice": example["choice"], "wp_delta": example["wp_delta"],
    }


FOG_UNKNOWN, FOG_MEMORY, FOG_RADAR, FOG_SEEN = 0, 1, 2, 3
FOG_TICK_COLS = ["tick", "steamid", "team_num", "health", "x", "y", "z", "spotted_mask"]


def build_fog(full: pl.DataFrame, seen: pl.DataFrame, slots: dict[int, int], target: int, frames: list[int],
              m: dict, tick_rate: float, step: int = STEP, memory_s: float = RADAR_MEMORY_SECONDS) -> dict | None:
    """Fog of war of the target player in one round (definitions in the module docstring).

    full: every tick of the round (FOG_TICK_COLS, steamid > 0); seen: tick, enemy of the target's
    ray_vis pairs in the round; frames: the payload's frame ticks. None when the target is not in
    the round.
    """
    me = full.filter((pl.col("steamid") == target) & pl.col("team_num").is_in([2, 3]))
    if me.is_empty() or not frames:
        return None
    team = int(me["team_num"].mode()[0])
    tk = np.unique(full["tick"].to_numpy())
    n = len(tk)

    # team-level radar bits per tick: OR of the spotter bits of the team's alive players
    mates = full.filter((pl.col("team_num") == team) & (pl.col("health") > 0))
    bits = np.array([1 << slots[s] if s in slots else 0 for s in mates["steamid"].to_list()], dtype=np.uint64)
    team_bits = np.zeros(n, dtype=np.uint64)
    np.bitwise_or.at(team_bits, np.searchsorted(tk, mates["tick"].to_numpy()), bits)

    ft = np.asarray(frames, dtype=np.int64)
    fi = np.searchsorted(tk, ft, side="right") - 1  # last tick at or before each frame
    fj = np.searchsorted(tk, ft - step, side="right") - 1  # last tick at or before the previous frame
    ok = fi >= 0
    fi_c = np.maximum(fi, 0)
    mem_ticks = memory_s * tick_rate

    teams = full.filter(pl.col("team_num").is_in([2, 3])).group_by("steamid").agg(pl.col("team_num").mode().first())
    enemies = sorted(s for s, t in teams.iter_rows() if t != team)
    out = []
    for sid in enemies:
        e = full.filter(pl.col("steamid") == sid)
        ti = np.searchsorted(tk, e["tick"].to_numpy())
        alive = np.zeros(n, dtype=bool)
        alive[ti] = e["health"].fill_null(0).to_numpy() > 0
        mask = np.zeros(n, dtype=np.uint64)
        mask[ti] = e["spotted_mask"].fill_null(0).to_numpy().astype(np.uint64)
        xyz = np.full((n, 3), np.nan)
        xyz[ti] = e.select("x", "y", "z").to_numpy()
        radar = alive & ((mask & team_bits) != 0)
        vis = np.zeros(n, dtype=bool)
        st = seen.filter(pl.col("enemy") == sid)["tick"].to_numpy()
        st = st[np.isin(st, tk)]
        vis[np.searchsorted(tk, st)] = True
        vis &= alive
        last = np.maximum.accumulate(np.where(radar | vis, np.arange(n), -1))

        def window(flag: np.ndarray) -> np.ndarray:
            cs = np.concatenate([[0], np.cumsum(flag)])
            return (cs[fi + 1] - cs[fj + 1]) > 0

        lk = last[fi_c]
        recent = (lk >= 0) & ((ft - tk[np.maximum(lk, 0)]) <= mem_ticks)
        state = np.select([window(vis), window(radar), recent], [FOG_SEEN, FOG_RADAR, FOG_MEMORY], FOG_UNKNOWN)
        state = np.where(ok & alive[fi_c], state, FOG_UNKNOWN).astype(np.uint8)

        memory = []
        prev_lk = -1
        for k in np.flatnonzero(state == FOG_MEMORY):
            if k == 0 or state[k - 1] != FOG_MEMORY or lk[k] != prev_lk:
                x, y, z = (float(v) for v in xyz[lk[k]])
                lvl = int(m["lower_max"] is not None and z < m["lower_max"])
                memory.append([int(k), round((x - m["pos_x"]) / m["scale"], 1), round((m["pos_y"] - y) / m["scale"], 1),
                               lvl, int(tk[lk[k]])])
            prev_lk = lk[k]
        out.append({"sid": str(sid), "states": (state + ord("0")).tobytes().decode("ascii"), "memory": memory})
    return {"viewer": str(target), "memory_s": memory_s, "enemies": out}


def build_payload(demo_id: str, round_num: int, player: str, start_tick: int | None = None,
                  ghost: dict | None = None, ref: tuple[dict, int] | None = None) -> dict:
    """One round for the radar player. `has_lower` says whether the map has a lower-level radar
    (both images are fetched from /api/maps/...). `ghost`: a ghost_table row (engagement ghost);
    `ref`: (reference example, the case's decision tick) for a reference ghost (build_ref_ghost)."""
    meta = store.read_meta(demo_id)
    m = _map(meta["map_name"])
    roster = {int(k): v for k, v in meta["roster"].items()}
    target = PLAYERS[player].steamid
    d = store.demo_dir(demo_id)
    rounds = pl.read_parquet(d / "rounds.parquet")
    r = rounds.filter(pl.col("round_num") == round_num).row(0, named=True)
    t0, t1 = r["freeze_end_tick"], r["end_tick"]

    pairs_f = d / f"pairs_{player}.parquet"
    full = pl.scan_parquet(d / "ticks.parquet").filter(
        (pl.col("round_num") == round_num) & (pl.col("steamid") > 0)
    ).select(*FOG_TICK_COLS, "yaw").collect()
    ticks = _px(full.filter((pl.col("tick") - t0) % STEP == 0).select(
        "tick", "steamid", "team_num", "x", "y", "z", "yaw", "health"), m)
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

    fog = None
    if pairs_f.exists():
        seen = pl.scan_parquet(pairs_f).filter((pl.col("round_num") == round_num) & pl.col("ray_vis")).select(
            "tick", "enemy").collect()
        slots = {int(k): int(v) for k, v in meta["slots"].items()}
        fog = build_fog(full, seen, slots, target, frame_ticks, m, float(meta["tick_rate"]))

    return {
        "map": meta["map_name"], "round": round_num, "tick_rate": meta["tick_rate"],
        "t0": t0, "t1": r["official_end_tick"], "round_end": t1,
        "start": max(t0, min(start_tick or t0, t1)),
        "frames": frame_ticks, "players": players,
        "kills": kills.to_dicts(), "shots": shots.to_dicts(), "smokes": smokes.to_dicts(),
        "target_deaths": tags, "target_name": roster.get(target, player),
        "has_lower": m["lower_max"] is not None,
        "smoke_r": 144.0 / m["scale"],
        "ghost": (build_ghost(ghost, ghost["first_seen_tick"], meta["tick_rate"], m) if ghost
                  else build_ref_ghost(ref[0], ref[1], meta["tick_rate"], m) if ref else None),
        "fog": fog,
    }

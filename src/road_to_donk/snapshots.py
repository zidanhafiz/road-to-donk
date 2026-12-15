"""Snapshots: the state of every player, sampled at SNAPSHOT_HZ during live rounds (Phase 7 G1).

Built from the stored tables only (ticks, rounds, bomb, economy, meta.json), no re-parse.
One row per (sample tick, alive player). Every column except the identity columns and
`since_contact` is information the player knew at that moment.

SAMPLING
  Sample ticks per round: freeze_end_tick + k * (tick_rate / SNAPSHOT_HZ), k = 0, 1, ... up to
  the last live tick of the round (end_tick). Each target maps to the latest stored tick at or
  before it, so every `tick` exists in ticks.parquet.
  Dead players: no rows from the first sample where health is 0 (dead players make no decisions).
  Bots (steamid 0) get no rows but count as alive players and as enemies that can be spotted.

COLUMNS
  demo_id, round_num, tick, steamid, side ("CT"/"T" from team_num), source, map (without "de_")
  x, y, z         own position
  speed           horizontal speed sqrt(vx^2 + vy^2), units/s
  hp              health
  clock           seconds since freeze end (round timer on the HUD)
  bomb_planted    1 when the bomb was planted at or before this tick (announced by the game)
  since_plant     seconds since the plant; null before the plant
  alive_own       alive players on the own team, self included (HUD)
  alive_enemy     alive enemies (HUD)
  team_equip      mean own-team equipment value at freeze end ($, from `economy`; seen in buy time)
  util_he, util_flash, util_smoke, util_fire   grenades carried
  mates_near      alive teammates (self excluded) within MATE_NEAR_UNITS (3D) of the player
  enemies_known   alive enemies the team radar knows about: an enemy is known when the
                  spotted_mask of that enemy had the bit of an alive player of the own team
                  (the player included) set within the last RADAR_MEMORY_SECONDS. This is the
                  team-level OR of the in-game radar. Dead enemies are never counted (kill feed).
  known_enemy_dist  3D distance from the player to the nearest known enemy, measured to the
                  enemy's LAST KNOWN position (where it stood on the last tick it was spotted by
                  the team), never its current position. Null when no enemy is known.
  since_contact   seconds since the player's own last contact in this round: the player's bit was
                  set in an alive enemy's spotted_mask (player saw an enemy) or an alive enemy's
                  bit was set in the player's spotted_mask (an enemy saw the player). Null when no
                  contact yet. Being seen is not always known to the player: use this column to
                  pick candidate decision points (G5 "no contact in the last 1-2 s"), not as a
                  similarity feature.
  snapshot_version  SNAPSHOT_VERSION used to build the row

spotted_mask bit of a player = meta.json `slots` (controller entity index - 1), see parse.py.
The flag lags ray-cast visibility by ~170-300 ms (decision log); fine at 2 Hz.
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import polars as pl

from road_to_donk import store
from road_to_donk.config import (
    GHOST_ALIVE_SCALE, GHOST_EQUIP_SCALE, GHOST_POS_SCALE, GHOST_TIME_SCALE, GHOST_UTIL_SCALE,
    GHOST_Z_WEIGHT, MATE_NEAR_UNITS, RADAR_MEMORY_SECONDS, SNAPSHOT_HZ, SNAPSHOT_KNOWN_SCALE,
    SNAPSHOT_VERSION,
)

UTIL = ["util_he", "util_flash", "util_smoke", "util_fire"]
TICK_COLS = ["tick", "steamid", "round_num", "x", "y", "z", "vx", "vy", "health", "team_num", "spotted_mask", *UTIL]
FILE = "snapshots.parquet"
BOT_ID_STRIDE = 10  # bot pseudo id = team_num * stride + order within the tick + 1 (21, 22, 31, ...)
BOT_ID_LIMIT = 100  # ids below this are bots; real steamids are ~7.6e16


def _pivot(ticks: pl.DataFrame, players: np.ndarray):
    """Tick-major dense arrays (T x P) from the long ticks table. Missing (tick, player) = absent."""
    tk = np.unique(ticks["tick"].to_numpy())
    ti = np.searchsorted(tk, ticks["tick"].to_numpy())
    pi = np.searchsorted(players, ticks["steamid"].to_numpy())
    T, P = len(tk), len(players)

    def grid(col, dtype, fill):
        a = np.full((T, P), fill, dtype=dtype)
        a[ti, pi] = ticks[col].fill_null(fill).to_numpy().astype(dtype)
        return a

    rnd = np.zeros(T, dtype=np.int32)
    rnd[ti] = ticks["round_num"].to_numpy()
    g = {
        "x": grid("x", np.float32, np.nan), "y": grid("y", np.float32, np.nan), "z": grid("z", np.float32, np.nan),
        "vx": grid("vx", np.float32, 0.0), "vy": grid("vy", np.float32, 0.0),
        "hp": grid("health", np.int16, 0), "team": grid("team_num", np.int8, 0),
        "mask": grid("spotted_mask", np.uint64, 0),
        **{u: grid(u, np.int8, 0) for u in UTIL},
    }
    return tk, rnd, g


def _last_true(flag: np.ndarray, starts: np.ndarray, ends: np.ndarray) -> np.ndarray:
    """Per column, index of the latest True row at or before each row, reset per round slice; -1 if none."""
    idx = np.where(flag, np.arange(flag.shape[0])[:, None], -1)
    out = np.empty_like(idx)
    for a, b in zip(starts, ends):
        out[a:b] = np.maximum.accumulate(idx[a:b], axis=0)
    return out


def build_snapshots(ticks: pl.DataFrame, rounds: pl.DataFrame, bomb: pl.DataFrame, economy: pl.DataFrame,
                    meta: dict) -> pl.DataFrame:
    """Snapshot table of one demo (definitions in the module docstring)."""
    rate = float(meta["tick_rate"])
    slots = {int(k): int(v) for k, v in meta["slots"].items()}
    ticks = ticks.select(TICK_COLS)
    if not ticks["tick"].is_sorted():  # stored ticks are already sorted; avoid a copy
        ticks = ticks.sort("tick")
    if (ticks["steamid"] == 0).any():
        # Bots (steamid 0, e.g. replacing a disconnected FACEIT player) have no unique identity:
        # give each a pseudo id per (tick, team, order) so it counts as alive and can be spotted,
        # but it gets no rows and no spotter bit (its controller slot is unknown).
        ticks = ticks.with_columns(
            pl.when(pl.col("steamid") == 0)
            .then((pl.col("team_num") * BOT_ID_STRIDE + pl.int_range(pl.len()).over("tick", "steamid", "team_num") + 1)
                  .cast(pl.UInt64))
            .otherwise(pl.col("steamid")).alias("steamid")
        )
    if ticks.is_empty():
        return _empty()
    players = np.unique(ticks["steamid"].to_numpy())
    P = len(players)
    tk, rnd, g = _pivot(ticks, players)
    bit = np.array([np.uint64(1) << np.uint64(slots[int(s)]) if int(s) in slots else np.uint64(0) for s in players],
                   dtype=np.uint64)

    team, mask = g["team"], g["mask"]
    alive = (g["hp"] > 0) & ((team == 2) | (team == 3))
    # OR of the spotted_mask bits of each team's alive players, per tick
    team_bits = {s: np.bitwise_or.reduce(np.where(alive & (team == s), bit[None, :], np.uint64(0)), axis=1)
                 for s in (2, 3)}
    opp_bits = np.where(team == 2, team_bits[3][:, None], np.where(team == 3, team_bits[2][:, None], np.uint64(0)))
    # spotted[t, q]: alive q is on the radar of q's enemies (an alive enemy's bit is in q's mask)
    spotted = alive & ((mask & opp_bits) != 0)
    # saw[t, p]: p's bit is set in the mask of some alive enemy of p
    saw = np.zeros_like(alive)
    for p in range(P):
        if bit[p] == 0:
            continue
        enemy = alive & (team == (5 - team[:, p:p + 1])) & (team[:, p:p + 1] > 0)
        saw[:, p] = (enemy & ((mask & bit[p]) != 0)).any(axis=1)
    contact = alive & (spotted | saw)

    # Round slices (ticks are sorted, rounds contiguous) and sample indices
    live = rounds.filter(~pl.col("is_knife_round")).select("round_num", "freeze_end_tick")
    freeze = dict(live.iter_rows())
    bounds = np.flatnonzero(np.diff(rnd)) + 1
    starts = np.concatenate([[0], bounds])
    ends = np.concatenate([bounds, [len(tk)]])
    step = rate / SNAPSHOT_HZ
    sample = []
    for a, b in zip(starts, ends):
        f = freeze.get(int(rnd[a]), int(tk[a]))
        targets = f + np.arange(0, (tk[b - 1] - f) / step + 1) * step
        i = np.searchsorted(tk[a:b], targets, side="right") - 1
        sample.append(a + np.unique(i[i >= 0]))
    I = np.concatenate(sample) if sample else np.zeros(0, dtype=np.int64)

    last_spot = _last_true(spotted, starts, ends)[I]  # (n, P)
    last_contact = _last_true(contact, starts, ends)[I]
    mem = RADAR_MEMORY_SECONDS * rate
    tki = tk[I]
    A = alive[I]
    TM = team[I].astype(np.int16)
    pos = np.stack([g["x"][I], g["y"][I], g["z"][I]], axis=2)  # (n, P, 3)
    known = A & (last_spot >= 0) & ((tki[:, None] - tk[np.maximum(last_spot, 0)]) <= mem)
    cols = np.arange(P)[None, :]
    lkp = np.stack([g[c][np.maximum(last_spot, 0), cols] for c in ("x", "y", "z")], axis=2)  # last known pos

    same = (TM[:, :, None] == TM[:, None, :]) & A[:, :, None] & A[:, None, :]
    enemy = (TM[:, :, None] == 5 - TM[:, None, :]) & (TM[:, :, None] > 0) & A[:, :, None] & A[:, None, :]
    alive_own = same.sum(axis=2)
    alive_enemy = enemy.sum(axis=2)
    d_now = np.linalg.norm(pos[:, :, None, :] - pos[:, None, :, :], axis=3)
    mate = same & ~np.eye(P, dtype=bool)[None]
    mates_near = (mate & (d_now <= MATE_NEAR_UNITS)).sum(axis=2)
    kq = enemy & known[:, None, :]
    enemies_known = kq.sum(axis=2)
    d_known = np.where(kq, np.linalg.norm(pos[:, :, None, :] - lkp[:, None, :, :], axis=3), np.inf)
    known_dist = d_known.min(axis=2)
    since_contact = np.where(last_contact >= 0, (tki[:, None] - tk[np.maximum(last_contact, 0)]) / rate, np.nan)

    n_i, p_i = np.nonzero(A & (players >= BOT_ID_LIMIT)[None, :])  # rows: alive players (no bots) at sample ticks
    ii = I[n_i]
    df = pl.DataFrame({
        "round_num": rnd[ii], "tick": tk[ii], "steamid": players[p_i].astype(np.uint64),
        "team_num": TM[n_i, p_i],
        "x": g["x"][ii, p_i], "y": g["y"][ii, p_i], "z": g["z"][ii, p_i],
        "speed": np.hypot(g["vx"][ii, p_i], g["vy"][ii, p_i]).astype(np.float32),
        "hp": g["hp"][ii, p_i],
        "alive_own": alive_own[n_i, p_i].astype(np.int8), "alive_enemy": alive_enemy[n_i, p_i].astype(np.int8),
        **{u: g[u][ii, p_i] for u in UTIL},
        "mates_near": mates_near[n_i, p_i].astype(np.int8),
        "enemies_known": enemies_known[n_i, p_i].astype(np.int8),
        "known_enemy_dist": known_dist[n_i, p_i].astype(np.float32),
        "since_contact": since_contact[n_i, p_i].astype(np.float32),
    }).with_columns(
        pl.when(pl.col("known_enemy_dist").is_finite()).then(pl.col("known_enemy_dist")).alias("known_enemy_dist"),
        pl.col("since_contact").fill_nan(None),
    )

    equip = economy.group_by("round_num", "team_num").agg(pl.col("equip_freeze").mean().cast(pl.Float32)
                                                          .alias("team_equip"))
    plants = bomb.group_by("round_num").agg(pl.col("tick").min().alias("_plant"))
    df = (
        df.join(equip.with_columns(pl.col("round_num").cast(pl.Int32), pl.col("team_num").cast(pl.Int16)),
                on=["round_num", "team_num"], how="left")
        .join(plants.with_columns(pl.col("round_num").cast(pl.Int32), pl.col("_plant").cast(pl.Int64)),
              on="round_num", how="left")
        .join(live.with_columns(pl.col("round_num").cast(pl.Int32)), on="round_num", how="left")
    )
    planted = pl.col("_plant").is_not_null() & (pl.col("_plant") <= pl.col("tick"))
    df = df.with_columns(
        pl.lit(meta["demo_id"]).alias("demo_id"),
        pl.when(pl.col("team_num") == 3).then(pl.lit("CT")).otherwise(pl.lit("T")).alias("side"),
        pl.lit(meta["source"]).alias("source"),
        pl.lit(meta["map_name"].removeprefix("de_")).alias("map"),
        ((pl.col("tick") - pl.col("freeze_end_tick").fill_null(pl.col("tick"))) / rate).cast(pl.Float32).alias("clock"),
        planted.cast(pl.Int8).alias("bomb_planted"),
        pl.when(planted).then((pl.col("tick") - pl.col("_plant")) / rate).cast(pl.Float32).alias("since_plant"),
        pl.lit(SNAPSHOT_VERSION, dtype=pl.Int16).alias("snapshot_version"),
    )
    return df.select(COLUMNS).sort("round_num", "tick", "steamid")


COLUMNS = [
    "demo_id", "round_num", "tick", "steamid", "side", "source", "map",
    "x", "y", "z", "speed", "hp", "clock", "bomb_planted", "since_plant",
    "alive_own", "alive_enemy", "team_equip", *UTIL,
    "mates_near", "enemies_known", "known_enemy_dist", "since_contact", "snapshot_version",
]


def _empty() -> pl.DataFrame:
    text = {"demo_id", "side", "source", "map"}
    return pl.DataFrame(schema={c: pl.String if c in text else pl.Float32 for c in COLUMNS})


# --- Cache ------------------------------------------------------------------------------

def _path(demo_id: str) -> Path:
    return store.demo_dir(demo_id) / FILE


def build_for_demo(demo_id: str, meta: dict | None = None, tables: dict[str, pl.DataFrame] | None = None
                   ) -> pl.DataFrame:
    """Build and write data/parsed/<demo_id>/snapshots.parquet (tables read from disk if not given)."""
    meta = meta or store.read_meta(demo_id)
    d = store.demo_dir(demo_id)
    t = tables or {}

    def table(name: str, columns: list[str] | None = None) -> pl.DataFrame:
        return t[name] if name in t else pl.read_parquet(d / f"{name}.parquet", columns=columns)

    df = build_snapshots(table("ticks", TICK_COLS), table("rounds"), table("bomb"), table("economy"), meta)
    df.write_parquet(_path(demo_id))
    return df


def is_fresh(demo_id: str) -> bool:
    """Cache is valid: file exists, built with SNAPSHOT_VERSION, and newer than ticks.parquet (re-ingest)."""
    f = _path(demo_id)
    if not f.exists():
        return False
    ticks = store.demo_dir(demo_id) / "ticks.parquet"
    if ticks.exists() and ticks.stat().st_mtime > f.stat().st_mtime:
        return False
    v = pl.read_parquet(f, columns=["snapshot_version"], n_rows=1)
    return v.is_empty() or int(v["snapshot_version"][0]) == SNAPSHOT_VERSION


def load_snapshots(demo_id: str) -> pl.DataFrame:
    """Snapshots of one demo, from cache; built on first read or when stale."""
    return pl.read_parquet(_path(demo_id)) if is_fresh(demo_id) else build_for_demo(demo_id)


def load_all(sources: tuple[str, ...] | None = None, maps: tuple[str, ...] | None = None) -> pl.DataFrame:
    """Snapshots of all ingested demos (optionally filtered by source and map), one demo at a time."""
    out = []
    for m in store.all_metas():
        if sources and m["source"] not in sources:
            continue
        if maps and m["map_name"].removeprefix("de_") not in maps:
            continue
        out.append(load_snapshots(m["demo_id"]))
    return pl.concat(out, how="vertical_relaxed") if out else _empty()


def build_all(force: bool = False, log=print) -> list[dict]:
    """Build the cache for every ingested demo, one at a time. Returns per-demo timing and size."""
    stats = []
    for m in store.all_metas():
        demo_id = m["demo_id"]
        if not force and is_fresh(demo_id):
            continue
        t0 = time.perf_counter()
        df = build_for_demo(demo_id, meta=m)
        s = {"demo_id": demo_id, "source": m["source"], "rows": df.height,
             "seconds": round(time.perf_counter() - t0, 2), "bytes": _path(demo_id).stat().st_size}
        stats.append(s)
        log(f"{demo_id}: {s['rows']} rows, {s['seconds']}s, {s['bytes'] / 1e6:.2f} MB")
        del df
    return stats


# --- Nearest neighbours (demo for G5; G5 owns the real search) ---------------------------

NN_GROUP = ("map", "side", "bomb_planted")


def _features(df: pl.DataFrame) -> np.ndarray:
    """Scaled feature matrix: Euclidean distance on it = the weighted distance of the plan (G5 step 3)."""
    s = [
        pl.col("x") / GHOST_POS_SCALE, pl.col("y") / GHOST_POS_SCALE, pl.col("z") * GHOST_Z_WEIGHT / GHOST_POS_SCALE,
        pl.col("clock") / GHOST_TIME_SCALE,
        pl.col("alive_own") / GHOST_ALIVE_SCALE, pl.col("alive_enemy") / GHOST_ALIVE_SCALE,
        pl.col("team_equip").fill_null(0) / GHOST_EQUIP_SCALE,
        *(pl.col(u) / GHOST_UTIL_SCALE for u in UTIL),
        pl.col("mates_near") / SNAPSHOT_KNOWN_SCALE, pl.col("enemies_known") / SNAPSHOT_KNOWN_SCALE,
    ]
    return df.select(s).to_numpy().astype(np.float32)


def nearest_snapshots(query: dict, candidates: pl.DataFrame, k: int = 10,
                      min_since_contact: float | None = None) -> pl.DataFrame:
    """k candidate snapshots closest to one snapshot row, same map + side + bomb status.

    Brute-force NumPy distance; one candidate per (demo, round, player). `min_since_contact`
    keeps only candidates without own contact in that many seconds (null = no contact yet).
    """
    c = candidates.filter(*(pl.col(col) == query[col] for col in NN_GROUP))
    if min_since_contact is not None:
        c = c.filter(pl.col("since_contact").is_null() | (pl.col("since_contact") >= min_since_contact))
    if c.is_empty():
        return c.with_columns(pl.lit(None, dtype=pl.Float32).alias("distance"))
    q = _features(pl.DataFrame([query]).select(c.columns).cast(c.schema))
    d = np.sqrt(((_features(c) - q) ** 2).sum(axis=1))
    top = np.argpartition(d, min(len(d) - 1, 50 * k))[: 50 * k]  # enough rows to dedupe from
    return (
        c[top].with_columns(pl.Series("distance", d[top]))
        .sort("distance").unique(["demo_id", "round_num", "steamid"], keep="first", maintain_order=True)
        .head(k)
    )

"""Win probability (Phase 7 G2): empirical lookup table of the CT round-win rate per game state.

STATE POINTS (from the event tables kills, bomb, economy, rounds and meta.json; never from ticks)
  One point at freeze end and one after every kill and after the plant, per round. Each point:
  alive_ct, alive_t   players alive (0-5)
  bomb_planted        1 once the bomb is planted in this round
  time_bucket         0/1/2; before a plant from seconds since freeze end, after a plant from
                      seconds since the plant (edges in config.WP_TIME_BUCKETS)
  buy_ct, buy_t       eco / force / full from the team's mean equipment at freeze end
                      (config.WP_BUY_ECO_MAX, WP_BUY_FULL_MIN); null when the round has no economy rows
  ct_win              1 if CT won the round (the value the table averages)
  Two kills on the same tick are applied in table order, so the second sees the first one's state.

KEY, LEVELS AND SMOOTHING
  The table keeps counts (ct_wins, n) per demo and per full key, so any coarser level is a sum.
  Levels, finest first:
    0 full key, 1 without time bucket, 2 without buy class, 3 without bomb status
    (alive_ct, alive_t), 4 alive difference only, 5 all points.
  Levels 4 and 5 are safety nets beyond the plan's order. A level whose key has a null (round
  without economy rows) is skipped.
  Default (hierarchical smoothing, config.WP_SMOOTHING = k > 0): from the coarsest level down,
    p_i = (ct_wins_i + k * p_{i+1}) / (n_i + k)
  so a small cell is pulled toward its parent level instead of being dropped. The returned level
  and n are those of the finest level with data.
  With k = 0 (plain backoff, kept for validation): the first level whose cell has
  n >= config.WP_MIN_CELL is used as is.
  Non-terminal values are clipped to [config.WP_CLIP, 1 - config.WP_CLIP], so no game state that is
  still open reads as certain; terminal states keep 0 / 1.

LEAVE-OWN-DEMO-OUT
  When scoring a demo that is in the table, that demo's counts are subtracted first, so a demo
  never sees its own outcome. Validation uses the same code path (leave-one-demo-out).

TERMINAL STATES (decided by rule, not stored in the table)
  alive_ct == 0                       -> CT win probability 0 (T eliminated CT)
  alive_t == 0 and bomb not planted   -> 1 (CT eliminated T)
  With the bomb down and T dead, CT still has to defuse: looked up in the table.

EDGE CASES
  - Knife rounds and rounds without a CT/T winner are skipped.
  - Kills outside [freeze_end_tick, end_tick] are ignored: warmup, freeze time, and kills after
    the round was decided (between end_tick and official_end_tick, and later).
  - Every death of a player lowers that player's side: kills by enemies, team kills, suicides,
    and world deaths (fall, bomb). Kill rows with no victim side (non-player entities) are ignored.
  - Bots (steamid 0) are players: their deaths count. They are not in `economy` (steamid > 0 only),
    so team size is not taken from economy: both teams start at config.WP_TEAM_SIZE. Checked against
    ticks at freeze end in all 61 demos (FACEIT fills a disconnected slot with a bot; pro demos have
    a sixth economy row per team for the coach, equipment 0).
  - Coaches and players with equipment 0 are left out of the team's mean equipment.
  - Alive counts are clamped to [0, WP_TEAM_SIZE]. A player who disconnects while alive without a
    bot taking over is not visible in events and stays counted as alive (see alive_check).
  - Only the first plant of a round counts.

PERSPECTIVE
  All values are CT win probability (wp_ct). `side_wp` turns one into a team's own probability.
  This table uses enemy economy and enemy alive counts: it evaluates outcomes, it is not decision
  context, so it does not break the "only what the player knew" rule.
"""

from __future__ import annotations

import time
from functools import cache
from pathlib import Path

import numpy as np
import polars as pl

from road_to_donk import store
from road_to_donk.config import (
    OUTPUT_DIR, WINPROB_PATH, WINPROB_VERSION, WP_BUY_ECO_MAX, WP_BUY_FULL_MIN, WP_CLIP, WP_MIN_CELL,
    WP_SMOOTHING, WP_TEAM_SIZE, WP_TIME_BUCKETS,
)

CT, T = "ct", "t"
KILL_SIDE = {"counter-terrorist": CT, "terrorist": T}  # kills.attacker_side / victim_side
TEAM_SIDE = {3: CT, 2: T}  # economy.team_num, rounds.winner
EVENTS = ("freeze_end", "plant", "kill", "round_end")

KEY = ["alive_ct", "alive_t", "bomb_planted", "time_bucket", "buy_ct", "buy_t"]
LEVELS: list[list[str]] = [
    KEY,
    ["alive_ct", "alive_t", "bomb_planted", "buy_ct", "buy_t"],
    ["alive_ct", "alive_t", "bomb_planted"],
    ["alive_ct", "alive_t"],
    ["alive_diff"],
    ["_all"],
]
LEVEL_NAMES = ("full", "no_time", "no_buy", "no_bomb", "alive_diff", "all")
TERMINAL_LEVEL = -1
TABLE_COLS = ["demo_id", "source", "map", *KEY, "ct_wins", "n"]


# --- State points --------------------------------------------------------------------------------

def buy_class(equip: pl.Expr) -> pl.Expr:
    """eco / force / full from a team's mean equipment value at freeze end; null stays null."""
    return (
        pl.when(equip.is_null()).then(None)
        .when(equip < WP_BUY_ECO_MAX).then(pl.lit("eco"))
        .when(equip < WP_BUY_FULL_MIN).then(pl.lit("force"))
        .otherwise(pl.lit("full"))
    )


def time_bucket(clock_s: pl.Expr, since_plant_s: pl.Expr, planted: pl.Expr) -> pl.Expr:
    """0/1/2: seconds since freeze end before a plant, seconds since the plant after it."""
    pre_lo, pre_hi = WP_TIME_BUCKETS["pre_plant"]
    post_lo, post_hi = WP_TIME_BUCKETS["post_plant"]
    pre = (clock_s >= pre_lo).cast(pl.Int8) + (clock_s >= pre_hi).cast(pl.Int8)
    post = (since_plant_s >= post_lo).cast(pl.Int8) + (since_plant_s >= post_hi).cast(pl.Int8)
    return pl.when(planted == 1).then(post).otherwise(pre).cast(pl.Int8)


def team_buys(economy: pl.DataFrame) -> pl.DataFrame:
    """Per round: mean equipment and buy class of each team (players with equipment > 0)."""
    if economy.is_empty():
        return pl.DataFrame(schema={"round_num": pl.Int32, "equip_ct": pl.Float64, "equip_t": pl.Float64,
                                    "buy_ct": pl.String, "buy_t": pl.String})
    eq = (
        economy.filter(pl.col("equip_freeze") > 0)
        .group_by("round_num")
        .agg(pl.col("equip_freeze").filter(pl.col("team_num") == 3).mean().alias("equip_ct"),
             pl.col("equip_freeze").filter(pl.col("team_num") == 2).mean().alias("equip_t"))
    )
    return eq.with_columns(buy_class(pl.col("equip_ct")).alias("buy_ct"),
                           buy_class(pl.col("equip_t")).alias("buy_t"))


def live_rounds(rounds: pl.DataFrame) -> pl.DataFrame:
    """Rounds that count: not a knife round, with a CT or T winner."""
    return (
        rounds.filter(~pl.col("is_knife_round").fill_null(False) & pl.col("winner").is_in([2, 3])
                      & pl.col("freeze_end_tick").is_not_null() & pl.col("end_tick").is_not_null())
        .select("round_num", "freeze_end_tick", "end_tick",
                (pl.col("winner") == 3).cast(pl.Int8).alias("ct_win"))
    )


def _round_events(rounds: pl.DataFrame, kills: pl.DataFrame, bomb: pl.DataFrame) -> pl.DataFrame:
    """Kills and the first plant inside each live round, in the order they change the state."""
    r = rounds.select("round_num", "freeze_end_tick", "end_tick").sort("freeze_end_tick")
    k = (
        kills.with_row_index("_idx").with_columns(pl.col("_idx").cast(pl.Int64))
        .with_columns(pl.col("victim_side").replace_strict(KILL_SIDE, default=None).alias("victim_side"),
                      pl.col("attacker_side").replace_strict(KILL_SIDE, default=None).alias("actor_side"))
        .filter(pl.col("victim_side").is_not_null())
        .select(pl.col("tick").cast(pl.Int64), "_idx", pl.lit("kill").alias("event"),
                pl.col("attacker_steamid").cast(pl.UInt64).alias("actor_steamid"), "actor_side",
                pl.col("victim_steamid").cast(pl.UInt64), "victim_side")
        .sort("tick")
        .join_asof(r.with_columns(pl.col("freeze_end_tick").cast(pl.Int64)),
                   left_on="tick", right_on="freeze_end_tick", strategy="backward")
        .filter(pl.col("round_num").is_not_null() & (pl.col("tick") <= pl.col("end_tick")))
        .drop("freeze_end_tick", "end_tick")
    )
    p = (
        bomb.join(r, on="round_num", how="inner")
        .filter(pl.col("tick").is_between(pl.col("freeze_end_tick"), pl.col("end_tick")))
        .sort("tick").group_by("round_num", maintain_order=True).first()
        .select(pl.col("tick").cast(pl.Int64), pl.lit(-1, pl.Int64).alias("_idx"), pl.lit("plant").alias("event"),
                pl.col("steamid").cast(pl.UInt64).alias("actor_steamid"), pl.lit(T).alias("actor_side"),
                pl.lit(None, pl.UInt64).alias("victim_steamid"), pl.lit(None, pl.String).alias("victim_side"),
                "round_num")
    )
    return pl.concat([k, p.select(k.columns)], how="vertical_relaxed")


def state_points(tables: dict[str, pl.DataFrame], tick_rate: float, demo_id: str = "",
                 source: str = "", map_name: str = "") -> pl.DataFrame:
    """State points of one demo from its event tables (rounds, kills, bomb, economy).

    One row per point, ordered by round then `seq` (0 = freeze end). Columns: identity, `event`
    (freeze_end / kill / plant), `tick`, `clock_s`, `since_plant_s`, the state key, `terminal`,
    `ct_win`, and for events the actor (killer or planter) and victim with their sides (ct / t).
    """
    rounds = live_rounds(tables["rounds"])
    ev = _round_events(rounds, tables["kills"], tables["bomb"])
    start = rounds.select(
        "round_num", pl.col("freeze_end_tick").cast(pl.Int64).alias("tick"), pl.lit(-2, pl.Int64).alias("_idx"),
        pl.lit("freeze_end").alias("event"), pl.lit(None, pl.UInt64).alias("actor_steamid"),
        pl.lit(None, pl.String).alias("actor_side"), pl.lit(None, pl.UInt64).alias("victim_steamid"),
        pl.lit(None, pl.String).alias("victim_side"),
    )
    pts = (
        pl.concat([start, ev.select(start.columns)], how="vertical_relaxed")
        # freeze end first, then by tick; a plant before kills on the same tick; kills in table order
        .with_columns(pl.when(pl.col("event") == "freeze_end").then(0)
                      .when(pl.col("event") == "plant").then(1).otherwise(2).alias("_ord"))
        .sort("round_num", "tick", "_ord", "_idx")
        .join(rounds, on="round_num", how="left")
        .join(team_buys(tables["economy"]), on="round_num", how="left")
        .with_columns(
            pl.int_range(pl.len()).over("round_num").alias("seq"),
            (pl.col("event") == "plant").cast(pl.Int8).cum_max().over("round_num").alias("bomb_planted"),
            pl.when(pl.col("event") == "plant").then(pl.col("tick")).forward_fill().over("round_num")
            .alias("_plant_tick"),
            (pl.col("victim_side") == CT).cast(pl.Int8).fill_null(0).cum_sum().over("round_num").alias("_dead_ct"),
            (pl.col("victim_side") == T).cast(pl.Int8).fill_null(0).cum_sum().over("round_num").alias("_dead_t"),
        )
        .with_columns(
            ((pl.col("tick") - pl.col("freeze_end_tick")) / tick_rate).alias("clock_s"),
            ((pl.col("tick") - pl.col("_plant_tick")) / tick_rate).alias("since_plant_s"),
            (WP_TEAM_SIZE - pl.col("_dead_ct").cast(pl.Int32)).clip(0, WP_TEAM_SIZE).cast(pl.Int8).alias("alive_ct"),
            (WP_TEAM_SIZE - pl.col("_dead_t").cast(pl.Int32)).clip(0, WP_TEAM_SIZE).cast(pl.Int8).alias("alive_t"),
        )
        .with_columns(
            time_bucket(pl.col("clock_s"), pl.col("since_plant_s"), pl.col("bomb_planted")).alias("time_bucket"),
            ((pl.col("alive_ct") == 0) | ((pl.col("alive_t") == 0) & (pl.col("bomb_planted") == 0))).alias("terminal"),
        )
    )
    return pts.select(
        pl.lit(demo_id).alias("demo_id"), pl.lit(source).alias("source"), pl.lit(map_name).alias("map"),
        "round_num", pl.col("seq").cast(pl.Int32), "event", "tick", "clock_s", "since_plant_s",
        *KEY, "equip_ct", "equip_t", "terminal", "ct_win",
        "actor_steamid", "actor_side", "victim_steamid", "victim_side",
    )


def demo_state_points(demo_id: str) -> pl.DataFrame:
    """State points of a stored demo (reads rounds, kills, bomb, economy and meta.json)."""
    meta = store.read_meta(demo_id)
    if meta is None:
        raise FileNotFoundError(f"demo {demo_id} not found in {store.demo_dir(demo_id)}")
    tables = store.read_demo_tables(demo_id, ("rounds", "kills", "bomb", "economy"))
    return state_points(tables, float(meta["tick_rate"]), demo_id, meta["source"],
                        meta["map_name"].removeprefix("de_"))


# --- Table ---------------------------------------------------------------------------------------

def cell_counts(points: pl.DataFrame) -> pl.DataFrame:
    """Counts (ct_wins, n) per demo and full key, from non-terminal state points."""
    return (
        points.filter(~pl.col("terminal"))
        .group_by("demo_id", "source", "map", *KEY)
        .agg(pl.col("ct_win").sum().cast(pl.Int64).alias("ct_wins"), pl.len().cast(pl.Int64).alias("n"))
        .sort("demo_id", *KEY, nulls_last=True)
    )


def _table_demos() -> list[dict]:
    """Metas of demos with the four event tables. Pipeline version is not required: these tables
    keep their shape across versions, so the table stays usable while demos are re-ingested."""
    need = ("rounds", "kills", "bomb", "economy")
    return [m for m in store.all_metas()
            if all((store.demo_dir(m["demo_id"]) / f"{n}.parquet").exists() for n in need)]


def all_state_points(demo_ids: list[str] | None = None) -> pl.DataFrame:
    """State points of every stored demo (or the given ones)."""
    ids = demo_ids if demo_ids is not None else [m["demo_id"] for m in _table_demos()]
    return pl.concat([demo_state_points(d) for d in ids], how="vertical_relaxed")


def build_table(path: Path = WINPROB_PATH) -> pl.DataFrame:
    """Count every stored demo's state points and save the table with WINPROB_VERSION."""
    counts = cell_counts(all_state_points()).with_columns(pl.lit(WINPROB_VERSION).alias("winprob_version"))
    path.parent.mkdir(parents=True, exist_ok=True)
    counts.write_parquet(path)
    _read_table.cache_clear()
    return counts


@cache
def _read_table(path: str, mtime: float) -> pl.DataFrame:
    return pl.read_parquet(path)


def load_table(path: Path = WINPROB_PATH, rebuild: bool = True) -> pl.DataFrame:
    """The saved count table. Rebuilt (when `rebuild`) if missing, of another WINPROB_VERSION, or
    if the set of stored demos changed (a new ingest). Building takes a few seconds."""
    if path.exists():
        t = _read_table(str(path), path.stat().st_mtime)
        fresh = t.height and t["winprob_version"][0] == WINPROB_VERSION
        if fresh and not rebuild:
            return t
        if fresh and set(t["demo_id"].unique()) == {m["demo_id"] for m in _table_demos()}:
            return t
    if not rebuild:
        raise FileNotFoundError(f"{path} missing or stale; run `road-to-donk winprob`")
    return build_table(path)


# --- Lookup --------------------------------------------------------------------------------------

def _with_derived(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns((pl.col("alive_ct").cast(pl.Int8) - pl.col("alive_t").cast(pl.Int8)).alias("alive_diff"),
                           pl.lit(1, pl.Int8).alias("_all"))


def predict(points: pl.DataFrame, table: pl.DataFrame, *, levels: list[list[str]] = LEVELS,
            min_cell: int = WP_MIN_CELL, leave_own_demo_out: bool = True,
            source: str | None = None, smoothing: float | None = None,
            clip: float | None = None) -> pl.DataFrame:
    """Add `wp_ct` (CT win probability), `wp_n` (state points in the cell used) and `wp_level`
    (index into `levels`, -1 for a terminal state) to state points.

    `leave_own_demo_out`: subtract the counts of each point's own demo before the lookup.
    `source`: use only table rows of this source (faceit / pro).
    `smoothing`: pseudo-count k of the hierarchical smoothing (default config.WP_SMOOTHING);
    0 = plain backoff with `min_cell`. `clip`: non-terminal values are clipped to
    [clip, 1 - clip] (default config.WP_CLIP; 0 = no clipping).
    """
    k = WP_SMOOTHING if smoothing is None else smoothing
    clip = WP_CLIP if clip is None else clip
    tab = _with_derived(table if source is None else table.filter(pl.col("source") == source))
    out = _with_derived(points).with_row_index("_row")
    wp = pl.lit(None, pl.Float64)
    n = pl.lit(None, pl.Int64)
    lvl = pl.lit(None, pl.Int8)
    for i in reversed(range(len(levels))):  # build the when-chain from the coarsest level up
        keys = levels[i]
        tot = tab.group_by(keys).agg(pl.col("ct_wins").sum().alias(f"_w{i}"), pl.col("n").sum().alias(f"_n{i}"))
        out = out.join(tot, on=keys, how="left", nulls_equal=False)
        if leave_own_demo_out:
            own = (tab.group_by("demo_id", *keys)
                   .agg(pl.col("ct_wins").sum().alias(f"_ow{i}"), pl.col("n").sum().alias(f"_on{i}")))
            out = (out.join(own, on=["demo_id", *keys], how="left", nulls_equal=False)
                   .with_columns((pl.col(f"_w{i}") - pl.col(f"_ow{i}").fill_null(0)).alias(f"_w{i}"),
                                 (pl.col(f"_n{i}") - pl.col(f"_on{i}").fill_null(0)).alias(f"_n{i}"))
                   .drop(f"_ow{i}", f"_on{i}"))
        keys_ok = pl.all_horizontal(*(pl.col(c).is_not_null() for c in keys))
        coarsest = i == len(levels) - 1
        if k > 0:  # hierarchical smoothing: any data at this level, shrunk toward the level above
            usable = keys_ok & (pl.col(f"_n{i}") > 0)
            value = (pl.col(f"_w{i}") / pl.col(f"_n{i}") if coarsest
                     else (pl.col(f"_w{i}") + k * wp) / (pl.col(f"_n{i}") + k))
        else:  # plain backoff
            usable = (pl.col(f"_n{i}") > 0) if coarsest else keys_ok & (pl.col(f"_n{i}") >= min_cell)
            value = pl.col(f"_w{i}") / pl.col(f"_n{i}")
        wp = pl.when(usable).then(value).otherwise(wp)
        n = pl.when(usable).then(pl.col(f"_n{i}")).otherwise(n)
        lvl = pl.when(usable).then(pl.lit(i, pl.Int8)).otherwise(lvl)
    term_wp = pl.when(pl.col("alive_ct") == 0).then(0.0).otherwise(1.0)
    out = out.with_columns(
        pl.when(pl.col("terminal")).then(term_wp).otherwise(wp.clip(clip, 1.0 - clip)).alias("wp_ct"),
        pl.when(pl.col("terminal")).then(None).otherwise(n).cast(pl.Int64).alias("wp_n"),
        pl.when(pl.col("terminal")).then(pl.lit(TERMINAL_LEVEL, pl.Int8)).otherwise(lvl).alias("wp_level"),
    )
    return out.sort("_row").select(*points.columns, "wp_ct", "wp_n", "wp_level")


def side_wp(wp_ct: pl.Expr, side: pl.Expr | str) -> pl.Expr:
    """A team's own win probability from the CT win probability; `side` is "ct" or "t"."""
    side = pl.lit(side) if isinstance(side, str) else side
    return pl.when(side == CT).then(wp_ct).when(side == T).then(1.0 - wp_ct).otherwise(None)


# --- Per-demo output (consumed by moments, death summary, eval bar) ------------------------------

def demo_winprob(demo_id: str, table: pl.DataFrame | None = None) -> pl.DataFrame:
    """Every state point of a demo with CT win probability before and after it.

    The state point of an event is the state *after* it; `wp_ct_before` is the previous point of the
    same round (for freeze end: the same value). Own demo counts are left out of the table.
    """
    table = load_table() if table is None else table
    pts = predict(demo_state_points(demo_id), table)
    return pts.with_columns(
        pl.col("wp_ct").shift(1).over("round_num").fill_null(pl.col("wp_ct")).alias("wp_ct_before"),
        pl.col("wp_n").shift(1).over("round_num").alias("wp_n_before"),
        pl.col("wp_level").shift(1).over("round_num").alias("wp_level_before"),
    ).rename({"wp_ct": "wp_ct_after", "wp_n": "wp_n_after", "wp_level": "wp_level_after"})


def player_events(demo_id: str, steamid: int, table: pl.DataFrame | None = None) -> pl.DataFrame:
    """Kills, deaths and plants of one player with the win probability of *the player's team*.

    Columns: round_num, seq, tick, event (kill / death / plant), side, wp_before, wp_after,
    wp_delta (after - before), wp_added (kills and plants: wp_delta), wp_lost (deaths:
    before - after), plus the cell n and backoff level after the event.
    A suicide is only a `death` row. A team kill by the player is a `kill` row with the (negative)
    change of the player's own team.
    """
    w = demo_winprob(demo_id, table)
    sid = pl.lit(steamid, pl.UInt64)
    kills = w.filter((pl.col("event") == "kill") & (pl.col("actor_steamid") == sid)
                     & (pl.col("victim_steamid") != sid)).with_columns(
        pl.lit("kill").alias("pevent"), pl.col("actor_side").alias("side"))
    deaths = w.filter((pl.col("event") == "kill") & (pl.col("victim_steamid") == sid)).with_columns(
        pl.lit("death").alias("pevent"), pl.col("victim_side").alias("side"))
    plants = w.filter((pl.col("event") == "plant") & (pl.col("actor_steamid") == sid)).with_columns(
        pl.lit("plant").alias("pevent"), pl.col("actor_side").alias("side"))
    out = pl.concat([kills, deaths, plants]).sort("round_num", "seq")
    out = out.with_columns(side_wp(pl.col("wp_ct_before"), pl.col("side")).alias("wp_before"),
                           side_wp(pl.col("wp_ct_after"), pl.col("side")).alias("wp_after"))
    out = out.with_columns((pl.col("wp_after") - pl.col("wp_before")).alias("wp_delta"))
    return out.select(
        "demo_id", "round_num", "seq", "tick", pl.col("pevent").alias("event"), "side",
        "actor_steamid", "victim_steamid", "alive_ct", "alive_t", "bomb_planted",
        "wp_before", "wp_after", "wp_delta",
        pl.when(pl.col("pevent") != "death").then(pl.col("wp_delta")).alias("wp_added"),
        pl.when(pl.col("pevent") == "death").then(-pl.col("wp_delta")).alias("wp_lost"),
        "wp_n_after", "wp_level_after",
    )


def eval_bar(demo_id: str, table: pl.DataFrame | None = None) -> pl.DataFrame:
    """Per-round step series of CT win probability for the eval bar.

    One row per state point (freeze end, each kill, the plant) plus a `round_end` row at end_tick
    with the result (1 = CT won). The value holds until the next row's tick.
    """
    w = demo_winprob(demo_id, table)
    cols = ["round_num", "seq", "tick", "clock_s", "event", "alive_ct", "alive_t", "bomb_planted",
            "wp_ct_after", "wp_n_after", "wp_level_after"]
    steps = w.select(cols).rename({"wp_ct_after": "wp_ct", "wp_n_after": "wp_n", "wp_level_after": "wp_level"})
    meta = store.read_meta(demo_id)
    rounds = live_rounds(pl.read_parquet(store.demo_dir(demo_id) / "rounds.parquet"))
    last = steps.group_by("round_num").agg(pl.all().sort_by("seq").last())
    end = (
        last.drop("tick", "clock_s", "event", "wp_ct", "wp_n", "wp_level")
        .join(rounds, on="round_num")
        .with_columns(
            (pl.col("seq") + 1).alias("seq"), pl.col("end_tick").cast(pl.Int64).alias("tick"),
            ((pl.col("end_tick") - pl.col("freeze_end_tick")) / float(meta["tick_rate"])).alias("clock_s"),
            pl.lit("round_end").alias("event"), pl.col("ct_win").cast(pl.Float64).alias("wp_ct"),
            pl.lit(None, pl.Int64).alias("wp_n"), pl.lit(TERMINAL_LEVEL, pl.Int8).alias("wp_level"),
        )
        .select(steps.columns)
    )
    return pl.concat([steps, end], how="vertical_relaxed").sort("round_num", "seq")


# --- Validation ----------------------------------------------------------------------------------

NO_TIME_LEVELS = LEVELS[1:]
BASELINE_LEVELS = [["alive_diff"], ["_all"]]


def brier(points: pl.DataFrame) -> float:
    return float(((points["wp_ct"] - points["ct_win"]) ** 2).mean())


def _bootstrap_diff(a: pl.DataFrame, b: pl.DataFrame, reps: int = 2000, seed: int = 7) -> tuple[float, float]:
    """95% interval of Brier(a) - Brier(b) on the same points, resampling whole demos."""
    sq = (a.select("demo_id", ((pl.col("wp_ct") - pl.col("ct_win")) ** 2).alias("sa"))
          .with_columns(((b["wp_ct"] - b["ct_win"]) ** 2).alias("sb"))
          .group_by("demo_id").agg(pl.col("sa").sum(), pl.col("sb").sum(), pl.len()))
    sa, sb, n = sq["sa"].to_numpy(), sq["sb"].to_numpy(), sq["len"].to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(n), size=(reps, len(n)))
    d = sa[idx].sum(1) / n[idx].sum(1) - sb[idx].sum(1) / n[idx].sum(1)
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def validate(points: pl.DataFrame, table: pl.DataFrame) -> dict:
    """Leave-one-demo-out Brier scores on non-terminal state points (see write_report)."""
    pts = points.filter(~pl.col("terminal"))
    models = {
        "table": dict(levels=LEVELS),
        "table_backoff": dict(levels=LEVELS, smoothing=0),
        "no_time": dict(levels=NO_TIME_LEVELS),
        "alive_only": dict(levels=[["alive_ct", "alive_t"], ["alive_diff"], ["_all"]]),
        "alive_diff_baseline": dict(levels=BASELINE_LEVELS),
        "base_rate": dict(levels=[["_all"]]),
    }
    preds = {k: predict(pts, table, **kw) for k, kw in models.items()}
    res: dict = {"n_points": {}, "n_rounds": {}, "brier": {}, "preds": preds}
    for src in ("faceit", "pro", None):
        name = src or "all"
        sel = pl.col("source") == src if src else pl.lit(True)
        res["n_points"][name] = pts.filter(sel).height
        res["n_rounds"][name] = pts.filter(sel).select("demo_id", "round_num").n_unique()
        res["brier"][name] = {k: brier(p.filter(sel)) for k, p in preds.items()}
    # Combined table vs a single-source table, each on its own source's points
    res["by_source"] = {}
    for src in ("faceit", "pro"):
        p = pts.filter(pl.col("source") == src)
        comb = preds["table"].filter(pl.col("source") == src)
        only = predict(p, table, source=src)
        res["by_source"][src] = {"combined": brier(comb), "own_source": brier(only),
                                 "diff_ci": _bootstrap_diff(comb, only), "preds": only}
    res["smoothing"] = {k: {s: brier(predict(pts, table, smoothing=k).filter(
        pl.col("source") == s if s != "all" else pl.lit(True))) for s in ("faceit", "pro", "all")}
        for k in (5, 10, 15, 20, 30)}
    res["min_cell"] = {m: {s: brier(predict(pts, table, min_cell=m, smoothing=0).filter(
        pl.col("source") == s if s != "all" else pl.lit(True))) for s in ("faceit", "pro", "all")}
        for m in (10, 20, 30, 50, 80)}
    res["levels"] = (preds["table"].group_by("wp_level").len().sort("wp_level")
                     .with_columns((pl.col("len") / pl.col("len").sum()).alias("share")))
    return res


def alive_check(demo_ids: list[str] | None = None) -> dict:
    """Compare event-derived alive counts with ticks (health > 0, bots included) one tick after
    each state point. Validation only; state points never read ticks. A point followed by another
    event on the same or the next tick is skipped (ticks already show the later state)."""
    ids = demo_ids if demo_ids is not None else [m["demo_id"] for m in _table_demos()]
    total = bad = 0
    examples = []
    for d in ids:
        pts = (demo_state_points(d).select("round_num", "seq", "event", "tick", "alive_ct", "alive_t")
               .filter((pl.col("tick").shift(-1).over("round_num", order_by="seq") > pl.col("tick") + 1)
                       .fill_null(True)))
        want = (pts["tick"] + 1).unique().implode()
        tk = (pl.read_parquet(store.demo_dir(d) / "ticks.parquet", columns=["tick", "team_num", "health"])
              .filter(pl.col("tick").is_in(want) & pl.col("team_num").is_in([2, 3]))
              .group_by("tick").agg(((pl.col("team_num") == 3) & (pl.col("health") > 0)).sum().alias("true_ct"),
                                    ((pl.col("team_num") == 2) & (pl.col("health") > 0)).sum().alias("true_t"))
              .with_columns((pl.col("tick") - 1).alias("tick")))
        j = pts.join(tk, on="tick", how="inner")
        miss = j.filter((pl.col("alive_ct") != pl.col("true_ct")) | (pl.col("alive_t") != pl.col("true_t")))
        total += j.height
        bad += miss.height
        examples += [{"demo_id": d, **r} for r in miss.head(3).to_dicts()]
    return {"points": total, "mismatch": bad, "examples": examples[:10]}


# --- Report --------------------------------------------------------------------------------------

def _calibration_plot(res: dict, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from road_to_donk.charts import AXIS, COLORS, DPI, GRID, INK, INK2, _style

    _style()
    fig, axes = plt.subplots(1, 2, figsize=(16, 8), dpi=DPI)
    bins = np.linspace(0, 1, 11)
    series = [("faceit", "FACEIT", COLORS["donk FACEIT"]), ("pro", "Pro", COLORS["donk pro"])]
    for ax, (model, title) in zip(axes, [("table", "Lookup table"), ("alive_diff_baseline", "Baseline: alive difference")]):
        ax.plot([0, 1], [0, 1], color=AXIS, linewidth=1.5, linestyle="--", zorder=1)
        p = res["preds"][model]
        for src, label, color in series:
            s = p.filter(pl.col("source") == src)
            x, y = s["wp_ct"].to_numpy(), s["ct_win"].to_numpy()
            b = np.clip(np.digitize(x, bins) - 1, 0, 9)
            xs = [x[b == i].mean() for i in range(10) if (b == i).sum() >= 15]
            ys = [y[b == i].mean() for i in range(10) if (b == i).sum() >= 15]
            ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=8,
                    markeredgecolor="white", markeredgewidth=2, label=f"{label} (Brier {res['brier'][src][model]:.3f})",
                    zorder=3)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_aspect("equal")
        ax.set_title(title, loc="left")
        ax.set_xlabel("Predicted CT win probability (leave-one-demo-out)")
        ax.set_ylabel("Observed CT round wins")
        ax.grid(color=GRID)
        ax.legend(loc="upper left", frameon=False, labelcolor=INK)
    fig.text(0.01, 0.01, "Bins of 0.1 with at least 15 state points. Dashed line = perfect calibration.",
             color=INK2, fontsize=12)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def write_report(out_dir: Path = OUTPUT_DIR, check_alive: bool = True) -> Path:
    """Rebuild the table, validate it (leave-one-demo-out), and write output/winprob.md and
    output/winprob_calibration.png. `check_alive` also compares alive counts with ticks (slower)."""
    t0 = time.perf_counter()
    table = build_table()
    t_build = time.perf_counter() - t0
    t0 = time.perf_counter()
    demo_winprob(table["demo_id"][0], table)
    t_score = time.perf_counter() - t0
    points = all_state_points(sorted(table["demo_id"].unique().to_list()))
    res = validate(points, table)
    png = out_dir / "winprob_calibration.png"
    _calibration_plot(res, png)
    alive = alive_check(sorted(table["demo_id"].unique().to_list())) if check_alive else None

    B = res["brier"]
    rows = [("table", f"Table (full key, smoothing k={WP_SMOOTHING:g})"),
            ("table_backoff", "Table (full key, plain backoff)"), ("no_time", "Table without time bucket"),
            ("alive_only", "Alive counts only (alive_ct, alive_t)"),
            ("alive_diff_baseline", "Baseline: alive difference only"), ("base_rate", "Base rate (constant)")]
    demos = table.select("demo_id", "source").unique()
    lines = [
        "# Win probability (G2): validation",
        "",
        f"_Generated by `road-to-donk winprob`, WINPROB_VERSION {WINPROB_VERSION}. Definitions: `winprob.py`, "
        "constants: `config.py` (`WP_*`)._",
        "",
        "## Data",
        "",
        "| | Demos | Rounds | State points (non-terminal) |",
        "|---|---|---|---|",
        *(f"| {s} | {demos.filter(pl.col('source') == s).height if s != 'all' else demos.height} "
          f"| {res['n_rounds'][s]} | {res['n_points'][s]} |" for s in ("faceit", "pro", "all")),
        "",
        f"Building the table from all demos took {t_build:.1f} s; scoring one demo (`demo_winprob`) "
        f"{t_score * 1000:.0f} ms. Cells (full key) with data: {table.group_by(KEY).len().height}.",
        "",
        f"Settings: buy class eco < ${WP_BUY_ECO_MAX:,.0f} <= force < ${WP_BUY_FULL_MIN:,.0f} <= full "
        f"(team mean at freeze end); time bucket edges {WP_TIME_BUCKETS['pre_plant']} s since freeze end "
        f"before a plant, {WP_TIME_BUCKETS['post_plant']} s since the plant after it; WP_MIN_CELL {WP_MIN_CELL}.",
        "",
        "## Brier score, leave-one-demo-out (lower is better)",
        "",
        "Every state point is scored by a table built without its own demo.",
        "",
        "| Model | FACEIT | Pro | All |",
        "|---|---|---|---|",
        *(f"| {label} | {B['faceit'][k]:.4f} | {B['pro'][k]:.4f} | {B['all'][k]:.4f} |" for k, label in rows),
        "",
        "## Combined table vs single-source table",
        "",
        "Same points, scored by the combined table (FACEIT + pro) and by a table of that source only. "
        "Interval: 95% bootstrap over demos of Brier(combined) - Brier(own source); entirely above 0 "
        "would mean the combined table is worse.",
        "",
        "| Points | Combined | Own source only | Difference | 95% interval |",
        "|---|---|---|---|---|",
        *(f"| {s} | {v['combined']:.4f} | {v['own_source']:.4f} | {v['combined'] - v['own_source']:+.4f} "
          f"| {v['diff_ci'][0]:+.4f} .. {v['diff_ci'][1]:+.4f} |" for s, v in res["by_source"].items()),
        "",
        "## Smoothing pseudo-count (WP_SMOOTHING)",
        "",
        f"Current: {WP_SMOOTHING:g}. Values clipped to [{WP_CLIP:g}, {1 - WP_CLIP:g}].",
        "",
        "| k | FACEIT | Pro | All |",
        "|---|---|---|---|",
        *(f"| {k} | {v['faceit']:.4f} | {v['pro']:.4f} | {v['all']:.4f} |" for k, v in res["smoothing"].items()),
        "",
        "## WP_MIN_CELL (plain backoff only)",
        "",
        f"Current: {WP_MIN_CELL}.",
        "",
        "| WP_MIN_CELL | FACEIT | Pro | All |",
        "|---|---|---|---|",
        *(f"| {m} | {v['faceit']:.4f} | {v['pro']:.4f} | {v['all']:.4f} |" for m, v in res["min_cell"].items()),
        "",
        "## Backoff level used (full table, leave-one-demo-out)",
        "",
        "| Level | Key | Share of points |",
        "|---|---|---|",
        *(f"| {lv} {LEVEL_NAMES[lv]} | {', '.join(LEVELS[lv])} | {sh:.1%} |"
          for lv, _, sh in res["levels"].iter_rows()),
        "",
        "## Calibration",
        "",
        f"![calibration]({png.name})",
        "",
    ]
    if alive is not None:
        lines += [
            "## Alive counts vs ticks",
            "",
            f"Event-derived alive counts compared with ticks (health > 0, bots included) one tick after each "
            f"state point: {alive['mismatch']} of {alive['points']} points differ "
            f"({alive['mismatch'] / max(alive['points'], 1):.2%}).",
            "",
        ]
        if alive["examples"]:
            lines += ["| Demo | Round | Seq | Event | alive CT/T (events) | alive CT/T (ticks) |", "|---|---|---|---|---|---|",
                      *(f"| {e['demo_id'][:24]} | {e['round_num']} | {e['seq']} | {e['event']} | "
                        f"{e['alive_ct']}/{e['alive_t']} | {e['true_ct']}/{e['true_t']} |" for e in alive["examples"]), ""]
    md = out_dir / "winprob.md"
    md.write_text("\n".join(lines), encoding="utf-8")
    return md

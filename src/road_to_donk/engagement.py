"""The single engagement definition used by every table and report.

ENGAGEMENT
  One span of visual contact between target player T and one enemy E within one round.
  Visual contact = `ray_vis` (see visibility.py): E's head or chest is not blocked by the map
  or smoke from T's eye AND that point is inside T's FOV. Contact ticks separated by more
  than GAP_SECONDS start a new engagement. The server spotted flag does NOT form engagements;
  it is only recorded for comparison (`first_spot_tick`).

  first_seen_tick = start_tick = first contact tick (time zero of every timing metric).
  Event window    = [start_tick, end_tick + GAP]: damage, shots and kills in it belong to
                    this engagement.

KEY COLUMNS
  appear_type   "crosshair" if |d_yaw| from the crosshair to E's head at first-seen <= APPEAR_EDGE_DEG,
                otherwise "edge" (E appears at the edge of the screen).
  weapon        weapon of the first shot at E; if none, the weapon of the first damage
  weapon_class  rifle / sniper / pistol / smg / heavy / other (config.WEAPON_CLASS)
  engaged       T shoots at E (attributed shot) or damages E. This is the main analysis set
                for the mechanics metrics.
  outcome       "win"  T kills E in the window (before E kills T)
                "loss" E kills T in the window (before T kills E)
                "trade" both on the same tick; "none" nobody dies.

DUEL FACTS (Phase 7 G4; constants in config.py)
  Lookback bound: every "before first_seen" window below starts no earlier than the end of
  the previous event window with the same enemy (end_tick + GAP + 1), so facts never leak
  from an earlier engagement.

  t_speed_peek / e_speed_peek
                mean horizontal speed (u/s) of T / E over the ticks in
                [first_seen - PEEK_WINDOW_SECONDS, first_seen] (from pairs, so both alive).
  peek_type     from those speeds, moving = speed > HOLD_MAX_SPEED:
                "peek"        T moving, E still (T swings into a holding E)
                "hold"        T still, E moving (E swings into T's angle)
                "both_moving" both moving; "both_still" neither moving.
                Null if a speed is missing.
  enemy_first_seen_tick
                start of E's own contact with T (seen_by: ray-cast + E's FOV, split with the
                same GAP) for this duel: the earliest start among E's contact segments that
                overlap [max(first_seen - GAP, lookback bound), end_tick + GAP]. It can be
                before first_seen when E watched T first. Null if E never saw T in that span.
  saw_first     T saw E strictly before E saw T: enemy_first_seen_tick > first_seen_tick,
                or E never saw T (null enemy_first_seen_tick). Same tick = False.
  saw_first_ticks
                enemy_first_seen_tick - first_seen_tick (positive = T saw first, 0 = same
                tick, negative = E saw first). Null if E never saw T.
  prefire_shots number of T's gun shots in [first_seen - PREFIRE_SECONDS, first_seen) that are
                not attributed to a visible enemy and whose direction (T's view 1 tick before
                the shot, as in shot attribution) is within PREFIRE_MAX_DEG of E's chest
                (feet + CHEST_FRAC * view offset) at that tick.
  prefire       prefire_shots > 0.
  wallbang_before_seen
                T dealt gun damage (no utility) to E in [first_seen - GAP, first_seen): E was
                hit while not ray-cast visible (through a wall or smoke, or with only a limb
                exposed).

SHOT ATTRIBUTION
  Each shot of T's gun goes to the `ray_vis` enemy with the smallest crosshair error, using
  the state 1 tick BEFORE the shot (on a one-tap the enemy is already dead on the shot tick,
  so its row is gone).
"""

from __future__ import annotations

import numpy as np
import polars as pl

from road_to_donk.config import (
    APPEAR_EDGE_DEG,
    CHEST_FRAC,
    GAP_SECONDS,
    HOLD_MAX_SPEED,
    NON_GUN,
    PEEK_WINDOW_SECONDS,
    PREFIRE_MAX_DEG,
    PREFIRE_SECONDS,
    UTILITY_WEAPONS,
    WEAPON_CLASS,
)
from road_to_donk.geometry import angular_error

KEY = ["round_num", "enemy", "seg"]


def gap_ticks(tick_rate: float) -> int:
    return int(round(GAP_SECONDS * tick_rate))


def with_angles(pairs: pl.DataFrame) -> pl.DataFrame:
    """Add xh_err/xh_dyaw/xh_dpitch (crosshair -> enemy head) and T's horizontal speed."""
    if pairs.is_empty():
        return pairs.with_columns(
            *(pl.lit(None, pl.Float64).alias(c) for c in ("xh_err", "xh_dyaw", "xh_dpitch", "speed"))
        )
    eye = pairs.select("tx", "ty", pl.col("tz") + pl.col("t_view")).to_numpy().astype(np.float64)
    head = pairs.select("ex", "ey", pl.col("ez") + pl.col("e_view")).to_numpy().astype(np.float64)
    theta, d_yaw, d_pitch = angular_error(pairs["pitch"].to_numpy(), pairs["yaw"].to_numpy(), eye, head)
    return pairs.with_columns(
        pl.Series("xh_err", theta), pl.Series("xh_dyaw", d_yaw), pl.Series("xh_dpitch", d_pitch),
        (pl.col("t_vx") ** 2 + pl.col("t_vy") ** 2).sqrt().alias("speed"),
    )


def segment_contacts(vis: pl.DataFrame, gap: int) -> pl.DataFrame:
    """Group ray_vis ticks per (round, enemy) into segments; a pause > gap splits them."""
    c = vis.sort("round_num", "enemy", "tick")
    c = c.with_columns(
        (pl.col("tick").diff().over("round_num", "enemy").fill_null(gap + 1) > gap)
        .cum_sum()
        .over("round_num", "enemy")
        .cast(pl.Int32)
        .alias("seg")
    )
    return c.group_by(KEY).agg(
        pl.col("tick").min().alias("start_tick"),
        pl.col("tick").max().alias("end_tick"),
        pl.len().alias("contact_ticks"),
    )


def _bounds(eng: pl.DataFrame, gap: int, lo_pad: int) -> pl.DataFrame:
    """KEY, start_tick, end_tick and _lo = start - lo_pad, but never inside the event window
    [start, end + gap] of the previous engagement with the same enemy."""
    return eng.select(*KEY, "start_tick", "end_tick").sort(KEY).with_columns(
        pl.max_horizontal(
            pl.col("start_tick") - lo_pad,
            pl.col("end_tick").shift(1).over("round_num", "enemy") + gap + 1,
        ).alias("_lo")
    )


def _first_in_window(eng: pl.DataFrame, events: pl.DataFrame, name: str, gap: int, lo_pad: int = 0) -> pl.DataFrame:
    """First event tick per engagement in [start - lo_pad, end + gap]. events: tick, enemy.

    The lower bound never reaches into the window of the previous engagement with the same enemy.
    """
    j = _bounds(eng, gap, lo_pad).join(events, on="enemy")
    j = j.filter((pl.col("tick") >= pl.col("_lo")) & (pl.col("tick") <= pl.col("end_tick") + gap))
    return j.group_by(KEY).agg(pl.col("tick").min().alias(name))


def _peek_speeds(eng: pl.DataFrame, pairs: pl.DataFrame, window: int) -> pl.DataFrame:
    """Mean horizontal speed of T and E over [first_seen - window, first_seen]."""
    tick_type = pairs.schema["tick"]
    win = eng.select(*KEY, "start_tick").with_columns(
        pl.int_ranges(pl.col("start_tick") - window, pl.col("start_tick") + 1).cast(pl.List(tick_type)).alias("tick")
    ).explode("tick")
    speeds = pairs.select(
        "tick", "round_num", "enemy",
        (pl.col("t_vx") ** 2 + pl.col("t_vy") ** 2).sqrt().alias("_ts"),
        (pl.col("e_vx") ** 2 + pl.col("e_vy") ** 2).sqrt().alias("_es"),
    )
    return win.join(speeds, on=["tick", "round_num", "enemy"]).group_by(KEY).agg(
        pl.col("_ts").mean().alias("t_speed_peek"), pl.col("_es").mean().alias("e_speed_peek"),
    )


def _enemy_first_seen(eng: pl.DataFrame, seen_by: pl.DataFrame, gap: int) -> pl.DataFrame:
    """Start of E's own contact with T for each engagement (see enemy_first_seen_tick)."""
    seg = seen_by.sort("round_num", "viewer", "tick").with_columns(
        (pl.col("tick").diff().over("round_num", "viewer").fill_null(gap + 1) > gap)
        .cum_sum().over("round_num", "viewer").alias("_vseg")
    ).group_by("round_num", "viewer", "_vseg").agg(
        pl.col("tick").min().alias("_v_start"), pl.col("tick").max().alias("_v_end")
    ).rename({"viewer": "enemy"})
    j = _bounds(eng, gap, gap).join(seg, on=["round_num", "enemy"])
    j = j.filter((pl.col("_v_start") <= pl.col("end_tick") + gap) & (pl.col("_v_end") >= pl.col("_lo")))
    return j.group_by(KEY).agg(pl.col("_v_start").min().alias("enemy_first_seen_tick"))


def _prefire_shots(eng: pl.DataFrame, pairs: pl.DataFrame, free_shots: pl.DataFrame, gap: int, lo_pad: int,
                   max_deg: float) -> pl.DataFrame:
    """Count of free (unattributed) gun shots in [first_seen - lo_pad, first_seen) aimed at E's chest."""
    j = _bounds(eng, gap, lo_pad).join(free_shots.select("tick"), how="cross")
    j = j.filter((pl.col("tick") >= pl.col("_lo")) & (pl.col("tick") < pl.col("start_tick")))
    # View and positions 1 tick before the shot, as in shot attribution
    geo = pairs.select(
        (pl.col("tick") + 1).alias("tick"), "round_num", "enemy",
        "tx", "ty", "tz", "t_view", "pitch", "yaw", "ex", "ey", "ez", "e_view",
    )
    j = j.join(geo, on=["tick", "round_num", "enemy"])
    if j.is_empty():
        return pl.DataFrame(schema={**eng.select(KEY).schema, "prefire_shots": pl.UInt32})
    eye = j.select("tx", "ty", pl.col("tz") + pl.col("t_view")).to_numpy().astype(np.float64)
    chest = j.select("ex", "ey", pl.col("ez") + pl.col("e_view") * CHEST_FRAC).to_numpy().astype(np.float64)
    err, _, _ = angular_error(j["pitch"].to_numpy(), j["yaw"].to_numpy(), eye, chest)
    return j.filter(pl.Series(err <= max_deg)).group_by(KEY).agg(pl.len().alias("prefire_shots"))


def _peek_type(t_speed: pl.Expr, e_speed: pl.Expr) -> pl.Expr:
    t_moving, e_moving = t_speed > HOLD_MAX_SPEED, e_speed > HOLD_MAX_SPEED
    return (
        pl.when(t_speed.is_null() | e_speed.is_null()).then(pl.lit(None, pl.String))
        .when(t_moving & e_moving).then(pl.lit("both_moving"))
        .when(t_moving).then(pl.lit("peek"))
        .when(e_moving).then(pl.lit("hold"))
        .otherwise(pl.lit("both_still"))
    )


def build_engagements(
    pairs: pl.DataFrame,
    kills: pl.DataFrame,
    damages: pl.DataFrame,
    shots: pl.DataFrame,
    *,
    seen_by: pl.DataFrame,
    target_steamid: int,
    tick_rate: float,
) -> pl.DataFrame:
    """One row per engagement of the target player (see the module docstring).

    pairs: build_pairs output (every tick both T and E are alive); seen_by: build_seen_by output.
    """
    gap = gap_ticks(tick_rate)
    vis = with_angles(pairs.filter("ray_vis"))
    eng = segment_contacts(vis, gap)

    # State at first-seen
    seen = vis.select(
        pl.col("tick").alias("start_tick"), "enemy",
        pl.col("t_team"), "xh_err", "xh_dyaw", "xh_dpitch", "dist",
        pl.col("t_scoped").alias("scoped_at_seen"), pl.col("speed").alias("speed_at_seen"),
        (pl.col("t_flash") > 0).alias("flashed_at_seen"),
    )
    eng = eng.join(seen, on=["start_tick", "enemy"], how="left")

    # Spotted flag for comparison: may light up before the ray-cast (lo_pad = gap)
    spot = pairs.filter("spotted").select("tick", "enemy")
    eng = eng.join(_first_in_window(eng, spot, "first_spot_tick", gap, lo_pad=gap), on=KEY, how="left")

    # Gun damage (no utility)
    dmg = damages.filter(~pl.col("weapon").is_in(UTILITY_WEAPONS))
    given_w = dmg.filter(pl.col("attacker_steamid") == target_steamid).select(
        "tick", pl.col("victim_steamid").alias("enemy"), pl.col("weapon").str.replace("weapon_", "").alias("dmg_weapon")
    )
    given = given_w.select("tick", "enemy")
    taken = dmg.filter(pl.col("victim_steamid") == target_steamid).select("tick", pl.col("attacker_steamid").alias("enemy"))
    eng = eng.join(_first_in_window(eng, given, "first_dmg_given_tick", gap), on=KEY, how="left")
    eng = eng.join(
        given_w.rename({"tick": "first_dmg_given_tick"}).unique(["first_dmg_given_tick", "enemy"], keep="first"),
        on=["first_dmg_given_tick", "enemy"], how="left",
    )
    eng = eng.join(_first_in_window(eng, taken, "first_dmg_taken_tick", gap), on=KEY, how="left")

    # Kills in the window
    kill = kills.filter(pl.col("attacker_steamid") == target_steamid).select("tick", pl.col("victim_steamid").alias("enemy"))
    death = kills.filter(pl.col("victim_steamid") == target_steamid).select("tick", pl.col("attacker_steamid").alias("enemy"))
    eng = eng.join(_first_in_window(eng, kill, "kill_tick", gap), on=KEY, how="left")
    eng = eng.join(_first_in_window(eng, death, "death_tick", gap), on=KEY, how="left")

    # Shot attribution
    gun = shots.filter((pl.col("steamid") == target_steamid) & ~pl.col("weapon").str.contains(NON_GUN)).select(
        "tick", pl.col("weapon").str.replace("weapon_", "").alias("weapon")
    )
    pre = vis.select((pl.col("tick") + 1).alias("tick"), "enemy", "xh_err", "speed")
    assigned = gun.join(pre, on="tick").sort("xh_err").group_by("tick", maintain_order=True).first()
    j = eng.select(*KEY, "start_tick", "end_tick").join(assigned, on="enemy")
    j = j.filter((pl.col("tick") >= pl.col("start_tick")) & (pl.col("tick") <= pl.col("end_tick") + gap))
    first_shot = j.sort("tick").group_by(KEY).agg(
        pl.col("tick").first().alias("first_shot_tick"),
        pl.col("weapon").first().alias("weapon"),
        pl.col("speed").first().alias("speed_first_shot"),
        pl.col("xh_err").first().alias("xh_err_at_shot"),
        pl.len().alias("shots"),
    )
    eng = eng.join(first_shot, on=KEY, how="left").with_columns(
        pl.col("shots").fill_null(0),
        # no attributed shot: the weapon comes from the first damage
        pl.coalesce("weapon", "dmg_weapon").alias("weapon"),
    ).drop("dmg_weapon")

    # Duel facts (Phase 7 G4)
    eng = eng.join(_peek_speeds(eng, pairs, int(round(PEEK_WINDOW_SECONDS * tick_rate))), on=KEY, how="left")
    eng = eng.join(_enemy_first_seen(eng, seen_by, gap), on=KEY, how="left")
    free = gun.filter(~pl.col("tick").is_in(assigned["tick"].implode()))
    eng = eng.join(
        _prefire_shots(eng, pairs, free, gap, int(round(PREFIRE_SECONDS * tick_rate)), PREFIRE_MAX_DEG),
        on=KEY, how="left",
    )
    wb = _bounds(eng, gap, gap).join(given, on="enemy").filter(
        (pl.col("tick") >= pl.col("_lo")) & (pl.col("tick") < pl.col("start_tick"))
    ).select(KEY).unique().with_columns(pl.lit(True).alias("wallbang_before_seen"))
    eng = eng.join(wb, on=KEY, how="left").with_columns(
        _peek_type(pl.col("t_speed_peek"), pl.col("e_speed_peek")).alias("peek_type"),
        (pl.col("enemy_first_seen_tick").is_null() | (pl.col("enemy_first_seen_tick") > pl.col("start_tick")))
        .alias("saw_first"),
        (pl.col("enemy_first_seen_tick") - pl.col("start_tick")).alias("saw_first_ticks"),
        pl.col("prefire_shots").fill_null(0),
        (pl.col("prefire_shots").fill_null(0) > 0).alias("prefire"),
        pl.col("wallbang_before_seen").fill_null(False),
    )

    return eng.with_columns(
        pl.when(pl.col("t_team") == 3).then(pl.lit("CT")).otherwise(pl.lit("T")).alias("side"),
        pl.when(pl.col("xh_dyaw").abs() <= APPEAR_EDGE_DEG)
        .then(pl.lit("crosshair"))
        .otherwise(pl.lit("edge"))
        .alias("appear_type"),
        pl.col("weapon").replace_strict(WEAPON_CLASS, default="other").alias("weapon_class"),
        (pl.col("first_shot_tick").is_not_null() | pl.col("first_dmg_given_tick").is_not_null()).alias("engaged"),
        pl.when(pl.col("kill_tick").is_not_null() & (pl.col("death_tick").is_null() | (pl.col("kill_tick") < pl.col("death_tick"))))
        .then(pl.lit("win"))
        .when(pl.col("death_tick").is_not_null() & (pl.col("kill_tick").is_null() | (pl.col("death_tick") < pl.col("kill_tick"))))
        .then(pl.lit("loss"))
        .when(pl.col("kill_tick").is_not_null())
        .then(pl.lit("trade"))
        .otherwise(pl.lit("none"))
        .alias("outcome"),
        pl.col("start_tick").alias("first_seen_tick"),
    ).drop("t_team").sort("round_num", "first_seen_tick", "enemy")


def label(eng: pl.DataFrame, *, demo_id: str, source: str, map_name: str, player: str,
          player_steamid: int, roster: dict[int, str]) -> pl.DataFrame:
    """Add identity: engagement_id, demo, source, map, player, opponent name."""
    return eng.with_columns(
        pl.format("{}:{}:r{}:{}:{}", pl.lit(demo_id), pl.lit(player), pl.col("round_num"),
                  pl.col("enemy"), pl.col("seg")).alias("engagement_id"),
        pl.lit(demo_id).alias("demo_id"),
        pl.lit(source).alias("source"),
        pl.lit(map_name.removeprefix("de_")).alias("map"),
        pl.lit(player).alias("player"),
        pl.lit(player_steamid, pl.UInt64).alias("player_steamid"),
        pl.col("enemy").alias("opponent_steamid"),
        pl.col("enemy").replace_strict({k: v for k, v in roster.items()}, default=None, return_dtype=pl.String)
        .alias("opponent"),
    ).drop("enemy").select(
        "engagement_id", "demo_id", "source", "map", "player", "player_steamid", "round_num", "side",
        "opponent", "opponent_steamid", "seg", "first_seen_tick", "start_tick", "end_tick",
        pl.exclude(
            "engagement_id", "demo_id", "source", "map", "player", "player_steamid", "round_num", "side",
            "opponent", "opponent_steamid", "seg", "first_seen_tick", "start_tick", "end_tick",
        ),
    )

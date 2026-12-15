"""Moments per round and their labels (Phase 7 G3).

One row per moment of a target player (config.PLAYERS, taken from meta.json `players_done`),
built from the stored tables (rounds, kills, shots, ticks, engagements/metrics/deaths of the
player) and the win probability of the player's team (winprob.py). Cached per demo and player
as moments_<player>.parquet with REVIEW_VERSION.

MOMENT TYPES (`type`; `tick` is the moment's tick)
  kill        the player killed a player (kills table, round assigned as in deaths.assign_round).
              tick = kill tick. Linked to the player's engagement with the victim whose window
              holds the kill (engagements.kill_tick), if any.
              team_kill: the victim was a teammate.
  death       every death of the player (deaths_<player>: enemy, suicide, teamkill, world).
              tick = death tick. Linked to the engagement with the killer (deaths.engagement_id).
  duel        an `engaged` engagement (the player shot at or damaged the enemy) in which nobody
              died (outcome "none"). Engagements that end in a kill or a death are carried by
              that kill/death moment instead, so one fight is one moment.
              tick = first_seen_tick.
  plant       the player planted the bomb (winprob.player_events). tick = plant tick.
  grenade     a grenade throw: the player's carried count of one grenade type (ticks util_*) drops
              between two consecutive ticks while alive (health > 0 on both), and the player's
              weapon_fire event of the same type (shots table) is at most
              GRENADE_THROW_MATCH_SECONDS before the drop. A drop without that event is a grenade
              dropped or given away, not a throw. tick = the drop tick (release); `grenade` =
              he / flash / smoke / fire.
  no_contact  a round in which the player had no engagement at all (no ray-cast contact with an
              enemy), no kill and no death. tick = freeze_end_tick. One per round.

  Trades (`trade`, same windows as deaths.py, TRADE_SECONDS):
    "gave"      on a kill: the victim had killed a teammate of the player within TRADE_SECONDS
                before this kill (the player traded that teammate).
    "received"  on a death: a teammate killed the player's killer within TRADE_SECONDS after the
                death (deaths.traded_tick).

WIN PROBABILITY (player's team, winprob.py; fractions 0..1)
  kill / death / plant  wp_before / wp_after of the event (winprob.player_events).
                        wp_added = wp_after - wp_before on kills and plants; wp_lost =
                        wp_before - wp_after on deaths. A team kill by the player has no wp_added;
                        its wp_lost = wp_before - wp_after (the own team lost a player).
  duel / grenade        the state before the moment (last state point strictly before `tick`),
                        so wp_before = wp_after.
  no_contact            wp_before = state at freeze end; wp_after = round result (1 won, 0 lost).
  Kills and deaths after the round was decided (after end_tick) have no win probability.

EXECUTION FACTS (from engagements + metrics of the linked engagement; see engagement.py, metrics.py)
  weapon, shots, speed_first_shot, accurate_speed (<= ACCURATE_SPEED_FRAC x weapon max speed),
  accurate_speed_limit, xh_err_deg, crosshair_err_deg, xh_dyaw_deg, appear_type, tts_ms,
  peek_type, t_speed_peek, e_speed_peek, saw_first, saw_first_ticks, prefire, prefire_shots,
  wallbang_before_seen, outcome. Deaths add death_tags and the numbers behind them
  (last_shot_speed, last_shot_weapon, crossfire_viewers, killer_first_seen_tick, flashed_by,
  teammates_alive).

EXECUTION ERRORS (reason keys; checked on kills and duels with an engaged engagement, and on
deaths by an enemy)
  moving_shot      kill / duel: the first shot at the enemy was not at an accurate speed
                   (accurate_speed False). Death: death tag moving_shot (last shot within
                   LAST_SHOT_SECONDS before the death at an inaccurate speed).
  seen_from_edge   kill / duel: the enemy appeared at the edge of the screen (appear_type edge,
                   |d_yaw| > APPEAR_EDGE_DEG). Death: death tag seen_from_edge (killer at the edge
                   or never seen).
  slow_first_shot  the enemy appeared near the crosshair (appear_type crosshair) and the first shot
                   came more than MOMENT_SLOW_FIRST_SHOT_MS after first-seen (tts_ms). On a death
                   with no shot at the killer: the player was alive more than that long after
                   first-seen without shooting.
  No prefire is never an error: prefire misses sprays pulled down onto the enemy (eye angles
  exclude recoil), so only a detected prefire is reported (as context).

AVOIDABLE CAUSES (only on "losses": deaths, and team kills by the player)
  Death by an enemy: its execution errors, plus
    lost_first_sight  death tag lost_first_sight with a lead of at least SAW_FIRST_MIN_LEAD_TICKS
                      (killer_first_seen_tick - first_seen_tick); a 1-tick lead is sampling noise.
    crossfire         death tag crossfire.
  Team kill: team_kill. not_traded and flashed are never avoidable causes on their own (context).
  Suicides and world deaths have none. (G5 will add "choice clearly worse than the reference".)

LABELS: checked in this order, the first rule that matches wins (one label per moment)
  1 blunder     loss with >= 1 avoidable cause and wp_lost >= MOMENT_BLUNDER_WP_LOST
  2 mistake     loss with >= 1 avoidable cause and wp_lost >= MOMENT_MISTAKE_WP_LOST
  3 inaccuracy  >= 1 execution error or avoidable cause, but the cost is small (a loss with
                wp_lost below MOMENT_MISTAKE_WP_LOST, or not a loss)
  4 neutral     loss without an avoidable cause, whatever its wp_lost ("no clear error")
  5 great       wp_added >= MOMENT_GREAT_WP_ADDED (execution is clean: rule 3 did not match)
  6 good        everything else
  A missing wp_lost / wp_added (after the round end) counts as 0.
  `evaluated` is False for grenade and no_contact: nothing in them can be judged (no win
  probability change, no execution facts), so they always end at rule 6; counts of labels per
  match should use evaluated moments only.

REASONS, CONTEXT, PARAMS (stable English keys for G7 texts)
  reasons   keys that made the label: avoidable causes (blunder, mistake), errors and causes
            (inaccuracy), ["no_clear_error"] (neutral), ["high_impact"] (great), [] (good).
  context   other notable facts: saw_first / seen_first (lead >= SAW_FIRST_MIN_LEAD_TICKS, or the
            enemy never saw the player), prefire, wallbang, trade_gave, trade_received, flashed,
            not_traded, after_round_end, grenade, no_contact.
  params    JSON object: key -> numbers of that reason or context key (e.g. moving_shot:
            {"speed": 182, "limit": 73, "weapon": "ak47"}).

goto_tick = max(freeze_end_tick, (first_seen_tick or tick) - REWIND_SECONDS), for demo_gototick.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import polars as pl

from road_to_donk import store
from road_to_donk.config import (
    ACCURATE_SPEED_FRAC, GRENADE_THROW_MATCH_SECONDS, MAX_SPEED, MOMENT_BLUNDER_WP_LOST,
    MOMENT_GREAT_WP_ADDED, MOMENT_MISTAKE_WP_LOST, MOMENT_SLOW_FIRST_SHOT_MS, OUTPUT_DIR, PLAYERS,
    REVIEW_VERSION, REWIND_SECONDS, SAW_FIRST_MIN_LEAD_TICKS, TRADE_SECONDS, WINPROB_PATH,
)
from road_to_donk.deaths import assign_round

TYPES = ("duel", "kill", "death", "plant", "grenade", "no_contact")
LABELS = ("blunder", "mistake", "inaccuracy", "neutral", "great", "good")  # rule order
EVALUATED = ("duel", "kill", "death", "plant")
TYPE_ORDER = {t: i for i, t in enumerate(("no_contact", "grenade", "duel", "plant", "kill", "death"))}
UTIL = {"util_he": "he", "util_flash": "flash", "util_smoke": "smoke", "util_fire": "fire"}
GRENADE_WEAPON = {"hegrenade": "he", "flashbang": "flash", "smokegrenade": "smoke",
                  "molotov": "fire", "incgrenade": "fire"}
FACTS = [
    "engagement_id", "first_seen_tick", "outcome", "engaged", "shots", "weapon", "speed_first_shot",
    "accurate_speed", "accurate_speed_limit", "xh_err_deg", "crosshair_err_deg", "xh_dyaw_deg",
    "appear_type", "tts_ms", "peek_type", "t_speed_peek", "e_speed_peek", "saw_first", "saw_first_ticks",
    "prefire", "prefire_shots", "wallbang_before_seen",
]
DEATH_FACTS = ["kill_type", "death_tags", "last_shot_speed", "last_shot_weapon", "crossfire_viewers",
               "killer_first_seen_tick", "flashed_by", "teammates_alive"]
_F, _I, _S, _B = pl.Float64, pl.Int64, pl.String, pl.Boolean
# dtypes of the moment rows before win probability and labels are added
ROW_SCHEMA = {
    "type": _S, "round_num": pl.Int32, "tick": _I, "opponent_steamid": pl.UInt64, "team_kill": _B, "trade": _S,
    "after_round_end": _B, "grenade": _S,
    "engagement_id": _S, "first_seen_tick": _I, "outcome": _S, "engaged": _B, "shots": _I, "weapon": _S,
    "speed_first_shot": _F, "accurate_speed": _B, "accurate_speed_limit": _F, "xh_err_deg": _F,
    "crosshair_err_deg": _F, "xh_dyaw_deg": _F, "appear_type": _S, "tts_ms": _F, "peek_type": _S,
    "t_speed_peek": _F, "e_speed_peek": _F, "saw_first": _B, "saw_first_ticks": _I, "prefire": _B,
    "prefire_shots": _I, "wallbang_before_seen": _B,
    "kill_type": _S, "death_tags": pl.List(_S), "last_shot_speed": _F, "last_shot_weapon": _S,
    "crossfire_viewers": _I, "killer_first_seen_tick": _I, "flashed_by": _S, "teammates_alive": _I,
}
COLUMNS = [
    "demo_id", "source", "map", "player", "round_num", "side", "moment_idx", "tick", "clock_s", "type",
    "label", "reasons", "context", "params", "evaluated",
    "wp_before", "wp_after", "wp_delta", "wp_added", "wp_lost", "wp_n", "wp_level",
    "opponent_steamid", "team_kill", "trade", "after_round_end", "grenade",
    *FACTS, *DEATH_FACTS, "goto_tick", "review_version",
]


# --- Moment rows ---------------------------------------------------------------------------------

def engagement_facts(eng: pl.DataFrame) -> pl.DataFrame:
    """Execution facts per engagement (engagements joined with metrics on engagement_id)."""
    limit = pl.col("weapon").replace_strict(MAX_SPEED, default=None, return_dtype=pl.Float64) * ACCURATE_SPEED_FRAC
    return eng.select(
        "round_num", pl.col("opponent_steamid").cast(pl.UInt64), pl.col("kill_tick").cast(pl.Int64),
        *[c for c in FACTS if c not in ("accurate_speed_limit", "first_seen_tick")],
        pl.col("first_seen_tick").cast(pl.Int64), limit.alias("accurate_speed_limit"),
    )


def kill_moments(kills: pl.DataFrame, rounds: pl.DataFrame, facts: pl.DataFrame, steamid: int,
                 tick_rate: float) -> pl.DataFrame:
    """Kills by the player (no suicides), with trade "gave" and the linked engagement's facts."""
    k = kills.filter((pl.col("attacker_steamid") == steamid) & pl.col("victim_steamid").is_not_null()
                     & (pl.col("victim_steamid") != steamid) & pl.col("victim_side").is_not_null())
    k = assign_round(k.with_columns(pl.col("tick").cast(rounds.schema["start_tick"])), rounds)
    if k.is_empty():
        return pl.DataFrame()
    k = k.with_columns(pl.col("tick").cast(pl.Int64))
    window = int(round(TRADE_SECONDS * tick_rate))
    # Teammates of the player killed by this kill's victim shortly before it (the player traded them)
    mates_lost = kills.filter(pl.col("victim_steamid") != steamid).select(
        pl.col("tick").cast(pl.Int64).alias("_mt"), pl.col("attacker_steamid").alias("victim_steamid"),
        pl.col("victim_side").alias("_mate_side"))
    gave = (k.select("tick", "victim_steamid", "attacker_side").join(mates_lost, on="victim_steamid")
            .filter((pl.col("_mt") < pl.col("tick")) & (pl.col("_mt") >= pl.col("tick") - window)
                    & (pl.col("_mate_side") == pl.col("attacker_side")))
            .select("tick", "victim_steamid").unique().with_columns(pl.lit("gave").alias("trade")))
    k = k.join(gave, on=["tick", "victim_steamid"], how="left").select(
        pl.lit("kill").alias("type"), "round_num", "tick", pl.col("victim_steamid").cast(pl.UInt64).alias("opponent_steamid"),
        (pl.col("attacker_side") == pl.col("victim_side")).alias("team_kill"), "trade",
        (pl.col("tick") > pl.col("end_tick")).alias("after_round_end"),
    )
    f = facts.drop("round_num").rename({"kill_tick": "tick"}).filter(pl.col("tick").is_not_null()).unique(
        ["opponent_steamid", "tick"], keep="first")
    return k.join(f, on=["opponent_steamid", "tick"], how="left")


def death_moments(deaths: pl.DataFrame, facts: pl.DataFrame) -> pl.DataFrame:
    """Every death of the player with its tags, trade "received", and the killer engagement's facts."""
    if deaths.is_empty():
        return pl.DataFrame()
    d = deaths.select(
        pl.lit("death").alias("type"), "round_num", pl.col("death_tick").cast(pl.Int64).alias("tick"),
        pl.col("killer_steamid").cast(pl.UInt64).alias("opponent_steamid"),
        pl.lit(False).alias("team_kill"),
        pl.when(pl.col("traded_tick").is_not_null()).then(pl.lit("received")).alias("trade"),
        pl.col("after_round_end").fill_null(False), "engagement_id",
        "kill_type", pl.col("tags").alias("death_tags"), "last_shot_speed", "last_shot_weapon",
        "crossfire_viewers", pl.col("killer_first_seen_tick").cast(pl.Int64), "flashed_by", "teammates_alive",
    )
    return d.join(facts.drop("round_num", "opponent_steamid", "kill_tick"), on="engagement_id", how="left")


def duel_moments(facts: pl.DataFrame) -> pl.DataFrame:
    """Engaged engagements in which nobody died."""
    e = facts.filter(pl.col("engaged") & (pl.col("outcome") == "none"))
    return e.drop("kill_tick").with_columns(pl.lit("duel").alias("type"), pl.col("first_seen_tick").alias("tick"))


def grenade_moments(player_ticks: pl.DataFrame, grenade_shots: pl.DataFrame, tick_rate: float) -> pl.DataFrame:
    """Grenade throws: alive count drops matched with a weapon_fire event of the same type.

    player_ticks: tick, round_num, health, util_* of the player. grenade_shots: tick, weapon of the
    player's shots (any weapon; non-grenades are ignored).
    """
    t = player_ticks.sort("tick").with_columns(pl.col("tick").cast(pl.Int64))
    drops = t.with_columns(
        *[(pl.col(u).shift(1).over("round_num") - pl.col(u)).alias(u) for u in UTIL],
        pl.col("health").shift(1).over("round_num").alias("_hp_prev"),
    ).filter((pl.col("health") > 0) & (pl.col("_hp_prev") > 0))
    drops = (drops.unpivot(index=["tick", "round_num"], on=list(UTIL), variable_name="_u", value_name="_n")
             .filter(pl.col("_n") > 0)
             .with_columns(pl.col("_u").replace_strict(UTIL).alias("grenade")))
    fires = grenade_shots.select(
        pl.col("tick").cast(pl.Int64).alias("_ft"),
        pl.col("weapon").str.replace("weapon_", "").replace_strict(GRENADE_WEAPON, default=None).alias("grenade"),
    ).filter(pl.col("grenade").is_not_null())
    window = int(round(GRENADE_THROW_MATCH_SECONDS * tick_rate))
    thrown = (drops.join(fires, on="grenade")
              .filter((pl.col("_ft") <= pl.col("tick")) & (pl.col("_ft") >= pl.col("tick") - window))
              .select("tick", "round_num", "grenade", "_n").unique(["tick", "grenade"]))
    # n > 1 (two of one type released on the same tick) gives n moments
    return (thrown.with_columns(pl.int_ranges(0, pl.col("_n")).alias("_k")).explode("_k")
            .select(pl.lit("grenade").alias("type"), "round_num", "tick", "grenade").sort("tick"))


def plant_moments(wp_events: pl.DataFrame) -> pl.DataFrame:
    return wp_events.filter(pl.col("event") == "plant").select(
        pl.lit("plant").alias("type"), "round_num", pl.col("tick").cast(pl.Int64))


def no_contact_moments(rounds: pl.DataFrame, present: pl.DataFrame, eng: pl.DataFrame,
                       events: pl.DataFrame) -> pl.DataFrame:
    """Rounds the player was in with no engagement, no kill and no death.

    rounds: round_num, freeze_end_tick; present: round_num of rounds the player was in;
    events: round_num, type of the kill/death moments.
    """
    busy = pl.concat([eng.select("round_num"), events.filter(pl.col("type").is_in(["kill", "death"])).select("round_num")])
    return (rounds.join(present.select("round_num").unique(), on="round_num")
            .join(busy.unique(), on="round_num", how="anti")
            .select(pl.lit("no_contact").alias("type"), "round_num", pl.col("freeze_end_tick").cast(pl.Int64).alias("tick")))


# --- Win probability -----------------------------------------------------------------------------

def _side_wp(wp_ct: pl.Expr) -> pl.Expr:
    return pl.when(pl.col("side") == "CT").then(wp_ct).otherwise(1.0 - wp_ct)


def attach_wp(m: pl.DataFrame, wp_events: pl.DataFrame, points: pl.DataFrame, rounds: pl.DataFrame) -> pl.DataFrame:
    """Add wp_before/after/delta/added/lost, wp_n, wp_level (see the module docstring).

    m needs side ("CT"/"T"). wp_events: winprob.player_events; points: winprob.demo_winprob
    (round_num, seq, tick, wp_ct_after, wp_n_after, wp_level_after); rounds: round_num, ct_win.
    """
    ev = wp_events.select("round_num", pl.col("tick").cast(pl.Int64), "event",
                          pl.col("victim_steamid").cast(pl.UInt64), "wp_before", "wp_after",
                          pl.col("wp_n_after").alias("wp_n"), pl.col("wp_level_after").alias("wp_level"))
    kill_wp = ev.filter(pl.col("event") == "kill").drop("event").rename({"victim_steamid": "opponent_steamid"}).unique(
        ["round_num", "tick", "opponent_steamid"])
    death_wp = ev.filter(pl.col("event") == "death").drop("event", "victim_steamid").unique(["round_num", "tick"])
    plant_wp = ev.filter(pl.col("event") == "plant").drop("event", "victim_steamid").unique(["round_num", "tick"])
    m = m.with_row_index("_row")
    parts = [
        m.filter(pl.col("type") == "kill").join(kill_wp, on=["round_num", "tick", "opponent_steamid"], how="left"),
        m.filter(pl.col("type") == "death").join(death_wp, on=["round_num", "tick"], how="left"),
        m.filter(pl.col("type") == "plant").join(plant_wp, on=["round_num", "tick"], how="left"),
    ]
    # State before the moment: last state point strictly before its tick (freeze end point if none)
    pts = points.select("round_num", pl.col("tick").cast(pl.Int64).alias("_pt"), "seq",
                        pl.col("wp_ct_after").alias("_wp_ct"), pl.col("wp_n_after").alias("wp_n"),
                        pl.col("wp_level_after").alias("wp_level")).sort("_pt")
    first = pts.sort("seq").group_by("round_num").first().drop("_pt", "seq")
    asof = m.filter(pl.col("type").is_in(["duel", "grenade", "no_contact"])).sort("tick")
    if asof.height:
        a = asof.join_asof(pts.drop("seq"), left_on="tick", right_on="_pt", by="round_num", check_sortedness=False,
                           strategy="backward", allow_exact_matches=False)
        a = a.join(first.rename({"_wp_ct": "_wp0", "wp_n": "_n0", "wp_level": "_l0"}), on="round_num", how="left")
        a = a.with_columns(pl.coalesce("_wp_ct", "_wp0").alias("_wp_ct"), pl.coalesce("wp_n", "_n0").alias("wp_n"),
                           pl.coalesce("wp_level", "_l0").alias("wp_level"))
        result = rounds.select("round_num", pl.col("ct_win").cast(pl.Float64).alias("_ct_win"))
        a = a.join(result, on="round_num", how="left").with_columns(
            _side_wp(pl.col("_wp_ct")).alias("wp_before"),
            pl.when((pl.col("type") == "no_contact") & pl.col("_ct_win").is_not_null())
            .then(_side_wp(pl.col("_ct_win"))).otherwise(_side_wp(pl.col("_wp_ct"))).alias("wp_after"),
        ).drop("_pt", "_wp_ct", "_wp0", "_n0", "_l0", "_ct_win")
        parts.append(a)
    out = pl.concat([p for p in parts if p.height], how="diagonal_relaxed") if any(p.height for p in parts) else m
    if "wp_before" not in out.columns:
        out = out.with_columns(*(pl.lit(None, pl.Float64).alias(c) for c in ("wp_before", "wp_after")),
                               pl.lit(None, pl.Int64).alias("wp_n"), pl.lit(None, pl.Int8).alias("wp_level"))
    loss = (pl.col("type") == "death") | pl.col("team_kill").fill_null(False)
    delta = pl.col("wp_after") - pl.col("wp_before")
    return out.sort("_row").drop("_row").with_columns(
        delta.alias("wp_delta"),
        pl.when(pl.col("type").is_in(["kill", "plant"]) & ~loss).then(delta).alias("wp_added"),
        pl.when(loss).then(-delta).alias("wp_lost"),
    )


# --- Labels --------------------------------------------------------------------------------------

def _num(v, nd: int = 0):
    return None if v is None else (round(float(v)) if nd == 0 else round(float(v), nd))


def execution_errors(m: dict, tick_rate: float) -> dict[str, dict]:
    """Execution errors of one moment as {reason key: params} (see the module docstring)."""
    ms = 1000.0 / tick_rate
    err: dict[str, dict] = {}
    if m["type"] in ("kill", "duel") and m.get("engaged"):
        if m.get("accurate_speed") is False:
            err["moving_shot"] = {"speed": _num(m.get("speed_first_shot")), "limit": _num(m.get("accurate_speed_limit")),
                                  "weapon": m.get("weapon"), "shot": "first"}
        if m.get("appear_type") == "edge":
            err["seen_from_edge"] = {"dyaw": _num(abs(m["xh_dyaw_deg"])) if m.get("xh_dyaw_deg") is not None else None}
        tts = m.get("tts_ms")
        if m.get("appear_type") == "crosshair" and tts is not None and tts > MOMENT_SLOW_FIRST_SHOT_MS:
            err["slow_first_shot"] = {"tts_ms": _num(tts), "limit": _num(MOMENT_SLOW_FIRST_SHOT_MS)}
    elif m["type"] == "death" and m.get("kill_type") == "enemy":
        tags = m.get("death_tags") or []
        if "moving_shot" in tags:
            speed, weapon = m.get("last_shot_speed"), m.get("last_shot_weapon")
            lim = MAX_SPEED.get(weapon) if weapon else None
            err["moving_shot"] = {"speed": _num(speed), "limit": _num(lim * ACCURATE_SPEED_FRAC) if lim else None,
                                  "weapon": weapon, "shot": "last"}
        if "seen_from_edge" in tags:
            err["seen_from_edge"] = {"never_seen": m.get("engagement_id") is None}
        if m.get("appear_type") == "crosshair" and m.get("first_seen_tick") is not None:
            tts = m.get("tts_ms")
            if tts is not None and tts > MOMENT_SLOW_FIRST_SHOT_MS:
                err["slow_first_shot"] = {"tts_ms": _num(tts), "limit": _num(MOMENT_SLOW_FIRST_SHOT_MS)}
            elif tts is None:
                alive = (m["tick"] - m["first_seen_tick"]) * ms
                if alive > MOMENT_SLOW_FIRST_SHOT_MS:
                    err["slow_first_shot"] = {"no_shot": True, "alive_ms": _num(alive),
                                              "limit": _num(MOMENT_SLOW_FIRST_SHOT_MS)}
    return err


def avoidable_causes(m: dict, tick_rate: float) -> dict[str, dict]:
    """Avoidable causes of a loss (death by an enemy, team kill) as {reason key: params}; {} otherwise."""
    if m.get("team_kill"):
        return {"team_kill": {}}
    if m["type"] != "death" or m.get("kill_type") != "enemy":
        return {}
    causes = execution_errors(m, tick_rate)
    tags = m.get("death_tags") or []
    seen, killer_seen = m.get("first_seen_tick"), m.get("killer_first_seen_tick")
    if "lost_first_sight" in tags and seen is not None and killer_seen is not None \
            and killer_seen - seen >= SAW_FIRST_MIN_LEAD_TICKS:
        causes["lost_first_sight"] = {"lead_ms": _num((killer_seen - seen) * 1000.0 / tick_rate)}
    if "crossfire" in tags:
        causes["crossfire"] = {"viewers": m.get("crossfire_viewers")}
    return causes


def moment_context(m: dict, tick_rate: float) -> dict[str, dict]:
    """Notable facts that do not decide the label, as {context key: params}."""
    ctx: dict[str, dict] = {}
    ms = 1000.0 / tick_rate
    lead = m.get("saw_first_ticks")
    if m.get("engagement_id") is not None and m["type"] in ("kill", "duel", "death"):
        if lead is None and m.get("saw_first"):
            ctx["saw_first"] = {"enemy_never_saw": True}
        elif lead is not None and lead >= SAW_FIRST_MIN_LEAD_TICKS:
            ctx["saw_first"] = {"lead_ms": _num(lead * ms)}
        elif lead is not None and lead <= -SAW_FIRST_MIN_LEAD_TICKS:
            ctx["seen_first"] = {"lead_ms": _num(-lead * ms)}
        if m.get("prefire"):
            ctx["prefire"] = {"shots": m.get("prefire_shots")}
        if m.get("wallbang_before_seen"):
            ctx["wallbang"] = {}
    if m.get("trade") == "gave":
        ctx["trade_gave"] = {}
    elif m.get("trade") == "received":
        ctx["trade_received"] = {}
    tags = m.get("death_tags") or []
    if "flashed" in tags:
        ctx["flashed"] = {"by": m.get("flashed_by")}
    if "not_traded" in tags:
        ctx["not_traded"] = {"teammates_alive": m.get("teammates_alive")}
    if m.get("after_round_end"):
        ctx["after_round_end"] = {}
    if m["type"] == "grenade":
        ctx["grenade"] = {"grenade": m.get("grenade")}
    if m["type"] == "no_contact":
        won = m.get("wp_after")
        ctx["no_contact"] = {"round_won": None if won is None else bool(won >= 0.5)}
    return ctx


def classify(m: dict, tick_rate: float) -> dict:
    """Label of one moment by the ordered rules (module docstring): label, reasons, context, params."""
    loss = m["type"] == "death" or bool(m.get("team_kill"))
    cost = m.get("wp_lost") or 0.0
    added = m.get("wp_added") or 0.0
    avoid = avoidable_causes(m, tick_rate) if loss else {}
    errors = execution_errors(m, tick_rate)
    if loss and avoid and cost >= MOMENT_BLUNDER_WP_LOST:
        label, why = "blunder", avoid
    elif loss and avoid and cost >= MOMENT_MISTAKE_WP_LOST:
        label, why = "mistake", avoid
    elif errors or avoid:
        label, why = "inaccuracy", {**errors, **avoid}
    elif loss:
        label, why = "neutral", {"no_clear_error": {}}
    elif added >= MOMENT_GREAT_WP_ADDED:
        label, why = "great", {"high_impact": {"wp_added": round(added, 3)}}
    else:
        label, why = "good", {}
    ctx = moment_context(m, tick_rate)
    if "lost_first_sight" in why:  # same lead, already the reason
        ctx.pop("saw_first", None)
    return {"label": label, "reasons": list(why), "context": list(ctx),
            "params": json.dumps({**why, **ctx}, sort_keys=True)}


# --- Build ---------------------------------------------------------------------------------------

def build_moments(*, demo_id: str, source: str, map_name: str, player: str, steamid: int, tick_rate: float,
                  rounds: pl.DataFrame, kills: pl.DataFrame, eng: pl.DataFrame, deaths: pl.DataFrame,
                  player_ticks: pl.DataFrame, shots: pl.DataFrame, wp_events: pl.DataFrame,
                  points: pl.DataFrame) -> pl.DataFrame:
    """Moments of one player in one demo (pure function of the tables; see the module docstring).

    eng: engagements_<player> joined with metrics_<player>; deaths: deaths_<player>;
    player_ticks: tick, round_num, health, team_num, util_* of the player; shots: the player's shots;
    wp_events: winprob.player_events; points: winprob.demo_winprob.
    """
    live = rounds.filter(~pl.col("is_knife_round").fill_null(False))
    facts = engagement_facts(eng) if eng.height else pl.DataFrame()
    parts = [
        kill_moments(kills, rounds, facts, steamid, tick_rate) if facts.height else
        kill_moments(kills, rounds, _empty_facts(), steamid, tick_rate),
        death_moments(deaths, facts if facts.height else _empty_facts()),
        duel_moments(facts) if facts.height else pl.DataFrame(),
        plant_moments(wp_events),
        grenade_moments(player_ticks, shots, tick_rate),
    ]
    m = pl.concat([p for p in parts if p.height], how="diagonal_relaxed") if any(p.height for p in parts) \
        else pl.DataFrame(schema={"type": pl.String, "round_num": pl.Int32, "tick": pl.Int64})
    nc = no_contact_moments(live.select("round_num", "freeze_end_tick"), player_ticks.select("round_num"),
                            eng.select("round_num") if eng.height else pl.DataFrame(schema={"round_num": pl.Int32}),
                            m.select("round_num", "type"))
    m = pl.concat([m, nc], how="diagonal_relaxed")
    m = m.with_columns(*(pl.col(c).cast(dt) if c in m.columns else pl.lit(None, dt).alias(c)
                         for c, dt in ROW_SCHEMA.items()))
    m = m.with_columns(pl.col("team_kill").fill_null(False), pl.col("after_round_end").fill_null(False))

    side = (player_ticks.filter(pl.col("team_num").is_in([2, 3])).group_by("round_num")
            .agg(pl.col("team_num").mode().first())
            .select(pl.col("round_num").cast(pl.Int32),
                    pl.when(pl.col("team_num") == 3).then(pl.lit("CT")).otherwise(pl.lit("T")).alias("side")))
    m = m.join(side, on="round_num", how="left")
    result = live.select(pl.col("round_num").cast(pl.Int32),
                         pl.when(pl.col("winner").is_in([2, 3])).then(pl.col("winner") == 3).alias("ct_win"))
    m = attach_wp(m, wp_events, points, result)

    rows = m.to_dicts()
    lab = [classify(r, tick_rate) for r in rows]
    m = m.with_columns(
        pl.Series("label", [x["label"] for x in lab], pl.String),
        pl.Series("reasons", [x["reasons"] for x in lab], pl.List(pl.String)),
        pl.Series("context", [x["context"] for x in lab], pl.List(pl.String)),
        pl.Series("params", [x["params"] for x in lab], pl.String),
    )
    freeze = live.select(pl.col("round_num").cast(pl.Int32), pl.col("freeze_end_tick").cast(pl.Int64).alias("_fe"))
    rewind = int(REWIND_SECONDS * tick_rate)
    m = (m.join(freeze, on="round_num", how="left")
         .with_columns(pl.col("type").replace_strict(TYPE_ORDER, return_dtype=pl.Int8).alias("_ord"))
         .sort("round_num", "tick", "_ord")
         .with_columns(
             pl.int_range(pl.len()).over("round_num").cast(pl.Int32).alias("moment_idx"),
             ((pl.col("tick") - pl.col("_fe")) / tick_rate).alias("clock_s"),
             pl.max_horizontal(pl.col("_fe"), pl.coalesce("first_seen_tick", "tick") - rewind).alias("goto_tick"),
             pl.col("type").is_in(EVALUATED).alias("evaluated"),
             pl.lit(demo_id).alias("demo_id"), pl.lit(source).alias("source"),
             pl.lit(map_name.removeprefix("de_")).alias("map"), pl.lit(player).alias("player"),
             pl.lit(REVIEW_VERSION, pl.Int16).alias("review_version"),
         ))
    return m.select(COLUMNS)


def _empty_facts() -> pl.DataFrame:
    schema = {"round_num": pl.Int32, "opponent_steamid": pl.UInt64, "kill_tick": pl.Int64,
              "engagement_id": pl.String, "first_seen_tick": pl.Int64, "outcome": pl.String, "engaged": pl.Boolean}
    return pl.DataFrame(schema=schema)


# --- Cache ---------------------------------------------------------------------------------------

def _path(demo_id: str, player: str) -> Path:
    return store.demo_dir(demo_id) / f"moments_{player}.parquet"


def _inputs(demo_id: str, player: str) -> list[Path]:
    d = store.demo_dir(demo_id)
    return [d / f"engagements_{player}.parquet", d / f"metrics_{player}.parquet", d / f"deaths_{player}.parquet",
            d / "kills.parquet", d / "ticks.parquet", WINPROB_PATH]


def is_fresh(demo_id: str, player: str) -> bool:
    """Cache is valid: file exists, built with REVIEW_VERSION, and newer than its inputs
    (re-ingest, or a rebuilt win probability table)."""
    f = _path(demo_id, player)
    if not f.exists():
        return False
    mt = f.stat().st_mtime
    if any(p.exists() and p.stat().st_mtime > mt for p in _inputs(demo_id, player)):
        return False
    v = pl.read_parquet(f, columns=["review_version"], n_rows=1)
    return v.is_empty() or int(v["review_version"][0]) == REVIEW_VERSION


def compute(demo_id: str, player: str, table: pl.DataFrame | None = None, meta: dict | None = None) -> pl.DataFrame:
    """Moments of one stored demo and player (no cache)."""
    from road_to_donk import winprob

    meta = meta or store.read_meta(demo_id)
    d = store.demo_dir(demo_id)
    sid = PLAYERS[player].steamid
    table = winprob.load_table() if table is None else table
    eng = pl.read_parquet(d / f"engagements_{player}.parquet").join(
        pl.read_parquet(d / f"metrics_{player}.parquet"), on="engagement_id", how="left")
    ticks = (pl.scan_parquet(d / "ticks.parquet").filter(pl.col("steamid") == sid)
             .select("tick", "round_num", "health", "team_num", *UTIL).collect())
    shots = pl.scan_parquet(d / "shots.parquet").filter(pl.col("steamid") == sid).select("tick", "weapon").collect()
    return build_moments(
        demo_id=demo_id, source=meta["source"], map_name=meta["map_name"], player=player, steamid=sid,
        tick_rate=float(meta["tick_rate"]), rounds=pl.read_parquet(d / "rounds.parquet"),
        kills=pl.read_parquet(d / "kills.parquet"), eng=eng, deaths=pl.read_parquet(d / f"deaths_{player}.parquet"),
        player_ticks=ticks, shots=shots, wp_events=winprob.player_events(demo_id, sid, table),
        points=winprob.demo_winprob(demo_id, table),
    )


def build_for_demo(demo_id: str, player: str, table: pl.DataFrame | None = None) -> pl.DataFrame:
    """Build and write data/parsed/<demo_id>/moments_<player>.parquet."""
    df = compute(demo_id, player, table)
    df.write_parquet(_path(demo_id, player))
    return df


def load_moments(demo_id: str, player: str) -> pl.DataFrame:
    """Moments of one demo and player, from cache; built on first read or when stale."""
    return pl.read_parquet(_path(demo_id, player)) if is_fresh(demo_id, player) else build_for_demo(demo_id, player)


def demo_players(meta: dict) -> list[str]:
    """Target players of a demo whose ingest finished at the current pipeline version."""
    if not store.is_current(meta):
        return []
    return [p for p in meta.get("players_done", []) if p in PLAYERS]


def build_all(force: bool = False, demo_ids: list[str] | None = None, log=print) -> list[dict]:
    """Build the cache for every current demo and target player. Returns per-build timing."""
    from road_to_donk import winprob

    table = winprob.load_table()
    stats = []
    for m in store.all_metas():
        if demo_ids is not None and m["demo_id"] not in demo_ids:
            continue
        for player in demo_players(m):
            if not force and is_fresh(m["demo_id"], player):
                continue
            t0 = time.perf_counter()
            df = build_for_demo(m["demo_id"], player, table)
            s = {"demo_id": m["demo_id"], "player": player, "source": m["source"], "moments": df.height,
                 "seconds": round(time.perf_counter() - t0, 2)}
            stats.append(s)
            log(f"{m['demo_id']} {player}: {s['moments']} moments, {s['seconds']}s")
    return stats


def load_all(players: list[str] | None = None) -> pl.DataFrame:
    """Moments of every current demo (from cache; stale ones are rebuilt)."""
    out = [load_moments(m["demo_id"], p) for m in store.all_metas() for p in demo_players(m)
           if players is None or p in players]
    return pl.concat(out, how="diagonal_relaxed") if out else pl.DataFrame(schema={c: pl.String for c in COLUMNS})


# --- Markdown (match report) ---------------------------------------------------------------------

TYPE_TEXT = {"duel": "duel", "kill": "kill", "death": "mati", "plant": "tanam bom", "grenade": "granat",
             "no_contact": "tanpa kontak"}
GRENADE_TEXT = {"he": "HE", "flash": "flash", "smoke": "smoke", "fire": "molotov"}


def reason_text(key: str, p: dict) -> str:
    """Indonesian text of one reason or context key with its params (Markdown report only;
    the app renders the keys through its locales)."""
    if key == "moving_shot":
        shot = "tembakan pertama" if p.get("shot") == "first" else "tembakan terakhir"
        lim = f" > {p['limit']}" if p.get("limit") is not None else ""
        return f"{shot} sambil bergerak ({p.get('speed')} u/s{lim}, {p.get('weapon')})"
    if key == "seen_from_edge":
        return "pembunuh tidak pernah terlihat" if p.get("never_seen") else "musuh muncul di tepi layar"
    if key == "slow_first_shot":
        if p.get("no_shot"):
            return f"tidak menembak pembunuh selama {p.get('alive_ms')} ms setelah melihatnya"
        return f"tembakan pertama lambat ({p.get('tts_ms')} ms > {p.get('limit')})"
    if key == "lost_first_sight":
        return f"lihat duluan {p.get('lead_ms')} ms tapi kalah"
    if key == "crossfire":
        return f"crossfire ({p.get('viewers')} musuh melihatmu)"
    if key == "team_kill":
        return "membunuh rekan setim"
    if key == "no_clear_error":
        return "tidak terlihat kesalahan jelas"
    if key == "high_impact":
        return f"dampak besar (+{p.get('wp_added', 0) * 100:.0f} poin)"
    if key == "saw_first":
        return "musuh tidak pernah melihatmu" if p.get("enemy_never_saw") else f"lihat duluan {p.get('lead_ms')} ms"
    if key == "seen_first":
        return f"musuh lihat duluan {p.get('lead_ms')} ms"
    if key == "prefire":
        return "prefire"
    if key == "wallbang":
        return "wallbang sebelum terlihat"
    if key == "trade_gave":
        return "trade untuk rekan"
    if key == "trade_received":
        return "di-trade rekan"
    if key == "flashed":
        return "kena flash"
    if key == "not_traded":
        return f"tidak di-trade ({p.get('teammates_alive')} rekan hidup)"
    if key == "after_round_end":
        return "setelah ronde selesai"
    if key == "no_contact":
        return "ronde menang tanpa kontak" if p.get("round_won") else "ronde kalah tanpa kontak"
    if key == "grenade":
        return GRENADE_TEXT.get(p.get("grenade"), str(p.get("grenade")))
    return key


def _pct(v) -> str:
    return "" if v is None else f"{v * 100:.0f}%"


def _clock(s) -> str:
    if s is None:
        return ""
    mm, ss = divmod(int(max(s, 0)), 60)
    return f"{mm}:{ss:02d}"


def _keys_text(keys: list[str], params: dict) -> str:
    return "; ".join(reason_text(k, params.get(k, {})) for k in keys)


def _review_lines(items: list[dict], prefixes: tuple[str, ...]) -> str:
    """G7 sentences (Indonesian) of the items whose key starts with one of `prefixes`; hindsight marked."""
    from road_to_donk import review_text

    picked = [i for i in items if i["key"].startswith(prefixes)]
    return " ".join(review_text.render_lines(picked, "id"))


def report_section(demo_id: str, player: str) -> str:
    """The "Momen per ronde" section of the match report (Markdown, Indonesian).

    `alasan` and `konteks` are the G7 review sentences of the moment (review_text.moment_items rendered
    in Indonesian, the same words as the app): alasan = verdict and reasons, konteks = context, pre-aim
    and hindsight lines. The headline sentence is left out: the moment and win probability columns say it.
    """
    from road_to_donk import benchmark as bm
    from road_to_donk import preaim, review_text

    m = load_moments(demo_id, player)
    pa = preaim.by_engagement(demo_id, player)
    ev = m.filter("evaluated")
    counts = ", ".join(f"{lab} {n}" for lab in LABELS if (n := ev.filter(pl.col("label") == lab).height))
    rows = []
    for r in m.sort("round_num", "moment_idx").iter_rows(named=True):
        p = json.loads(r["params"])
        items = review_text.moment_items(r, pa)
        if r["type"] == "grenade":
            typ = f"granat ({reason_text('grenade', p.get('grenade', {}))})"
        else:
            typ = TYPE_TEXT[r["type"]] + (" (trade)" if r["trade"] == "gave" else "")
        wp = "" if r["wp_before"] is None or r["type"] == "grenade" else \
            f"{_pct(r['wp_before'])} → {_pct(r['wp_after'])}"
        rows.append({"ronde": r["round_num"], "waktu": _clock(r["clock_s"]), "momen": typ,
                     "label": r["label"] if r["evaluated"] else "–", "peluang menang": wp,
                     "alasan": _review_lines(items, ("verdict.", "reason.")) or "-",
                     "konteks": _review_lines(items, ("context.", "preaim.", "hindsight.")),
                     "tonton": f"`demo_gototick {r['goto_tick']}`"})
    tbl = bm.md(pl.DataFrame(rows)) if rows else "tidak ada momen"
    return (
        "## Momen per ronde\n\n"
        f"Label (aturan dicek berurutan, aturan pertama yang cocok menang): blunder/mistake = mati dengan penyebab "
        f"yang bisa dihindari dan peluang menang tim turun ≥ {MOMENT_BLUNDER_WP_LOST * 100:.0f} / "
        f"{MOMENT_MISTAKE_WP_LOST * 100:.0f} poin; inaccuracy = ada kesalahan eksekusi tapi biayanya kecil; "
        "neutral = mati tanpa kesalahan jelas; great = kill/tanam bom yang menambah peluang menang ≥ "
        f"{MOMENT_GREAT_WP_ADDED * 100:.0f} poin dengan eksekusi bersih; good = sisanya. Granat dan ronde tanpa "
        "kontak tidak dinilai (–). *Peluang menang* = peluang tim menang ronde sebelum → sesudah momen.\n\n"
        f"Jumlah label (momen yang dinilai): {counts or '-'}\n\n" + tbl + "\n"
    )


# --- Calibration report (output/moments_check.md) ------------------------------------------------

GROUPS = {("jkowi", "faceit"): "jkowi FACEIT", ("donk", "faceit"): "donk FACEIT", ("donk", "pro"): "donk pro"}
# Examples to check by hand: (player, label, count), mostly jkowi
EXAMPLE_PLAN = [("jkowi", "blunder", 3), ("jkowi", "mistake", 3), ("jkowi", "inaccuracy", 3), ("jkowi", "neutral", 2),
                ("jkowi", "great", 2), ("jkowi", "good", 1), ("donk", "blunder", 1), ("donk", "mistake", 1),
                ("donk", "inaccuracy", 1), ("donk", "great", 1)]


def _group(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(pl.struct("player", "source").map_elements(
        lambda s: GROUPS.get((s["player"], s["source"]), f"{s['player']} {s['source']}"), return_dtype=pl.String
    ).alias("group"))


def _share_table(df: pl.DataFrame, col: str, values: list, title: str) -> str:
    """Rows = groups; per value: count and % of the group's rows."""
    from road_to_donk import benchmark as bm

    rows = []
    for g in GROUPS.values():
        s = df.filter(pl.col("group") == g)
        n = s.height
        row = {title: g, "n": n}
        for v in values:
            k = s.filter(pl.col(col) == v).height if v is not None else s.filter(pl.col(col).is_null()).height
            row[str(v)] = f"{k} ({k / n:.0%})" if n else "-"
        rows.append(row)
    return bm.md(pl.DataFrame(rows))


def write_check(out: Path = OUTPUT_DIR / "moments_check.md", seed: int = 7) -> Path:
    """Rebuild every moments cache, then write label distributions and hand-check examples."""
    from road_to_donk import benchmark as bm

    stats = build_all(force=True, log=lambda s: None)
    secs = [s["seconds"] for s in stats]
    m = _group(load_all())
    ev = m.filter("evaluated")
    metas = {x["demo_id"]: x for x in store.all_metas()}

    by_type = []
    for g in GROUPS.values():
        for t in EVALUATED:
            s = ev.filter((pl.col("group") == g) & (pl.col("type") == t))
            by_type.append({"grup": g, "tipe": t, "n": s.height,
                            **{lab: s.filter(pl.col("label") == lab).height for lab in LABELS}})
    reason_rows = []
    keys = ["moving_shot", "seen_from_edge", "slow_first_shot", "lost_first_sight", "crossfire", "team_kill"]
    for g in GROUPS.values():
        s = ev.filter((pl.col("group") == g) & pl.col("label").is_in(["blunder", "mistake", "inaccuracy"]))
        reason_rows.append({"grup": g, "momen berlabel salah": s.height,
                            **{k: s.filter(pl.col("reasons").list.contains(k)).height for k in keys}})

    # G4 questions on all engagements of the target players (current demos)
    engs = []
    for x in store.all_metas():
        for p in demo_players(x):
            engs.append(pl.read_parquet(store.demo_dir(x["demo_id"]) / f"engagements_{p}.parquet",
                                        columns=["player", "source", "engaged", "saw_first_ticks", "t_speed_peek"]))
    E = _group(pl.concat(engs)).filter("engaged") if engs else pl.DataFrame()
    lead_bins = E.with_columns(
        pl.when(pl.col("saw_first_ticks").is_null()).then(pl.lit("musuh tidak melihat"))
        .when(pl.col("saw_first_ticks") <= -SAW_FIRST_MIN_LEAD_TICKS).then(pl.lit(f"<= -{SAW_FIRST_MIN_LEAD_TICKS}"))
        .when(pl.col("saw_first_ticks") < 0).then(pl.lit("-1"))
        .when(pl.col("saw_first_ticks") == 0).then(pl.lit("0"))
        .when(pl.col("saw_first_ticks") < SAW_FIRST_MIN_LEAD_TICKS).then(pl.lit("+1"))
        .otherwise(pl.lit(f">= +{SAW_FIRST_MIN_LEAD_TICKS}")).alias("lead"))
    lead_vals = [f"<= -{SAW_FIRST_MIN_LEAD_TICKS}", "-1", "0", "+1", f">= +{SAW_FIRST_MIN_LEAD_TICKS}", "musuh tidak melihat"]
    edges = [25, 50, 75, 100, 125, 150, 200]
    speed_bins = E.with_columns(
        pl.col("t_speed_peek").cut(edges, labels=["<=25", "25-50", "50-75", "75-100", "100-125", "125-150",
                                                  "150-200", ">200"]).cast(pl.String).alias("speed"))
    speed_vals = ["<=25", "25-50", "50-75", "75-100", "100-125", "125-150", "150-200", ">200", None]

    # lost_first_sight tags dropped by the minimum lead
    d = m.filter((pl.col("type") == "death") & pl.col("death_tags").list.contains("lost_first_sight"))
    lfs_tag, lfs_kept = d.height, d.filter(pl.col("params").str.contains('"lost_first_sight"')).height

    # Hand-check examples
    ex = []
    for player, lab, n in EXAMPLE_PLAN:
        pool = ev.filter((pl.col("player") == player) & (pl.col("label") == lab)
                         & (pl.col("source") == "faceit" if player == "jkowi" else pl.lit(True)))
        if pool.height:
            ex.append(pool.sample(min(n, pool.height), seed=seed))
    exs = pl.concat(ex).sort("player", "demo_id", "round_num", "tick", descending=[True, False, False, False]) if ex else ev.head(0)
    ex_rows = []
    for i, r in enumerate(exs.iter_rows(named=True), 1):
        p = json.loads(r["params"])
        ex_rows.append({
            "#": i, "pemain": r["player"], "demo_id": r["demo_id"], "map": r["map"], "ronde": r["round_num"],
            "tick": r["tick"], "waktu": _clock(r["clock_s"]), "momen": TYPE_TEXT[r["type"]], "label": r["label"],
            "peluang menang": f"{_pct(r['wp_before'])} → {_pct(r['wp_after'])}" if r["wp_before"] is not None else "",
            "alasan": _keys_text(r["reasons"], p) or "-", "konteks": _keys_text(r["context"], p),
            "playdemo": Path(metas[r["demo_id"]]["path"]).stem, "tonton": f"`demo_gototick {r['goto_tick']}`",
        })

    dist_ev = _share_table(ev, "label", list(LABELS), "grup")
    lines = [
        "# Cek momen dan label (G3)",
        "",
        f"_Dibuat oleh `road-to-donk moments --check`, REVIEW_VERSION {REVIEW_VERSION}. Definisi: `moments.py`, "
        "ambang: `config.py` (blok G3)._",
        "",
        f"Ambang: blunder wp_lost ≥ {MOMENT_BLUNDER_WP_LOST:g}, mistake ≥ {MOMENT_MISTAKE_WP_LOST:g} (keduanya butuh "
        f"penyebab yang bisa dihindari), great wp_added ≥ {MOMENT_GREAT_WP_ADDED:g}; tembakan pertama lambat > "
        f"{MOMENT_SLOW_FIRST_SHOT_MS:g} ms (appear crosshair); saw_first / lost_first_sight butuh selisih ≥ "
        f"{SAW_FIRST_MIN_LEAD_TICKS} tick; lempar granat = jumlah granat turun + event tembak granat ≤ "
        f"{GRENADE_THROW_MATCH_SECONDS:g} dtk sebelumnya.",
        "",
        f"Data: {m.select('demo_id', 'player').n_unique()} (demo, pemain), {m.height} momen, {ev.height} dinilai. "
        f"Waktu bangun per demo (termasuk baca tabel winprob): median {sorted(secs)[len(secs) // 2] if secs else 0:.2f} dtk, "
        f"maks {max(secs) if secs else 0:.2f} dtk, total {sum(secs):.0f} dtk.",
        "",
        "## Distribusi label per grup (momen yang dinilai: duel, kill, mati, tanam bom)",
        "",
        dist_ev,
        "",
        "## Label per tipe momen",
        "",
        bm.md(pl.DataFrame(by_type)),
        "",
        "## Alasan pada momen blunder / mistake / inaccuracy",
        "",
        "Jumlah momen yang memuat alasan itu (satu momen bisa punya beberapa alasan).",
        "",
        bm.md(pl.DataFrame(reason_rows)),
        "",
        "## Tipe momen per grup",
        "",
        _share_table(m, "type", list(TYPES), "grup"),
        "",
        "## Pertanyaan G4",
        "",
        "**(a) saw_first.** Selisih tick `saw_first_ticks` di engagement engaged (positif = pemain melihat duluan). "
        f"saw_first dan lost_first_sight hanya dihitung bila selisih ≥ {SAW_FIRST_MIN_LEAD_TICKS} tick. "
        f"Kematian bertag lost_first_sight: {lfs_tag}; tetap jadi penyebab setelah syarat selisih: {lfs_kept}.",
        "",
        _share_table(lead_bins, "lead", lead_vals, "grup"),
        "",
        "**(b) prefire.** Tidak ada prefire tidak pernah dihitung sebagai kesalahan eksekusi (prefire melewatkan "
        "spray yang ditarik turun, karena sudut mata tanpa recoil). Prefire hanya muncul sebagai konteks.",
        "",
        "**(c) Kecepatan pemain saat peek** (`t_speed_peek`, rata-rata u/s dalam jendela peek, engagement engaged). "
        "Batas still/moving sekarang 100 u/s (`HOLD_MAX_SPEED`).",
        "",
        _share_table(speed_bins, "speed", speed_vals, "grup"),
        "",
        "## Contoh untuk dicek manual",
        "",
        "Buka demo di CS2 (`playdemo <playdemo>`), lalu salin perintah di kolom *tonton* ke console (mulai "
        f"{REWIND_SECONDS:g} detik sebelum first-seen atau momen). Isi penilaianmu di `labels/` (G0) atau catat di sini.",
        "",
        bm.md(pl.DataFrame(ex_rows)) if ex_rows else "tidak ada contoh",
        "",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out

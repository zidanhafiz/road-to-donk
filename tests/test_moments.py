"""Moments and labels (Phase 7 G3) from synthetic inputs, tick rate 64."""

import json

import polars as pl
import pytest

from road_to_donk import moments
from road_to_donk.config import (
    MOMENT_BLUNDER_WP_LOST, MOMENT_GREAT_WP_ADDED, MOMENT_MISTAKE_WP_LOST, MOMENT_SLOW_FIRST_SHOT_MS,
    SAW_FIRST_MIN_LEAD_TICKS,
)

TR = 64.0
ME, MATE, E1, E2 = 76561190000000001, 76561190000000002, 76561190000000011, 76561190000000012


# --- classify: one dict per moment ---------------------------------------------------------------

def death(**kw) -> dict:
    """A death by an enemy, without tags, in an engagement where the player shot fast and accurately."""
    m = {"type": "death", "kill_type": "enemy", "tick": 2000, "wp_lost": 0.0, "death_tags": [],
         "engagement_id": "e1", "first_seen_tick": 1900, "killer_first_seen_tick": 1900, "appear_type": "crosshair",
         "tts_ms": 200.0, "saw_first_ticks": 0, "saw_first": False, "team_kill": False}
    return m | kw


def kill(**kw) -> dict:
    m = {"type": "kill", "tick": 2000, "wp_added": 0.05, "engaged": True, "engagement_id": "e1",
         "first_seen_tick": 1950, "accurate_speed": True, "speed_first_shot": 20.0, "accurate_speed_limit": 73.1,
         "weapon": "ak47", "appear_type": "crosshair", "xh_dyaw_deg": 3.0, "tts_ms": 250.0, "saw_first_ticks": 0,
         "saw_first": False, "team_kill": False}
    return m | kw


def lab(m: dict) -> tuple[str, list[str]]:
    c = moments.classify(m, TR)
    return c["label"], c["reasons"]


@pytest.mark.parametrize("cost, label", [
    (MOMENT_BLUNDER_WP_LOST + 0.05, "blunder"),
    (MOMENT_BLUNDER_WP_LOST, "blunder"),  # boundary: >=
    (MOMENT_BLUNDER_WP_LOST - 0.01, "mistake"),
    (MOMENT_MISTAKE_WP_LOST, "mistake"),  # boundary: >=
    (MOMENT_MISTAKE_WP_LOST - 0.01, "inaccuracy"),  # avoidable cause, small cost
    (0.0, "inaccuracy"),
    (None, "inaccuracy"),  # no win probability (after the round end) counts as 0
])
def test_death_with_avoidable_cause_by_cost(cost, label):
    assert lab(death(wp_lost=cost, death_tags=["crossfire"], crossfire_viewers=2)) == (label, ["crossfire"])


@pytest.mark.parametrize("cost", [0.0, 0.05, MOMENT_MISTAKE_WP_LOST, 0.6])
def test_death_without_cause_is_neutral_whatever_the_cost(cost):
    assert lab(death(wp_lost=cost)) == ("neutral", ["no_clear_error"])


def test_not_traded_and_flashed_are_not_enough_alone_but_kept_as_context():
    c = moments.classify(death(wp_lost=0.4, death_tags=["not_traded", "flashed"], teammates_alive=3,
                               flashed_by="enemy"), TR)
    assert (c["label"], c["reasons"]) == ("neutral", ["no_clear_error"])
    assert c["context"] == ["flashed", "not_traded"]
    assert json.loads(c["params"])["not_traded"] == {"teammates_alive": 3}


def test_every_death_cause_and_overlap():
    m = death(wp_lost=0.3, death_tags=["moving_shot", "seen_from_edge", "lost_first_sight", "crossfire", "not_traded"],
              last_shot_speed=150.0, last_shot_weapon="ak47", crossfire_viewers=2, engagement_id="e1",
              first_seen_tick=1900, killer_first_seen_tick=1930, appear_type="edge")
    c = moments.classify(m, TR)
    assert c["label"] == "blunder"
    assert c["reasons"] == ["moving_shot", "seen_from_edge", "lost_first_sight", "crossfire"]
    p = json.loads(c["params"])
    assert p["moving_shot"] == {"speed": 150, "limit": 73, "weapon": "ak47", "shot": "last"}
    assert p["lost_first_sight"] == {"lead_ms": round(30 * 1000 / TR)}
    assert p["seen_from_edge"] == {"never_seen": False}


def test_lost_first_sight_needs_the_minimum_lead():
    short = death(wp_lost=0.3, death_tags=["lost_first_sight"], first_seen_tick=1900,
                  killer_first_seen_tick=1900 + SAW_FIRST_MIN_LEAD_TICKS - 1)
    assert lab(short) == ("neutral", ["no_clear_error"])
    enough = short | {"killer_first_seen_tick": 1900 + SAW_FIRST_MIN_LEAD_TICKS}
    assert lab(enough) == ("blunder", ["lost_first_sight"])


def test_slow_first_shot_on_a_death_is_avoidable():
    assert lab(death(wp_lost=0.15, tts_ms=MOMENT_SLOW_FIRST_SHOT_MS + 1)) == ("mistake", ["slow_first_shot"])
    assert lab(death(wp_lost=0.15, tts_ms=MOMENT_SLOW_FIRST_SHOT_MS)) == ("neutral", ["no_clear_error"])
    # never shot at the killer: alive time since first-seen counts
    no_shot = death(wp_lost=0.3, tts_ms=None, first_seen_tick=2000 - 64, tick=2000)  # 1000 ms
    c = moments.classify(no_shot, TR)
    assert (c["label"], c["reasons"]) == ("blunder", ["slow_first_shot"])
    assert json.loads(c["params"])["slow_first_shot"]["no_shot"] is True
    assert lab(no_shot | {"first_seen_tick": 2000 - 30}) == ("neutral", ["no_clear_error"])  # 469 ms
    # only for enemies that appeared near the crosshair
    assert lab(death(wp_lost=0.3, tts_ms=900.0, appear_type="edge")) == ("neutral", ["no_clear_error"])


def test_unseen_killer_and_bot_killer():
    c = moments.classify(death(wp_lost=0.3, death_tags=["seen_from_edge"], engagement_id=None,
                               first_seen_tick=None, appear_type=None, tts_ms=None), TR)
    assert (c["label"], c["reasons"]) == ("blunder", ["seen_from_edge"])
    assert json.loads(c["params"])["seen_from_edge"] == {"never_seen": True}
    # bot killer: visibility tags are null -> no tags
    assert lab(death(wp_lost=0.3, death_tags=[])) == ("neutral", ["no_clear_error"])


@pytest.mark.parametrize("kill_type", ["suicide", "world", "teamkill"])
def test_non_enemy_deaths_have_no_avoidable_cause(kill_type):
    assert lab(death(kill_type=kill_type, wp_lost=0.4, tts_ms=900.0, death_tags=[])) == ("neutral", ["no_clear_error"])


def test_kill_labels():
    assert lab(kill(wp_added=MOMENT_GREAT_WP_ADDED + 0.1)) == ("great", ["high_impact"])
    assert lab(kill(wp_added=MOMENT_GREAT_WP_ADDED)) == ("great", ["high_impact"])  # boundary: >=
    assert lab(kill(wp_added=MOMENT_GREAT_WP_ADDED - 0.01)) == ("good", [])
    assert lab(kill(wp_added=None)) == ("good", [])
    # an execution error makes even a big kill an inaccuracy (rule 3 before rule 5)
    assert lab(kill(wp_added=0.4, accurate_speed=False, speed_first_shot=180.0)) == ("inaccuracy", ["moving_shot"])
    assert lab(kill(appear_type="edge", xh_dyaw_deg=-50.0)) == ("inaccuracy", ["seen_from_edge"])
    assert lab(kill(tts_ms=MOMENT_SLOW_FIRST_SHOT_MS + 50)) == ("inaccuracy", ["slow_first_shot"])
    assert lab(kill(tts_ms=900.0, appear_type="edge")) == ("inaccuracy", ["seen_from_edge"])  # slow only on crosshair
    assert lab(kill(accurate_speed=None)) == ("good", [])  # weapon without a max speed (knife)
    both = kill(accurate_speed=False, speed_first_shot=200.0, tts_ms=700.0)
    assert lab(both) == ("inaccuracy", ["moving_shot", "slow_first_shot"])
    # a kill without an engagement (wallbang, grenade) has no execution facts
    assert lab({"type": "kill", "tick": 10, "wp_added": 0.3, "engaged": None, "team_kill": False}) == ("great", ["high_impact"])


def test_prefire_is_never_an_error_and_saw_first_needs_a_lead():
    c = moments.classify(kill(prefire=True, prefire_shots=2, saw_first_ticks=SAW_FIRST_MIN_LEAD_TICKS), TR)
    assert (c["label"], c["reasons"]) == ("good", [])
    assert c["context"] == ["saw_first", "prefire"]
    assert moments.classify(kill(prefire=False, saw_first_ticks=1, saw_first=True), TR)["context"] == []
    assert moments.classify(kill(saw_first_ticks=-SAW_FIRST_MIN_LEAD_TICKS), TR)["context"] == ["seen_first"]
    c = moments.classify(kill(saw_first_ticks=None, saw_first=True), TR)
    assert json.loads(c["params"])["saw_first"] == {"enemy_never_saw": True}


def test_team_kill_is_a_loss_with_an_avoidable_cause():
    tk = kill(team_kill=True, wp_added=None, wp_lost=0.3)
    assert lab(tk) == ("blunder", ["team_kill"])
    assert lab(tk | {"wp_lost": 0.12}) == ("mistake", ["team_kill"])
    assert lab(tk | {"wp_lost": 0.02}) == ("inaccuracy", ["team_kill"])


def test_duel_plant_grenade_no_contact():
    duel = kill(type="duel", wp_added=None)
    assert lab(duel) == ("good", [])
    assert lab(duel | {"tts_ms": 700.0}) == ("inaccuracy", ["slow_first_shot"])
    assert lab(duel | {"engaged": False, "tts_ms": 700.0}) == ("good", [])
    assert lab({"type": "plant", "tick": 1, "wp_added": 0.25}) == ("great", ["high_impact"])
    assert lab({"type": "plant", "tick": 1, "wp_added": 0.05}) == ("good", [])
    g = moments.classify({"type": "grenade", "tick": 1, "grenade": "smoke"}, TR)
    assert (g["label"], g["reasons"], g["context"]) == ("good", [], ["grenade"])
    n = moments.classify({"type": "no_contact", "tick": 1, "wp_before": 0.5, "wp_after": 0.0}, TR)
    assert (n["label"], n["context"]) == ("good", ["no_contact"])
    assert json.loads(n["params"])["no_contact"] == {"round_won": False}


def test_trade_context():
    assert moments.classify(kill(trade="gave"), TR)["context"] == ["trade_gave"]
    assert moments.classify(death(trade="received"), TR)["context"] == ["trade_received"]


# --- Moment builders -----------------------------------------------------------------------------

ROUNDS = pl.DataFrame({
    "round_num": [1, 2, 3, 4], "start_tick": [0, 3000, 6000, 9000], "freeze_end_tick": [500, 3500, 6500, 9500],
    "end_tick": [2500, 5500, 8500, 11500], "official_end_tick": [2900, 5900, 8900, 11900],
    "winner": [3, 2, 3, 2], "is_knife_round": [False] * 4,
}, schema_overrides={c: pl.Int32 for c in ("round_num", "start_tick", "freeze_end_tick", "end_tick",
                                           "official_end_tick", "winner")})


def kills_df(rows: list[tuple]) -> pl.DataFrame:
    """rows: (tick, attacker, victim, attacker_side, victim_side)."""
    return pl.DataFrame(rows, schema={"tick": pl.Int32, "attacker_steamid": pl.UInt64, "victim_steamid": pl.UInt64,
                                      "attacker_side": pl.String, "victim_side": pl.String}, orient="row")


ENG_DEFAULT = {
    "round_num": 1, "opponent_steamid": E1, "kill_tick": None, "death_tick": None, "engagement_id": "e", "outcome": "none",
    "engaged": True, "shots": 3, "weapon": "ak47", "speed_first_shot": 10.0, "accurate_speed": True,
    "xh_err_deg": 2.0, "crosshair_err_deg": 2.0, "xh_dyaw_deg": 1.5, "appear_type": "crosshair", "tts_ms": 250.0,
    "peek_type": "hold", "t_speed_peek": 20.0, "e_speed_peek": 200.0, "saw_first": False, "saw_first_ticks": 0,
    "prefire": False, "prefire_shots": 0, "wallbang_before_seen": False, "first_seen_tick": 1000,
}
ENG_SCHEMA = {"round_num": pl.Int32, "opponent_steamid": pl.UInt64, "kill_tick": pl.Int64, "death_tick": pl.Int64,
              "first_seen_tick": pl.Int64, "saw_first_ticks": pl.Int64, "tts_ms": pl.Float64,
              "speed_first_shot": pl.Float64, "accurate_speed": pl.Boolean}


def eng_df(*rows: dict) -> pl.DataFrame:
    return pl.DataFrame([ENG_DEFAULT | r for r in rows], schema_overrides=ENG_SCHEMA)


DEATH_DEFAULT = {"round_num": 1, "death_tick": 2000, "killer_steamid": E1, "traded_tick": None, "after_round_end": False,
                 "engagement_id": None, "kill_type": "enemy", "tags": [], "last_shot_speed": None,
                 "last_shot_weapon": None, "crossfire_viewers": 0, "killer_first_seen_tick": None,
                 "flashed_by": None, "teammates_alive": 0}


def deaths_df(*rows: dict) -> pl.DataFrame:
    schema = {"round_num": pl.Int32, "death_tick": pl.Int32, "killer_steamid": pl.UInt64, "traded_tick": pl.Int32,
              "after_round_end": pl.Boolean, "engagement_id": pl.String, "kill_type": pl.String,
              "tags": pl.List(pl.String), "last_shot_speed": pl.Float64, "last_shot_weapon": pl.String,
              "crossfire_viewers": pl.UInt32, "killer_first_seen_tick": pl.Int64, "flashed_by": pl.String,
              "teammates_alive": pl.UInt32}
    return pl.DataFrame([DEATH_DEFAULT | r for r in rows], schema=schema)


def test_kill_moments_trade_gave_team_kill_and_engagement_link():
    k = kills_df([
        (1000, E1, MATE, "terrorist", "counter-terrorist"),  # E1 kills my teammate
        (1100, ME, E1, "counter-terrorist", "terrorist"),  # I trade him 100 ticks later
        (1200, ME, E2, "counter-terrorist", "terrorist"),  # plain kill
        (1300, ME, MATE, "counter-terrorist", "counter-terrorist"),  # team kill
        (2700, ME, E2, "counter-terrorist", "terrorist"),  # after end_tick (round decided)
        (4000, E2, MATE, "terrorist", "counter-terrorist"),  # round 2: E2 kills mate ...
        (4000 + 6 * 64, ME, E2, "counter-terrorist", "terrorist"),  # ... 6 s later: not a trade
        (4500, ME, ME, "counter-terrorist", "counter-terrorist"),  # suicide: not a kill moment
    ])
    facts = moments.engagement_facts(eng_df({"engagement_id": "x", "kill_tick": 1100, "outcome": "win",
                                             "first_seen_tick": 1050}))
    out = moments.kill_moments(k, ROUNDS, facts, ME, TR).sort("tick")
    assert out["tick"].to_list() == [1100, 1200, 1300, 2700, 4000 + 384]
    assert out["trade"].to_list() == ["gave", None, None, None, None]
    assert out["team_kill"].to_list() == [False, False, True, False, False]
    assert out["after_round_end"].to_list() == [False, False, False, True, False]
    assert out["round_num"].to_list() == [1, 1, 1, 1, 2]
    assert out["engagement_id"].to_list() == ["x", None, None, None, None]
    assert out["first_seen_tick"][0] == 1050


def test_death_moments_trade_received_and_facts():
    facts = moments.engagement_facts(eng_df({"engagement_id": "k", "death_tick": 2000, "outcome": "loss",
                                             "first_seen_tick": 1900, "tts_ms": None}))
    d = deaths_df({"death_tick": 2000, "traded_tick": 2100, "engagement_id": "k", "tags": ["crossfire"]},
                  {"death_tick": 5000, "round_num": 2, "engagement_id": None})
    out = moments.death_moments(d, facts).sort("tick")
    assert out["type"].to_list() == ["death", "death"]
    assert out["trade"].to_list() == ["received", None]
    assert out["first_seen_tick"].to_list() == [1900, None]
    assert out["death_tags"][0].to_list() == ["crossfire"]


def test_duel_moments_only_engaged_without_a_death():
    f = moments.engagement_facts(eng_df(
        {"engagement_id": "a", "outcome": "none", "engaged": True, "first_seen_tick": 700},
        {"engagement_id": "b", "outcome": "none", "engaged": False},
        {"engagement_id": "c", "outcome": "win", "kill_tick": 1200},
        {"engagement_id": "d", "outcome": "loss", "death_tick": 1300},
    ))
    out = moments.duel_moments(f)
    assert out["engagement_id"].to_list() == ["a"]
    assert out["tick"].to_list() == [700]


def ticks_df(rows: list[tuple]) -> pl.DataFrame:
    """rows: (tick, round, health, he, flash, smoke, fire)."""
    return pl.DataFrame(rows, schema={"tick": pl.Int64, "round_num": pl.Int32, "health": pl.Int64,
                                      "util_he": pl.Int8, "util_flash": pl.Int8, "util_smoke": pl.Int8,
                                      "util_fire": pl.Int8}, orient="row").with_columns(pl.lit(3).alias("team_num"))


def test_grenade_moments_need_a_matching_throw_event_while_alive():
    t = ticks_df([
        (100, 1, 100, 1, 2, 1, 1),
        (110, 1, 100, 1, 1, 1, 1),  # flash -1, fire event 6 ticks before: thrown
        (120, 1, 100, 1, 1, 0, 1),  # smoke -1, no smoke event: dropped / given
        (130, 1, 100, 0, 1, 0, 1),  # HE -1, only a flash event: not this type -> dropped
        (200, 1, 100, 0, 1, 0, 0),  # molotov -1, incgrenade event 40 ticks before: outside 0.5 s (32 ticks)
        (300, 1, 0, 0, 0, 0, 0),  # death: everything drops, health 0
        (3600, 2, 100, 0, 0, 1, 0),
        (3610, 2, 100, 0, 0, 0, 0),  # round 2 smoke thrown
    ])
    shots = pl.DataFrame({"tick": [104, 125, 160, 3605, 3200],
                          "weapon": ["weapon_flashbang", "weapon_flashbang", "weapon_incgrenade", "weapon_smokegrenade",
                                     "weapon_ak47"]})
    out = moments.grenade_moments(t, shots, TR)
    assert out.select("tick", "round_num", "grenade").rows() == [(110, 1, "flash"), (3610, 2, "smoke")]
    assert set(out["type"]) == {"grenade"}


def test_no_contact_rounds():
    rounds = ROUNDS.select("round_num", "freeze_end_tick")
    present = pl.DataFrame({"round_num": [1, 2, 3]}, schema={"round_num": pl.Int32})  # absent in round 4
    eng = pl.DataFrame({"round_num": [1]}, schema={"round_num": pl.Int32})  # contact in round 1 (not engaged counts)
    events = pl.DataFrame({"round_num": [2, 3], "type": ["death", "grenade"]}, schema={"round_num": pl.Int32, "type": pl.String})
    out = moments.no_contact_moments(rounds, present, eng, events)
    assert out.select("round_num", "tick", "type").rows() == [(3, 6500, "no_contact")]


def test_attach_wp_uses_the_state_before_the_moment_and_the_team_side():
    points = pl.DataFrame({"round_num": [1, 1, 1], "seq": [0, 1, 2], "tick": [500, 1000, 1500],
                           "wp_ct_after": [0.5, 0.3, 0.6], "wp_n_after": [100, 50, 40], "wp_level_after": [0, 1, 1]},
                          schema_overrides={"round_num": pl.Int32, "wp_level_after": pl.Int8})
    ev = pl.DataFrame({"round_num": [1], "tick": [1500], "event": ["kill"], "victim_steamid": [E1],
                       "wp_before": [0.7], "wp_after": [0.4], "wp_n_after": [40], "wp_level_after": [1]},
                      schema_overrides={"round_num": pl.Int32, "victim_steamid": pl.UInt64, "wp_level_after": pl.Int8})
    m = pl.DataFrame({"type": ["duel", "duel", "grenade", "kill", "no_contact"],
                      "round_num": [1, 1, 1, 1, 1], "tick": [1000, 1001, 700, 1500, 500],
                      "opponent_steamid": [None, None, None, E1, None], "team_kill": [False, False, False, True, False],
                      "side": ["T"] * 5}, schema_overrides={"round_num": pl.Int32, "opponent_steamid": pl.UInt64})
    result = pl.DataFrame({"round_num": [1], "ct_win": [True]}, schema_overrides={"round_num": pl.Int32})
    out = moments.attach_wp(m, ev, points, result)
    # T side: own team wp = 1 - CT wp. A duel on the tick of a kill sees the state before it.
    assert out["wp_before"].to_list() == pytest.approx([0.5, 0.7, 0.5, 0.7, 0.5])
    assert out["wp_after"].to_list() == pytest.approx([0.5, 0.7, 0.5, 0.4, 0.0])  # no_contact: round lost by T
    assert out["wp_n"].to_list() == [100, 50, 100, 40, 100]
    # team kill: a loss, no wp_added
    assert out["wp_lost"].to_list()[3] == pytest.approx(0.3)
    assert out["wp_added"].to_list() == [None] * 5


# --- Whole demo ----------------------------------------------------------------------------------

def test_build_moments_end_to_end():
    kills = kills_df([
        (1000, E1, MATE, "terrorist", "counter-terrorist"),
        (1100, ME, E1, "counter-terrorist", "terrorist"),  # round 1: trade kill, clean, +0.25 -> great
        (2000, E2, ME, "terrorist", "counter-terrorist"),  # round 1: death, crossfire, -0.30 -> blunder
    ])
    eng = eng_df({"engagement_id": "a", "opponent_steamid": E1, "kill_tick": 1100, "outcome": "win", "first_seen_tick": 1060},
                 {"engagement_id": "b", "opponent_steamid": E2, "death_tick": 2000, "outcome": "loss", "first_seen_tick": 1950},
                 {"engagement_id": "c", "opponent_steamid": E2, "round_num": 2, "outcome": "none", "first_seen_tick": 4000,
                  "accurate_speed": False, "speed_first_shot": 150.0})
    deaths = deaths_df({"death_tick": 2000, "killer_steamid": E2, "engagement_id": "b", "tags": ["crossfire"],
                        "crossfire_viewers": 2})
    t = []
    for rnd, (a, b) in enumerate([(500, 2000), (3500, 5500), (6500, 8500)], 1):
        for tick in range(a, b + 1, 50):
            alive = not (rnd == 1 and tick >= 2000)
            t.append((tick, rnd, 100 if alive else 0, 0, 1 if tick < 7000 or rnd != 3 else 0, 0, 0))
    ticks = ticks_df(t)
    shots = pl.DataFrame({"tick": [6990], "weapon": ["weapon_flashbang"]})
    wp_events = pl.DataFrame({
        "round_num": [1, 1], "tick": [1100, 2000], "event": ["kill", "death"], "victim_steamid": [E1, ME],
        "wp_before": [0.40, 0.65], "wp_after": [0.65, 0.35], "wp_n_after": [80, 60], "wp_level_after": [0, 0],
    }, schema_overrides={"round_num": pl.Int32, "victim_steamid": pl.UInt64, "wp_level_after": pl.Int8})
    points = pl.DataFrame({"round_num": [1, 1, 1, 1, 2, 3], "seq": [0, 1, 2, 3, 0, 0],
                           "tick": [500, 1000, 1100, 2000, 3500, 6500],
                           "wp_ct_after": [0.5, 0.4, 0.65, 0.35, 0.55, 0.6], "wp_n_after": [1] * 6,
                           "wp_level_after": [0] * 6},
                          schema_overrides={"round_num": pl.Int32, "wp_level_after": pl.Int8})
    m = moments.build_moments(demo_id="d", source="faceit", map_name="de_mirage", player="jkowi", steamid=ME,
                              tick_rate=TR, rounds=ROUNDS, kills=kills, eng=eng, deaths=deaths, player_ticks=ticks,
                              shots=shots, wp_events=wp_events, points=points)
    assert m.columns == moments.COLUMNS
    got = m.select("round_num", "moment_idx", "type", "label").rows()
    assert got == [(1, 0, "kill", "great"), (1, 1, "death", "blunder"), (2, 0, "duel", "inaccuracy"),
                   (3, 0, "no_contact", "good"), (3, 1, "grenade", "good")]
    k = m.row(0, named=True)
    assert k["trade"] == "gave" and k["engagement_id"] == "a" and k["wp_added"] == pytest.approx(0.25)
    assert k["goto_tick"] == max(500, 1060 - 5 * 64)
    assert k["clock_s"] == pytest.approx((1100 - 500) / TR)
    d = m.row(1, named=True)
    assert d["reasons"] == ["crossfire"] and d["wp_lost"] == pytest.approx(0.30)
    assert m["evaluated"].to_list() == [True, True, True, False, False]
    assert m["map"][0] == "mirage" and m["side"].unique().to_list() == ["CT"]
    nc = m.row(3, named=True)
    assert nc["wp_before"] == pytest.approx(0.6) and nc["wp_after"] == 1.0  # CT won round 3
    assert json.loads(m.row(2, named=True)["params"])["moving_shot"]["shot"] == "first"

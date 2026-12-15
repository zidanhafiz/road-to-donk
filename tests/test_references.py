"""References (G5) core pieces on synthetic data: decision point, candidates, choice, outcome, aggregation."""

import numpy as np
import polars as pl
import pytest

from road_to_donk import references as ref
from road_to_donk.config import (
    DECISION_FALLBACK_SECONDS, HOLD_MAX_SPEED, REF_EXAMPLES, REF_MIN_CASES, REF_MIN_PER_CHOICE,
    REF_NO_CONTACT_SECONDS,
)

RATE = 16.0
BASE = 76561190000000000
P1, P2, E1, E2 = BASE + 1, BASE + 2, BASE + 11, BASE + 12
TEAM = {P1: 3, P2: 3, E1: 2, E2: 2}
SLOTS = {P1: 0, P2: 1, E1: 2, E2: 3}


# --- Decision point ------------------------------------------------------------------------------

def test_decision_point_last_still_snapshot_before_contact():
    ticks = np.arange(0, 200, 8)  # 2 Hz at 16 tick
    speeds = np.where(ticks < 120, 20.0, 230.0)  # still, then runs into contact at 160
    i, rule = ref.decision_point(ticks, speeds, 160, RATE)
    assert (ticks[i], rule) == (112, "still")


def test_decision_point_skips_the_stop_at_the_end_of_a_peek():
    ticks = np.arange(0, 200, 8)
    speeds = np.where((ticks < 128) | (ticks == 152), 20.0, 230.0)  # still until 120, counter-strafe at 152
    i, rule = ref.decision_point(ticks, speeds, 160, RATE)
    assert (ticks[i], rule) == (120, "still")


def test_decision_point_ignores_still_samples_older_than_lookback():
    ticks = np.arange(0, 200, 8)
    speeds = np.where(ticks < 40, 0.0, 230.0)  # last still sample at 32, contact at 160 (> 4 s later)
    i, rule = ref.decision_point(ticks, speeds, 160, RATE)
    assert rule == "fallback" and ticks[i] == 160 - DECISION_FALLBACK_SECONDS * RATE


def test_decision_point_earliest_and_none():
    ticks = np.arange(0, 40, 8)
    speeds = np.full(len(ticks), 250.0)
    i, rule = ref.decision_point(ticks, speeds, 20, RATE)  # contact 1.25 s into the round
    assert (ticks[i], rule) == (0, "earliest")
    assert ref.decision_point(ticks, speeds, 0, RATE) is None


def test_contact_tick_of_death():
    assert ref.contact_tick_of_death(500, 450, 430) == 430
    assert ref.contact_tick_of_death(500, None, 470) == 470
    assert ref.contact_tick_of_death(500, None, None) == 500


# --- Candidates ----------------------------------------------------------------------------------

def _snap(**kw):
    row = {"demo_id": "d1", "round_num": 1, "tick": 0, "steamid": 1, "map": "mirage", "side": "CT",
           "bomb_planted": 0, "x": 0.0, "y": 0.0, "z": 0.0, "speed": 0.0, "since_contact": None, "clock": 30.0,
           "alive_own": 5, "alive_enemy": 5, "team_equip": 4500.0, "util_he": 0, "util_flash": 1,
           "util_smoke": 1, "util_fire": 0, "mates_near": 1, "enemies_known": 0, "source": "pro",
           "contact": True}
    row.update(kw)
    return row


def _frame(rows):
    return pl.DataFrame(rows, schema_overrides={"since_contact": pl.Float32})


def test_safe_filters_speed_and_recent_contact():
    df = _frame([_snap(speed=50.0), _snap(speed=HOLD_MAX_SPEED + 1), _snap(since_contact=REF_NO_CONTACT_SECONDS / 2),
                 _snap(since_contact=REF_NO_CONTACT_SECONDS)])
    assert ref.safe(df).height == 2


def test_nearest_groups_dedupes_and_caps_distance():
    rows = [
        _snap(tick=0, x=10.0), _snap(tick=32, x=20.0),  # same (demo, round, player): one kept, the nearest
        _snap(steamid=2, x=150.0),  # distance 0.5
        _snap(steamid=3, x=3000.0),  # distance 10: beyond the max distance
        _snap(steamid=4, side="T"),  # other side
        _snap(steamid=5, bomb_planted=1),  # other bomb status
    ]
    pool = ref.Pool(_frame(rows))
    got = pool.nearest(_snap(), k=10, max_distance=2.5)
    assert got["steamid"].to_list() == [1, 2]
    assert got["tick"][0] == 0 and got["distance"][1] == pytest.approx(0.5)
    assert pool.nearest(_snap(), k=1)["steamid"].to_list() == [1]


def test_similar_widens_to_l2():
    # REF_MIN_CASES players 600 u away: too far for L1 (distance 2 * ... > max), inside L2
    rows = [_snap(steamid=i, x=900.0) for i in range(REF_MIN_CASES)]
    c, pool, level = ref.Pool(_frame(rows)).similar(_snap())
    assert level == "L2" and c.height == REF_MIN_CASES and pool.height == REF_MIN_CASES
    c, _, level = ref.Pool(_frame([_snap(steamid=i, x=30.0) for i in range(REF_MIN_CASES)])).similar(_snap())
    assert level == "L1"


def test_similar_keeps_the_nearest_with_contact_and_widens_on_contact_count():
    # L1: many close candidates, but fewer than REF_MIN_CASES with contact; L2 adds far ones with contact
    close = [_snap(steamid=i, x=30.0, contact=i < REF_MIN_CASES - 1) for i in range(40)]
    far = [_snap(steamid=100 + i, x=900.0) for i in range(5)]
    c, pool, level = ref.Pool(_frame(close + far)).similar(_snap())
    assert level == "L2" and c["contact"].all() and c.height == REF_MIN_CASES - 1 + 5
    assert pool.height == 45 and (~pool["contact"]).sum() == 40 - (REF_MIN_CASES - 1)
    # pool_k caps the pool before the contact filter; k caps the contact set
    rows = [_snap(steamid=i, x=float(i), contact=i % 2 == 0) for i in range(60)]
    c, pool, level = ref.Pool(_frame(rows)).similar(_snap(), pool_k=40, k=REF_MIN_CASES)
    assert level == "L1" and pool.height == 40 and c.height == REF_MIN_CASES
    assert c["steamid"].to_list() == list(range(0, 2 * REF_MIN_CASES, 2))  # nearest first
    # each (demo, round, player) is represented in the contact set by its nearest snapshot WITH contact,
    # even when its nearest snapshot overall had none; the pool keeps the nearest snapshot overall
    rows = [_snap(steamid=i, x=10.0, contact=False) for i in range(REF_MIN_CASES)] + \
           [_snap(steamid=i, tick=32, x=20.0, contact=True) for i in range(REF_MIN_CASES)]
    c, pool, _ = ref.Pool(_frame(rows)).similar(_snap())
    assert c.height == REF_MIN_CASES and c["tick"].unique().to_list() == [32]
    assert pool.height == REF_MIN_CASES and not pool["contact"].any()


def test_similar_falls_back_to_l3_on_any_map_without_position():
    # this map: too few with contact even at L2; other maps: the same situation at any position
    here = [_snap(steamid=i, x=60.0) for i in range(REF_MIN_CASES - 2)]
    other = [_snap(demo_id="d2", map="nuke", steamid=100 + i, x=9000.0, y=-9000.0, z=500.0) for i in range(10)]
    other += [_snap(demo_id="d3", map="nuke", steamid=200, side="T")]  # other side: never similar
    other += [_snap(demo_id="d4", map="ancient", steamid=300, alive_enemy=1, clock=90.0)]  # other situation
    c, pool, level = ref.Pool(_frame(here + other)).similar(_snap())
    assert level == "L3" and c.height == REF_MIN_CASES - 2 + 10
    assert set(c["map"].to_list()) == {"mirage", "nuke"} and pool.height == c.height
    # still conditioned on contact, and L3 is where it stays when even L3 has too few
    rows = [_snap(steamid=i, contact=i < 3) for i in range(30)]
    c, pool, level = ref.Pool(_frame(rows)).similar(_snap())
    assert level == "L3" and c.height == 3 and pool.height == 30
    assert ref.suggest(c.with_columns(pl.lit("hold").alias("choice"), pl.lit(0.0).alias("wp_delta")),
                       "hold")["status"] == "not_enough"


def test_abstract_features_ignore_position():
    a, b = _frame([_snap()]), _frame([_snap(x=5000.0, y=-300.0, z=200.0, map="nuke")])
    assert np.allclose(ref.abstract_features(a), ref.abstract_features(b))
    assert not np.allclose(ref.features(a), ref.features(b))
    assert ref.abstract_features(a).shape[1] == ref.features(a).shape[1] - 3


def test_own_demo_is_never_a_candidate():
    rows = [_snap(demo_id="own", steamid=i, x=10.0) for i in range(REF_MIN_CASES)]
    rows += [_snap(demo_id="ref", steamid=100 + i, x=40.0) for i in range(REF_MIN_CASES)]
    pool = ref.Pool(_frame(rows))
    assert pool.nearest(_snap(), k=100)["demo_id"].to_list()[:REF_MIN_CASES] == ["own"] * REF_MIN_CASES
    for level_kw in ({}, {"pos_scale": 600.0}, {"abstract": True}):
        got = pool.nearest(_snap(), k=100, exclude_demo="own", **level_kw)
        assert got.height == REF_MIN_CASES and set(got["demo_id"]) == {"ref"}
    c, p, level = pool.similar(_snap(), exclude_demo="own")
    assert level == "L1" and set(c["demo_id"]) == set(p["demo_id"]) == {"ref"}
    # the own demo alone is not enough: L3 finds nothing either
    c, p, level = ref.Pool(_frame(rows[:REF_MIN_CASES])).similar(_snap(), exclude_demo="own")
    assert level == "L3" and c.height == 0 and p.height == 0


# --- Track and choice ----------------------------------------------------------------------------

def _ticks(plan, n=161):
    """Every tick 0..n-1 of one round; plan[sid](t) overrides the default state."""
    rows = []
    for t in range(n):
        for sid, team in TEAM.items():
            row = {"tick": t, "steamid": sid, "round_num": 1, "x": 0.0, "y": 0.0, "z": 0.0, "vx": 0.0, "vy": 0.0,
                   "health": 100, "team_num": team, "spotted_mask": 0, "util_he": 0, "util_flash": 1,
                   "util_smoke": 0, "util_fire": 0}
            row.update({P2: {"x": 0.0, "y": 3000.0}, E1: {"x": 2000.0}, E2: {"x": 2000.0, "y": 3000.0}}.get(sid, {}))
            row.update(plan.get(sid, lambda t: {})(t))
            rows.append(row)
    return pl.DataFrame(rows, schema_overrides={"steamid": pl.UInt64, "spotted_mask": pl.UInt64,
                                                "round_num": pl.Int32})


def _track(plan):
    return ref.build_track(_ticks(plan), SLOTS, RATE, step=1)


def _bit(sid):
    return 1 << SLOTS[sid]


def _run(t, speed=230.0, start=0, stop=None):
    """P1 runs +x at `speed` from tick `start` (until `stop`)."""
    end = t if stop is None else min(t, stop)
    moved = max(end - start, 0) * speed / RATE
    v = speed if start <= t < (stop if stop is not None else 10 ** 9) else 0.0
    return {"x": moved, "vx": v}


def seen_from(tick):
    """E1 sees P1 from `tick` on (P1's bit in E1's mask)."""
    return lambda t: {"spotted_mask": _bit(P1)} if t >= tick else {}


def test_choice_hold_when_enemy_comes():
    tr = _track({E1: seen_from(40)})
    c = ref.classify_choice(tr, P1, 0)
    assert c["choice"] == "hold" and c["contact_tick"] == 40 and c["speed_at_contact"] == 0


def test_choice_solo_peek():
    tr = _track({P1: lambda t: _run(t, start=16), E1: seen_from(40)})
    c = ref.classify_choice(tr, P1, 0, ref_xy=(2000.0, 0.0))
    assert c["choice"] == "solo_peek" and not c["mate_close"] and not c["mate_contact"]


def test_choice_team_peek_mate_close_or_mate_contact():
    near = {P2: lambda t: {"x": 100.0, "y": 300.0}}
    tr = _track({P1: lambda t: _run(t, start=16), E1: seen_from(40), **near})
    assert ref.classify_choice(tr, P1, 0)["choice"] == "team_peek"
    # far mate whose own contact starts 0.5 s after P1's contact
    tr = _track({P1: lambda t: _run(t, start=16), E1: seen_from(40),
                 E2: lambda t: {"spotted_mask": _bit(P2)} if t >= 48 else {}})
    c = ref.classify_choice(tr, P1, 0)
    assert c["choice"] == "team_peek" and c["mate_contact"] and not c["mate_close"]


def test_choice_utility_first():
    tr = _track({P1: lambda t: {**_run(t, start=24), "util_flash": 1 if t < 20 else 0}, E1: seen_from(40)})
    assert ref.classify_choice(tr, P1, 0)["choice"] == "utility_first"
    # a throw after the contact does not count
    tr = _track({P1: lambda t: {**_run(t, start=16), "util_flash": 1 if t < 50 else 0}, E1: seen_from(40)})
    assert ref.classify_choice(tr, P1, 0)["choice"] == "solo_peek"


def test_choice_fall_back_advance_and_rotate():
    away = lambda t: {"x": -min(t, 48) * 230.0 / RATE, "vx": -230.0 if t < 48 else 0.0}  # 690 u away from +x
    tr = _track({P1: away})
    c = ref.classify_choice(tr, P1, 0, ref_xy=(2000.0, 0.0))
    assert c["choice"] == "fall_back" and c["contact_tick"] is None and c["ref_change"] == pytest.approx(690.0)
    side = lambda t: {"y": min(t, 16) * 230.0 / RATE, "vy": 230.0 if t < 16 else 0.0}  # 230 u sideways
    c = ref.classify_choice(_track({P1: side}), P1, 0, ref_xy=(2000.0, 0.0))
    assert c["choice"] == "rotate" and c["displacement"] == pytest.approx(230.0)
    assert c["ref_change"] == pytest.approx(np.hypot(2000.0, 230.0) - 2000.0)  # +13 u: sideways, not toward
    # 230 u toward the reference point, stopped before any contact: advance
    toward = lambda t: {"x": min(t, 16) * 230.0 / RATE, "vx": 230.0 if t < 16 else 0.0}
    c = ref.classify_choice(_track({P1: toward}), P1, 0, ref_xy=(2000.0, 0.0))
    assert c["choice"] == "advance" and c["ref_change"] == pytest.approx(-230.0)
    # the same move toward a point off to the side shrinks the distance by less than ADVANCE_UNITS: rotate
    c = ref.classify_choice(_track({P1: toward}), P1, 0, ref_xy=(0.0, 2000.0))
    assert c["choice"] == "rotate"
    # no reference point at all (no alive enemy, none given): every move is a rotate
    dead = {E1: lambda t: {"health": 0}, E2: lambda t: {"health": 0}}
    c = ref.classify_choice(_track({P1: toward, **dead}), P1, 0)
    assert c["choice"] == "rotate" and c["ref_change"] == 0.0


def test_choice_window_stops_at_round_end_and_death():
    tr = _track({P1: lambda t: {"health": 0} if t >= 20 else {}})
    c = ref.classify_choice(tr, P1, 0)
    assert c["contact_tick"] == 20 and c["choice"] == "hold"


def _two_rounds(plan):
    """plan with round 2 from tick 80 on."""
    return {s: (lambda t, f=plan.get(s, lambda t: {}): {**f(t), "round_num": 1 if t < 80 else 2}) for s in TEAM}


@pytest.mark.parametrize("plan", [
    {E1: seen_from(40)},  # P1 spotted from 40
    {P1: lambda t: {"health": 0} if t >= 100 else {}},  # P1 dies at 100
    {E2: lambda t: {"spotted_mask": _bit(P2)} if 30 <= t < 50 else {}},  # P2 sees E2 for a while, P1 never
    _two_rounds({E1: seen_from(90)}),  # contact only in the next round
    {P1: lambda t: {"spotted_mask": _bit(E2)} if t in (70, 71) else {}},  # E2 sees P1 briefly
])
def test_contact_in_window_matches_classify_choice(plan):
    tr = _track(plan)
    t0s = np.arange(0, 161, 3)
    for sid in (P1, P2):
        fast = ref.contact_in_window(tr, np.full(len(t0s), sid, dtype=np.uint64), t0s)
        slow = [ref.classify_choice(tr, sid, int(t))["contact_tick"] is not None for t in t0s]
        assert fast.tolist() == slow
    with pytest.raises(KeyError):
        ref.contact_in_window(tr, [BASE + 99], [0])


def test_contact_in_window_round_boundary():
    tr = _track(_two_rounds({E1: seen_from(90)}))
    assert ref.contact_in_window(tr, [P1, P1], [60, 80]).tolist() == [False, True]


# --- Outcome -------------------------------------------------------------------------------------

def test_outcome():
    steps = pl.DataFrame({"tick": [0, 100, 300], "wp_ct": [0.5, 0.3, 0.0]})
    kills = pl.DataFrame({"tick": [100, 120], "attacker_steamid": [E1, P1], "victim_steamid": [P2, E1],
                          "attacker_side": ["T", "CT"], "victim_side": ["CT", "T"]},
                         schema_overrides={"attacker_steamid": pl.UInt64, "victim_steamid": pl.UInt64})
    dmg = kills.with_columns(pl.lit(100).alias("dmg_health"))
    o = ref.outcome(steps=steps, kills=kills, damages=dmg, steamid=P1, side="CT", t0=50, tick_rate=RATE,
                    round_won=False)
    assert o["wp_t0"] == 0.5 and o["wp_delta"] == pytest.approx(-0.2)
    assert o["survived"] and o["kill"] and o["damage"] == 100
    t = ref.outcome(steps=steps, kills=kills, damages=dmg, steamid=P1, side="T", t0=50, tick_rate=RATE,
                    round_won=True, horizon=20.0)  # window reaches the round end (CT lost)
    assert t["wp_delta"] == pytest.approx(0.5)


def test_outcomes_vectorised_equal_outcome():
    steps = pl.DataFrame({"round_num": [1, 1, 1, 2, 2], "tick": [0, 100, 300, 400, 500],
                          "wp_ct": [0.5, 0.3, 0.0, 0.6, 1.0]})
    kills = pl.DataFrame({"tick": [100, 120, 450, 460], "attacker_steamid": [E1, P1, P2, P2],
                          "victim_steamid": [P2, E1, P1, E2], "attacker_side": ["T", "CT", "CT", "CT"],
                          "victim_side": ["CT", "T", "CT", "T"]},
                         schema_overrides={"attacker_steamid": pl.UInt64, "victim_steamid": pl.UInt64})
    winner = {1: 2, 2: 3}
    pts = pl.DataFrame({"round_num": [1, 1, 1, 2, 2, 2, 3], "tick": [50, 99, 250, 400, 455, 455, 600],
                        "steamid": [P1, P2, E1, P1, P2, E2, P1], "side": ["CT", "CT", "T", "CT", "CT", "T", "CT"]},
                       schema_overrides={"steamid": pl.UInt64})
    fast = ref.outcomes(pts, steps=steps, kills=kills, winner=winner, tick_rate=RATE)
    for r in fast.filter(pl.col("round_num") < 3).iter_rows(named=True):
        slow = ref.outcome(steps=steps.filter(pl.col("round_num") == r["round_num"]), kills=kills,
                           damages=kills.with_columns(pl.lit(0).alias("dmg_health")), steamid=r["steamid"],
                           side=r["side"], t0=r["tick"], tick_rate=RATE,
                           round_won=winner[r["round_num"]] == (3 if r["side"] == "CT" else 2))
        for k in ("wp_t0", "wp_delta"):
            assert r[k] == pytest.approx(slow[k]), (r, k)
        assert (r["survived"], r["kill"], r["round_won"]) == (slow["survived"], slow["kill"], slow["round_won"]), r
    assert fast["survived"].to_list()[:6] == [True, False, True, False, True, False]
    assert fast["kill"].to_list()[:6] == [True, False, False, False, True, False]  # P2's teamkill is not a kill
    last = fast.row(6, named=True)  # a round without eval-bar steps: no win probability
    assert last["wp_t0"] is None and last["wp_delta"] is None


# --- Aggregation ---------------------------------------------------------------------------------

def _cases(spec):
    """spec: {choice: list of wp_delta}"""
    rows = [{"choice": c, "wp_delta": v, "survived": v > 0, "kill": False, "round_won": v > 0, "is_donk": False}
            for c, vals in spec.items() for v in vals]
    return pl.DataFrame(rows)


def test_aggregate():
    a = ref.aggregate(_cases({"hold": [0.1, 0.2, 0.3], "solo_peek": [-0.2]}))
    assert a["choice"].to_list() == ["hold", "solo_peek"]
    h = a.row(0, named=True)
    assert h["n"] == 3 and h["share"] == 0.75 and h["wp_delta"] == pytest.approx(0.2)
    assert h["ci_lo"] <= 0.2 <= h["ci_hi"]


def test_aggregate_marks_few_cases():
    a = ref.aggregate(_cases({"hold": [0.1] * REF_MIN_PER_CHOICE, "solo_peek": [-0.2] * (REF_MIN_PER_CHOICE - 1)}))
    assert dict(zip(a["choice"], a["few_cases"])) == {"hold": False, "solo_peek": True}
    assert "few_cases" in ref.aggregate(_cases({})).columns


def test_examples_of_the_suggested_choice():
    rows = [
        {"choice": "hold", "wp_delta": 0.2, "survived": True, "is_donk": False, "distance": 0.5, "demo_id": "a"},
        {"choice": "hold", "wp_delta": 0.1, "survived": True, "is_donk": True, "distance": 2.0, "demo_id": "b"},
        {"choice": "hold", "wp_delta": 0.3, "survived": False, "is_donk": True, "distance": 0.1, "demo_id": "c"},
        {"choice": "hold", "wp_delta": -0.1, "survived": True, "is_donk": False, "distance": 0.2, "demo_id": "d"},
        {"choice": "hold", "wp_delta": 0.0, "survived": True, "is_donk": False, "distance": 0.3, "demo_id": "e"},
        {"choice": "solo_peek", "wp_delta": 0.4, "survived": True, "is_donk": True, "distance": 0.1, "demo_id": "f"},
        {"choice": "hold", "wp_delta": 0.05, "survived": True, "is_donk": False, "distance": 1.0, "demo_id": "g"},
        {"choice": "hold", "wp_delta": 0.05, "survived": True, "is_donk": False, "distance": 1.5, "demo_id": "h"},
    ]
    cases = pl.DataFrame(rows)
    sug = {"status": "suggest", "best": "hold"}
    # went well = positive Δwp and survived; donk first, then nearest; at most REF_EXAMPLES
    assert ref.examples(cases, sug)["demo_id"].to_list() == ["b", "a", "g", "h"][:REF_EXAMPLES]
    assert ref.examples(cases, sug, k=10)["demo_id"].to_list() == ["b", "a", "g", "h"]
    assert ref.examples(cases, {"status": "no_clear", "best": "hold"}).is_empty()


def test_avoidance_line():
    pool = pl.DataFrame({"contact": [False, False, False, True], "wp_delta": [0.02, 0.0, 0.04, -0.3],
                         "survived": [True, True, False, False]})
    a = ref.avoidance(pool)
    assert a["n"] == 4 and a["n_avoided"] == 3 and a["share"] == 0.75
    assert a["wp_delta"] == pytest.approx(0.02) and a["survived"] == pytest.approx(2 / 3)
    assert a["wp_delta_contact"] == pytest.approx(-0.3) and a["survived_contact"] == 0.0
    empty = ref.avoidance(pool.clear())
    assert empty["n"] == 0 and empty["share"] is None and empty["wp_delta"] is None
    assert ref.avoidance(pool.filter(pl.col("contact")))["survived"] is None


def test_suggest_not_enough():
    assert ref.suggest(_cases({"hold": [0.1] * (REF_MIN_CASES - 1)}), "hold")["status"] == "not_enough"


def test_suggest_clear_and_unclear():
    rng = np.random.default_rng(1)
    good = list(0.10 + rng.normal(0, 0.02, 10))
    bad = list(-0.15 + rng.normal(0, 0.02, 10))
    s = ref.suggest(_cases({"hold": good, "solo_peek": bad}), "solo_peek")
    assert s["status"] == "suggest" and s["best"] == "hold" and s["against"] == "own" and s["diff_ci"][0] > 0
    # own choice is the best one
    assert ref.suggest(_cases({"hold": good, "solo_peek": bad}), "hold")["status"] == "no_clear"
    # noisy, overlapping groups
    noisy = list(rng.normal(0, 0.3, 10))
    s = ref.suggest(_cases({"hold": noisy, "solo_peek": list(rng.normal(-0.02, 0.3, 10))}), "solo_peek")
    assert s["status"] == "no_clear"


def test_suggest_against_others_when_own_choice_is_rare():
    rng = np.random.default_rng(2)
    spec = {"hold": list(0.1 + rng.normal(0, 0.02, 12)), "fall_back": list(-0.1 + rng.normal(0, 0.02, 8)),
            "solo_peek": [-0.3] * (REF_MIN_PER_CHOICE - 1)}
    s = ref.suggest(_cases(spec), "solo_peek")
    assert s["against"] == "others" and s["best"] == "hold" and s["status"] == "suggest"


# --- Hindsight -----------------------------------------------------------------------------------

def test_hindsight_unknown_enemies_and_killer():
    # E1 was spotted by P1's team at tick 8 (in memory at t0 = 40); E2 never, standing 500 u from P1's contact spot
    plan = {E1: lambda t: {"spotted_mask": _bit(P2)} if t == 8 else {},
            E2: lambda t: {"x": 500.0, "y": 0.0}}
    tr = _track(plan)
    h = ref.hindsight(tr, P1, 40, 60, killer=E2)
    assert h["enemies_alive"] == 2 and h["unknown_enemies"] == 1 and h["unknown_near"] == 1
    assert h["killer_known"] is False and h["killer_last_seen_s"] is None
    h = ref.hindsight(tr, P1, 40, 60, killer=E1)
    assert h["killer_known"] is True and h["killer_last_seen_s"] == pytest.approx(2.0)

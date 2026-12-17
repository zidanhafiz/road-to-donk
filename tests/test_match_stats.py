"""match_stats.count_tables on a tiny hand-made match, where every counter can be worked out by hand.

Players: me (1) and a mate (2) on CT (team 3); enemies 11 and 12 on T (team 2). 100 ticks a second.
  Round 1 (CT win): I kill 11 (opening, headshot); 12 kills my mate; I am alone vs 12 (1v1) and kill
                    12 (headshot, a trade 1000 ms after my mate died; I had seen 12 at tick 250).
  Round 2 (T win):  11 kills me (opening lost, I am traded); my mate kills 11 with my flash assist.
  Round 3 (T win):  11 kills me holding a smoke (not traded); I threw a smoke earlier.
"""

import polars as pl
import pytest

from road_to_donk import match_stats as ms

ME, MATE, E1, E2 = 1, 2, 11, 12
CT, T = "counter-terrorist", "terrorist"


def _df(rows, schema):
    return pl.DataFrame(rows, schema=schema, orient="row")


@pytest.fixture
def match():
    rounds = _df([(1, 0, 10, 1000, 1100, 3, False), (2, 2000, 2010, 3000, 3100, 2, False),
                  (3, 4000, 4010, 5000, 5100, 2, False)],
                 {"round_num": pl.Int64, "start_tick": pl.Int64, "freeze_end_tick": pl.Int64, "end_tick": pl.Int64,
                  "official_end_tick": pl.Int64, "winner": pl.Int64, "is_knife_round": pl.Boolean})
    economy = _df([(r, sid, tn) for r in (1, 2, 3) for sid, tn in ((ME, 3), (MATE, 3), (E1, 2), (E2, 2))],
                  {"round_num": pl.Int64, "steamid": pl.Int64, "team_num": pl.Int64})
    kills = _df([
        # tick, attacker, side, victim, side, assister, side, headshot, assist_flash, is_trade, victim_traded, traded_death_tick
        (100, ME, CT, E1, T, MATE, CT, True, False, False, False, None),
        (200, E2, T, MATE, CT, None, None, False, False, False, True, None),
        (300, ME, CT, E2, T, None, None, True, False, True, False, 200),
        (2100, E1, T, ME, CT, None, None, False, False, False, True, None),
        (2150, MATE, CT, E1, T, ME, CT, False, True, True, False, 2100),
        (4100, E1, T, ME, CT, None, None, False, False, False, False, None),
    ], {"tick": pl.Int64, "attacker_steamid": pl.Int64, "attacker_side": pl.String, "victim_steamid": pl.Int64,
        "victim_side": pl.String, "assister_steamid": pl.Int64, "assister_side": pl.String, "headshot": pl.Boolean,
        "assist_flash": pl.Boolean, "is_trade": pl.Boolean, "victim_traded": pl.Boolean, "traded_death_tick": pl.Int64})
    damages = _df([
        (30, ME, CT, MATE, CT, "ak47", "chest", 100, 90),  # team damage: not damage, not a hit
        (100, ME, CT, E1, T, "ak47", "head", 100, 0),
        (290, ME, CT, E2, T, "ak47", "chest", 100, 70),
        (300, ME, CT, E2, T, "ak47", "head", 70, 0),
        (2050, ME, CT, E2, T, "hegrenade", "generic", 100, 60),
    ], {"tick": pl.Int64, "attacker_steamid": pl.Int64, "attacker_side": pl.String, "victim_steamid": pl.Int64,
        "victim_side": pl.String, "weapon": pl.String, "hitgroup_name": pl.String, "health_pre": pl.Int64,
        "health_post": pl.Int64})
    # gaps: 30 first of the round, 100 (700 ms), 150 (500 ms), 160 (100 ms: spray), 290 (1300 ms), 300 (spray)
    shots = _df([(x, ME, "weapon_ak47") for x in (30, 100, 150, 160, 290, 300)] + [(2040, ME, "weapon_hegrenade")],
                {"tick": pl.Int64, "steamid": pl.Int64, "weapon": pl.String})
    blinds = _df([(50, ME, CT, E1, T, 2.0), (50, ME, CT, E2, T, 0.5), (50, ME, CT, MATE, CT, 1.5)],
                 {"tick": pl.Int64, "attacker_steamid": pl.Int64, "attacker_side": pl.String, "victim_steamid": pl.Int64,
                  "victim_side": pl.String, "duration": pl.Float64})
    smokes = _df([(4060, 4500, ME)], {"start_tick": pl.Int64, "end_tick": pl.Int64, "thrower_steamid": pl.Int64})
    ticks = _df([
        # tick, health, round, he, flash, smoke, fire
        (0, 100, 1, 0, 1, 0, 0), (50, 100, 1, 0, 0, 0, 0),  # a flash thrown
        (2000, 100, 2, 1, 0, 0, 0), (2040, 100, 2, 0, 0, 0, 0), (2099, 100, 2, 0, 0, 0, 0), (2100, 0, 2, 0, 0, 0, 0),
        (4000, 100, 3, 0, 0, 2, 0), (4060, 100, 3, 0, 0, 1, 0), (4099, 100, 3, 0, 0, 1, 0), (4100, 0, 3, 0, 0, 0, 0),
    ], {"tick": pl.Int64, "health": pl.Int64, "round_num": pl.Int64, "util_he": pl.Int8, "util_flash": pl.Int8,
        "util_smoke": pl.Int8, "util_fire": pl.Int8})
    pairs = _df([(250, E2, True), (240, E1, False)], {"tick": pl.Int64, "enemy": pl.Int64, "ray_vis": pl.Boolean})
    t = {"rounds": rounds, "economy": economy, "kills": kills, "damages": damages, "shots": shots, "blinds": blinds,
         "smokes": smokes}
    return t, ticks, pairs


def test_general(match):
    t, ticks, pairs = match
    c = ms.count_tables(t, ME, 100.0, ticks, pairs)
    assert (c["rounds"], c["kills"], c["deaths"], c["assists"], c["hs_kills"]) == (3, 2, 2, 1, 2)
    assert c["damage"] == 100 + 30 + 70 + 40  # health damage to enemies; team damage left out
    assert (c["kast_rounds"], c["multikill_rounds"], c["survived_rounds"]) == (2, 1, 1)
    assert (c["open_att"], c["open_won"]) == (3, 1)


def test_aim_hits_and_sprays(match):
    t, ticks, pairs = match
    c = ms.count_tables(t, ME, 100.0, ticks, pairs)
    assert (c["shots"], c["hits"], c["head_hits"]) == (6, 3, 2)  # the grenade is not a gun shot
    assert (c["first_shots"], c["first_hits"], c["spray_shots"], c["spray_hits"]) == (4, 2, 2, 1)


def test_utility(match):
    t, ticks, pairs = match
    c = ms.count_tables(t, ME, 100.0, ticks, pairs)
    assert (c["flashes"], c["he_thrown"], c["fire_thrown"], c["smokes"]) == (1, 1, 0, 1)
    assert (c["enemies_flashed"], c["enemy_blind_s"], c["team_flashed"]) == (1, 2.0, 1)  # 0.5 s is too short
    assert (c["flash_assists"], c["util_damage"], c["util_at_death"]) == (1, 40, 1)


def test_trades_and_clutches(match):
    t, ticks, pairs = match
    c = ms.count_tables(t, ME, 100.0, ticks, pairs)
    assert (c["trade_kills"], c["trade_ms"], c["deaths_traded"]) == (1, [1000], 1)
    assert (c["trade_chances"], c["trade_chances_won"]) == (1, 1)
    assert (c["clutch_1_att"], c["clutch_1_won"], c["clutch_kills"], c["clutch_saved"]) == (1, 1, 1, 0)
    assert c["clutch_2_att"] == c["clutch_3p_att"] == 0
    assert ms.count_tables(t, ME, 100.0, ticks, None)["trade_chances"] is None  # no ray-cast: unknown


def test_pool_and_rates(match):
    t, ticks, pairs = match
    c = ms.count_tables(t, ME, 100.0, ticks, pairs)
    p = ms.pool([c, ms.count_tables(t, ME, 100.0, ticks, None)])
    assert p["kills"] == 4 and p["trade_ms"] == [1000, 1000]
    assert (p["trade_chances"], p["trade_chances_won"]) == (1, 1)  # summed over the demos that know it
    r = ms.rates(c)
    assert (r["adr"], r["kast_pct"], r["kd"], r["acc_pct"], r["head_acc_pct"]) == (80.0, 66.7, 1.0, 50.0, 66.7)
    assert (r["clutch_att"], r["clutch_won"], r["clutch_pct"], r["trade_ms"]) == (1, 1, 100.0, 1000.0)
    empty = ms.rates({})
    assert empty["adr"] is None and empty["trade_chances"] is None and empty["clutch_att"] == 0

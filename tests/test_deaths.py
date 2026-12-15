"""Tag death review dari data sintetis (tanpa demo)."""

import polars as pl
import pytest

from road_to_donk.deaths import build_deaths

P, K, J, M = 1, 2, 3, 4  # pemain, pembunuh 1, pembunuh 2, rekan setim
CT, T = "counter-terrorist", "terrorist"
U = pl.UInt64


@pytest.fixture
def deaths():
    rounds = pl.DataFrame({
        "round_num": [1, 2], "start_tick": [10, 2000], "freeze_end_tick": [100, 2100],
        "end_tick": [1500, 3500], "official_end_tick": [1700, 3700], "is_knife_round": [False, False],
    }, schema_overrides={"round_num": pl.Int32, "start_tick": pl.Int32, "freeze_end_tick": pl.Int32,
                         "end_tick": pl.Int32, "official_end_tick": pl.Int32})
    names = {P: "jkowi", K: "kay", J: "jay", M: "mate"}
    side = {P: CT, M: CT, K: T, J: T}
    rows = [
        (5, K, P, "ak47"),  # warmup (sebelum ronde 1): diabaikan
        (500, K, P, "ak47"),  # mati 1
        (600, M, K, "m4a1"),  # rekan membalas dalam 5 detik -> traded
        (2500, J, P, "ak47"),  # mati 2
    ]
    kills = pl.DataFrame(
        [{"tick": t, "attacker_steamid": a, "attacker_name": names[a], "attacker_side": side[a],
          "victim_steamid": v, "victim_name": names[v], "victim_side": side[v], "weapon": w, "headshot": False}
         for t, a, v, w in rows],
        schema_overrides={"attacker_steamid": U, "victim_steamid": U, "tick": pl.Int32},
    )
    ticks = pl.DataFrame(
        [{"tick": t, "steamid": P, "vx": vx, "vy": 0.0, "team_num": 3, "health": 100}
         for t, vx in [(480, 150.0), (499, 0.0), (2499, 0.0)]]
        + [{"tick": t, "steamid": M, "vx": 0.0, "vy": 0.0, "team_num": 3, "health": 100} for t in (499, 2499)],
        schema_overrides={"steamid": U},
    )
    shots = pl.DataFrame({"tick": [480], "steamid": [P], "weapon": ["weapon_ak47"]}, schema_overrides={"steamid": U})
    blinds = pl.DataFrame(
        {"tick": [450], "attacker_steamid": [J], "attacker_side": [T], "victim_steamid": [P],
         "victim_side": [CT], "duration": [1.0]},
        schema_overrides={"attacker_steamid": U, "victim_steamid": U},
    )
    eng = pl.DataFrame(
        {"death_tick": [500], "opponent_steamid": [K], "engagement_id": ["e1"], "first_seen_tick": [400],
         "appear_type": ["crosshair"], "engaged": [True]},
        schema_overrides={"opponent_steamid": U},
    )
    seen = [(t, 1, K) for t in range(450, 501)] + [(t, 1, J) for t in range(470, 501)] \
        + [(t, 2, J) for t in range(2400, 2501)]
    seen_by = pl.DataFrame(seen, schema={"tick": pl.Int64, "round_num": pl.Int32, "viewer": U}, orient="row")
    return build_deaths(player_steamid=P, kills=kills, ticks=ticks, shots=shots, blinds=blinds, rounds=rounds,
                        eng=eng, seen_by=seen_by, tick_rate=64.0)


def _row(d, tick):
    return d.filter(pl.col("death_tick") == tick).row(0, named=True)


def test_warmup_death_ignored(deaths):
    assert deaths["death_tick"].to_list() == [500, 2500]


def test_death_with_four_tags(deaths):
    r = _row(deaths, 500)
    assert r["round_num"] == 1 and r["side"] == "CT" and r["kill_type"] == "enemy"
    assert r["lost_first_sight"]  # pemain lihat di 400, pembunuh di 450
    assert r["killer_first_seen_tick"] == 450
    assert r["moving_shot"]  # ak47 di 150 u/s > 0.34 * 215
    assert r["flashed"] and r["flashed_by"] == "enemy"
    assert r["crossfire"] and r["crossfire_viewers"] == 2
    assert not r["seen_from_edge"]
    assert not r["not_traded"] and r["traded_tick"] == 600
    assert set(r["tags"]) == {"lost_first_sight", "moving_shot", "flashed", "crossfire"}
    assert r["priority"] == 3 + 3 + 1 + 1
    assert r["goto_tick"] == 180  # 500 - 5 detik, tapi tidak sebelum freeze end (100)


def test_death_never_seen_not_traded(deaths):
    r = _row(deaths, 2500)
    assert r["seen_from_edge"]  # tidak ada engagement dengan pembunuh
    assert r["not_traded"] and r["teammates_alive"] == 1
    assert not r["moving_shot"] and not r["flashed"] and not r["crossfire"] and not r["lost_first_sight"]
    assert r["priority"] == 2 + 1
    assert r["time_in_round_s"] == pytest.approx((2500 - 2100) / 64)

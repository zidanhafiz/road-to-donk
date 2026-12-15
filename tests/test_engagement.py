"""Pembentukan engagement dari data visibility sintetis (tanpa demo)."""

import polars as pl
import pytest

from road_to_donk.engagement import build_engagements, label
from road_to_donk.metrics import engagement_metrics

T_SID, A_SID, B_SID = 1, 2, 3
TR = 64.0


def _rows(enemy, ticks, pos, spotted_from=None, round_num=1):
    return [
        dict(
            tick=t, round_num=round_num, t_team=3, tx=0.0, ty=0.0, tz=0.0, t_view=64.0,
            pitch=0.0, yaw=0.0, t_vx=10.0, t_vy=0.0, t_vz=0.0, t_scoped=False, t_flash=0.0,
            enemy=enemy, e_team=2, ex=pos[0], ey=pos[1], ez=pos[2], e_view=64.0, e_vx=0.0, e_vy=0.0,
            spotted=spotted_from is not None and t >= spotted_from,
            los=True, in_fov=True, ray_vis=True, dist=1000.0,
        )
        for t in ticks
    ]


@pytest.fixture
def eng():
    # A tepat di depan crosshair: terlihat tick 100-110, lalu lagi 200-205 (jeda 90 > 64 tick)
    # B di samping (90 deg): terlihat 150-160, flag spotted menyala lebih dulu di tick 140
    rows = (
        _rows(A_SID, range(100, 111), (1000, 0, 0))
        + _rows(A_SID, range(200, 206), (1000, 0, 0))
        + _rows(B_SID, range(150, 161), (0, 1000, 0), spotted_from=150)
    )
    pairs = pl.DataFrame(rows).with_columns(pl.col("enemy").cast(pl.UInt64))
    # flag spotted B tanpa ray_vis di tick 140-149 (B belum terlihat)
    pre_spot = pl.DataFrame(_rows(B_SID, range(140, 150), (0, 1000, 0), spotted_from=140)).with_columns(
        pl.col("enemy").cast(pl.UInt64), pl.lit(False).alias("ray_vis"), pl.lit(False).alias("in_fov")
    )
    # flag spotted A tanpa ray_vis di tick 150-170: masih jendela A seg 1 (110 + 64 = 174)
    a_spot = pl.DataFrame(_rows(A_SID, range(150, 171), (1000, 0, 0), spotted_from=150)).with_columns(
        pl.col("enemy").cast(pl.UInt64), pl.lit(False).alias("ray_vis"), pl.lit(False).alias("in_fov")
    )
    pairs = pl.concat([pairs, pre_spot, a_spot])
    u = pl.UInt64
    kills = pl.DataFrame(
        {"tick": [105, 158], "attacker_steamid": [T_SID, B_SID], "victim_steamid": [A_SID, T_SID]},
        schema_overrides={"attacker_steamid": u, "victim_steamid": u},
    )
    damages = pl.DataFrame(
        {"tick": [104, 157], "attacker_steamid": [T_SID, B_SID], "victim_steamid": [A_SID, T_SID],
         "weapon": ["ak47", "ak47"]},
        schema_overrides={"attacker_steamid": u, "victim_steamid": u},
    )
    shots = pl.DataFrame(
        {"tick": [103, 104, 50], "steamid": [T_SID, T_SID, T_SID],
         "weapon": ["weapon_ak47", "weapon_ak47", "weapon_ak47"]},
        schema_overrides={"steamid": u},
    )
    seen_by = pl.DataFrame(schema={"tick": pl.Int64, "round_num": pl.Int64, "viewer": pl.UInt64})
    e = build_engagements(pairs, kills, damages, shots, seen_by=seen_by, target_steamid=T_SID, tick_rate=TR)
    return label(e, demo_id="d1", source="faceit", map_name="de_mirage", player="jkowi",
                 player_steamid=T_SID, roster={A_SID: "alice", B_SID: "bob"})


def _get(eng, enemy, seg):
    return eng.filter((pl.col("opponent_steamid") == enemy) & (pl.col("seg") == seg)).row(0, named=True)


def test_gap_splits_engagements(eng):
    assert eng.height == 3
    assert eng.filter(pl.col("opponent_steamid") == A_SID)["seg"].sort().to_list() == [1, 2]
    assert eng["engagement_id"].n_unique() == 3


def test_first_seen_and_outcome(eng):
    a1 = _get(eng, A_SID, 1)
    assert a1["first_seen_tick"] == 100 and a1["end_tick"] == 110
    assert a1["outcome"] == "win" and a1["kill_tick"] == 105
    assert a1["engaged"] and a1["shots"] == 2 and a1["first_shot_tick"] == 103
    assert a1["appear_type"] == "crosshair" and a1["side"] == "CT"
    assert a1["opponent"] == "alice"

    a2 = _get(eng, A_SID, 2)
    assert a2["outcome"] == "none" and not a2["engaged"]
    # spotted di 150-170 milik jendela seg 1, tidak bocor ke lookback seg 2 (start 200 - 64 = 136)
    assert a1["first_spot_tick"] == 150
    assert a2["first_spot_tick"] is None

    b = _get(eng, B_SID, 1)
    assert b["appear_type"] == "edge"
    assert b["outcome"] == "loss" and b["death_tick"] == 158
    assert b["first_dmg_taken_tick"] == 157
    assert b["first_spot_tick"] == 140  # spotted sebelum ray-cast tetap tercatat
    assert not b["engaged"]  # tembakan 103/104 diatribusikan ke A, bukan B


def test_metrics_same_n_and_values(eng):
    m = engagement_metrics(eng, TR)
    assert m.height == eng.height
    j = eng.join(m, on="engagement_id")
    a1 = j.filter((pl.col("opponent_steamid") == A_SID) & (pl.col("seg") == 1)).row(0, named=True)
    assert a1["ttd_ms"] == pytest.approx(4 * 1000 / 64)
    assert a1["tts_ms"] == pytest.approx(3 * 1000 / 64)
    assert a1["crosshair_err_deg"] == pytest.approx(0, abs=1e-6)
    assert a1["accurate_speed"]  # 10 u/s dengan AK
    b = j.filter(pl.col("opponent_steamid") == B_SID).row(0, named=True)
    assert b["crosshair_err_deg"] is None  # edge tidak masuk crosshair error resmi
    assert b["xh_err_deg"] == pytest.approx(90)
    assert b["spot_minus_seen_ms"] == pytest.approx(-10 * 1000 / 64)

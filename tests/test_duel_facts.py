"""Duel facts (Phase 7 G4) from synthetic visibility data: peek_type, saw_first, prefire, wallbang."""

import polars as pl
import pytest

from road_to_donk.engagement import build_engagements

T_SID, A_SID, B_SID, C_SID, D_SID, X_SID = 1, 2, 3, 4, 5, 6
TR = 64.0  # gap = 64 ticks, peek window = 32 ticks, prefire window = 32 ticks
U = pl.UInt64


def _rows(enemy, ticks, pos, *, round_num, vis_from, t_v=0.0, e_v=0.0, yaw=0.0):
    """Pairs rows: T at the origin looking along yaw; E at pos, ray_vis from tick vis_from."""
    return [
        dict(
            tick=t, round_num=round_num, t_team=3, tx=0.0, ty=0.0, tz=0.0, t_view=64.0,
            pitch=0.0, yaw=yaw, t_vx=t_v, t_vy=0.0, t_vz=0.0, t_scoped=False, t_flash=0.0,
            enemy=enemy, e_team=2, ex=pos[0], ey=pos[1], ez=pos[2], e_view=64.0, e_vx=0.0, e_vy=e_v,
            spotted=False, los=t >= vis_from, in_fov=True, ray_vis=t >= vis_from, dist=1000.0,
        )
        for t in ticks
    ]


@pytest.fixture
def eng():
    rows = (
        # round 1, A: T runs (200 u/s) into a still A -> peek; A sees T 10 ticks later
        _rows(A_SID, range(60, 121), (1000, 0, 0), round_num=1, vis_from=100, t_v=200.0)
        # X (round 1) is visible at tick 94 only: the shot at 95 is attributed to X, not a prefire at A
        + _rows(X_SID, range(94, 95), (1000, 30, 0), round_num=1, vis_from=94, t_v=200.0)
        # round 2, B: T still, B runs into T's view from the side -> hold; B saw T first (180 < 200)
        + _rows(B_SID, range(150, 221), (0, 1000, 0), round_num=2, vis_from=200, e_v=250.0)
        # round 3, C: nobody moves; C never sees T
        + _rows(C_SID, range(250, 321), (1000, 0, 0), round_num=3, vis_from=300, t_v=20.0, e_v=30.0)
        # round 4, D: both move; D sees T on the same tick
        + _rows(D_SID, range(350, 421), (1000, 0, 0), round_num=4, vis_from=400, t_v=150.0, e_v=150.0)
    )
    pairs = pl.DataFrame(rows).with_columns(pl.col("enemy").cast(U))
    seen_by = pl.DataFrame(
        {"tick": [*range(110, 121), *range(180, 221), *range(400, 421)],
         "round_num": [1] * 11 + [2] * 41 + [4] * 21,
         "viewer": [A_SID] * 11 + [B_SID] * 41 + [D_SID] * 21},
        schema_overrides={"viewer": U},
    )
    kills = pl.DataFrame(schema={"tick": pl.Int64, "attacker_steamid": U, "victim_steamid": U})
    damages = pl.DataFrame(
        {"tick": [195, 290, 310], "attacker_steamid": [T_SID] * 3, "victim_steamid": [B_SID, C_SID, C_SID],
         "weapon": ["ak47", "hegrenade", "ak47"]},
        schema_overrides={"attacker_steamid": U, "victim_steamid": U},
    )
    shots = pl.DataFrame(
        # 50: too early for A; 90: prefire at A; 95: attributed to X; 190: aimed away from B; 395: prefire at D
        {"tick": [50, 90, 95, 190, 395], "steamid": [T_SID] * 5, "weapon": ["weapon_ak47"] * 5},
        schema_overrides={"steamid": U},
    )
    return build_engagements(pairs, kills, damages, shots, seen_by=seen_by, target_steamid=T_SID, tick_rate=TR)


def _get(eng, enemy):
    return eng.filter(pl.col("enemy") == enemy).row(0, named=True)


def test_peek_type(eng):
    assert _get(eng, A_SID)["peek_type"] == "peek"
    assert _get(eng, A_SID)["t_speed_peek"] == pytest.approx(200)
    assert _get(eng, A_SID)["e_speed_peek"] == pytest.approx(0)
    assert _get(eng, B_SID)["peek_type"] == "hold"
    assert _get(eng, C_SID)["peek_type"] == "both_still"  # 20 and 30 u/s are below HOLD_MAX_SPEED
    assert _get(eng, D_SID)["peek_type"] == "both_moving"


def test_saw_first(eng):
    a, b, c, d = (_get(eng, s) for s in (A_SID, B_SID, C_SID, D_SID))
    assert a["saw_first"] and a["enemy_first_seen_tick"] == 110 and a["saw_first_ticks"] == 10
    assert not b["saw_first"] and b["enemy_first_seen_tick"] == 180 and b["saw_first_ticks"] == -20
    # enemy never saw the player: saw_first, no tick difference
    assert c["saw_first"] and c["enemy_first_seen_tick"] is None and c["saw_first_ticks"] is None
    # same tick is not "first"
    assert not d["saw_first"] and d["saw_first_ticks"] == 0


def test_prefire(eng):
    a = _get(eng, A_SID)
    assert a["prefire"] and a["prefire_shots"] == 1  # 90 only: 50 is outside, 95 belongs to X
    assert not _get(eng, B_SID)["prefire"]  # shot at 190 aimed 90 deg away from B
    assert not _get(eng, C_SID)["prefire"] and _get(eng, C_SID)["prefire_shots"] == 0
    assert _get(eng, D_SID)["prefire"]
    assert _get(eng, X_SID)["shots"] == 1  # the excluded shot is X's attributed shot


def test_wallbang_before_seen(eng):
    assert _get(eng, B_SID)["wallbang_before_seen"]  # AK damage at 195, B first seen at 200
    # utility damage before seen does not count; AK damage at 310 is after first_seen
    assert not _get(eng, C_SID)["wallbang_before_seen"]
    assert not _get(eng, A_SID)["wallbang_before_seen"]


def test_benchmark_per_peek_type():
    from road_to_donk import benchmark as bm

    A = pl.DataFrame({
        "group": ["jkowi"] * 4 + ["donk pro"] * 2,
        "engaged": [True, True, True, False, True, True],
        "peek_type": ["peek", "peek", "hold", "hold", "hold", None],
        "outcome": ["win", "loss", "win", "none", "loss", "win"],
        "saw_first": [True, False, True, True, False, True],
        "enemy_first_seen_tick": [None, 5, 9, None, 1, 2],
        "saw_first_ticks": [None, 0, 3, None, -2, 1],
        "prefire": [True, False, False, False, False, False],
        "wallbang_before_seen": [False, False, False, False, True, False],
    })
    t = bm.peek_types(A)
    assert t.select("group", "peek_type").rows() == [("jkowi", "peek"), ("jkowi", "hold"), ("donk pro", "hold")]
    j = t.row(0, named=True)
    assert j["engaged"] == 2 and j["pct_duel_win"] == 50 and j["pct_of_engaged"] == 67
    f = bm.duel_facts(A).row(0, named=True)
    assert f["group"] == "jkowi" and f["engaged"] == 3
    assert f["pct_saw_first"] == 67 and f["pct_win_saw_first"] == 100
    assert f["pct_same_tick"] == 33 and f["pct_win_same_tick"] == 0 and f["pct_enemy_first"] == 0
    assert f["pct_enemy_never_saw"] == 33 and f["pct_prefire"] == 33

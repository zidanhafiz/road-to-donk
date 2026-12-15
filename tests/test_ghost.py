import numpy as np
import polars as pl

from road_to_donk import ghost
from road_to_donk.config import (
    GHOST_EQUIP_SCALE, GHOST_UTIL_SCALE, GHOST_PISTOL_PENALTY, GHOST_POS_SCALE, GHOST_TIME_SCALE,
    GHOST_WEAPON_PENALTY,
)


def _ctx(eid, map_name="mirage", side="CT", p=(0, 0, 0), e=(500, 0, 0), t=30.0, mates=5, enemies=5, w="rifle",
         equip=4500.0, bomb=0, util=(0, 1, 1, 1)):
    return {"engagement_id": eid, "map": map_name, "side": side, "px": p[0], "py": p[1], "pz": p[2],
            "ex": e[0], "ey": e[1], "ez": e[2], "round_time": t, "mates_alive": mates,
            "enemies_alive": enemies, "weapon_class": w, "team_equip": equip, "bomb_planted": bomb,
            "util_he": util[0], "util_flash": util[1], "util_smoke": util[2], "util_fire": util[3]}


def test_weapon_penalty():
    a = np.array(["rifle", "pistol", "smg"])
    b = np.array(["rifle", "pistol", "sniper"])
    p = ghost.weapon_penalty(a, b)
    assert p[0, 0] == 0 and p[1, 1] == 0
    assert p[0, 1] == GHOST_PISTOL_PENALTY  # rifle vs pistol
    assert p[2, 2] == GHOST_WEAPON_PENALTY  # smg vs sniper
    assert p[1, 2] == GHOST_PISTOL_PENALTY


def test_distance_scales():
    q = pl.DataFrame([_ctx("q")])
    c = pl.DataFrame([_ctx("pos", p=(GHOST_POS_SCALE, 0, 0)), _ctx("time", t=30 + GHOST_TIME_SCALE)])
    d = ghost.distances(ghost._matrix(q), q["weapon_class"].to_numpy(), ghost._matrix(c), c["weapon_class"].to_numpy())
    assert np.allclose(d, [[1.0, 1.0]])


def test_z_weighted():
    q = pl.DataFrame([_ctx("q")])
    c = pl.DataFrame([_ctx("up", p=(0, 0, 150)), _ctx("side", p=(250, 0, 0))])
    d = ghost.distances(ghost._matrix(q), q["weapon_class"].to_numpy(), ghost._matrix(c), c["weapon_class"].to_numpy())
    assert d[0, 0] > d[0, 1]  # 150 unit naik (beda lantai) lebih jauh dari 250 unit ke samping


def test_nearest_same_map_and_side_only():
    q = pl.DataFrame([_ctx("q", map_name="nuke", side="T")])
    c = pl.DataFrame([
        _ctx("same_spot_other_map", map_name="mirage", side="T"),
        _ctx("same_spot_other_side", map_name="nuke", side="CT"),
        _ctx("far", map_name="nuke", side="T", p=(2000, 0, 0)),
        _ctx("near", map_name="nuke", side="T", p=(50, 0, 0)),
    ])
    nn = ghost.nearest(q, c, k=5)
    assert nn["ghost_id"].to_list() == ["near", "far"]
    assert nn["rank"].to_list() == [1, 2]


def test_economy_term():
    q = pl.DataFrame([_ctx("q")])
    c = pl.DataFrame([_ctx("eco", equip=4500.0 - GHOST_EQUIP_SCALE)])
    d = ghost.distances(ghost._matrix(q), q["weapon_class"].to_numpy(), ghost._matrix(c), c["weapon_class"].to_numpy())
    assert np.allclose(d, [[1.0]])


def test_bomb_state_is_a_filter():
    q = pl.DataFrame([_ctx("q", bomb=1)])
    c = pl.DataFrame([_ctx("same_spot_pre_plant", bomb=0), _ctx("far_post_plant", bomb=1, p=(1500, 0, 0))])
    assert ghost.nearest(q, c, k=5)["ghost_id"].to_list() == ["far_post_plant"]


def test_utility_term():
    q = pl.DataFrame([_ctx("q", util=(1, 2, 1, 1))])
    c = pl.DataFrame([_ctx("no_smoke", util=(1, 2, 0, 1)), _ctx("dry", util=(0, 0, 0, 0))])
    d = ghost.distances(ghost._matrix(q), q["weapon_class"].to_numpy(), ghost._matrix(c), c["weapon_class"].to_numpy())
    assert np.allclose(d, [[1 / GHOST_UTIL_SCALE, np.sqrt(7) / GHOST_UTIL_SCALE]])


def test_fmt_util():
    assert ghost.fmt_util({"util_he": 1, "util_flash": 2, "util_smoke": 1, "util_fire": 0}) == "util S F2 H"
    assert ghost.fmt_util({"ghost_util_he": 0, "ghost_util_flash": 0, "ghost_util_smoke": 0, "ghost_util_fire": 0}, "ghost_") == "tanpa util"

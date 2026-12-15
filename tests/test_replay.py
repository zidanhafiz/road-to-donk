import polars as pl

from road_to_donk.replay import _px, ghost_to_replay_tick

MAP = {"pos_x": -3230.0, "pos_y": 1713.0, "scale": 5.0, "lower_max": None}
NUKE = {"pos_x": -3453.0, "pos_y": 2887.0, "scale": 7.0, "lower_max": -495.0}


def test_world_to_radar_pixels():
    df = _px(pl.DataFrame({"x": [-3230.0, -2730.0], "y": [1713.0, 1213.0], "z": [0.0, 0.0]}), MAP)
    assert df["px"].to_list() == [0.0, 100.0]
    assert df["py"].to_list() == [0.0, 100.0]  # y dunia turun -> piksel ke bawah
    assert df["lvl"].to_list() == [0, 0]


def test_lower_level_split():
    df = _px(pl.DataFrame({"x": [0.0, 0.0], "y": [0.0, 0.0], "z": [-400.0, -600.0]}), NUKE)
    assert df["lvl"].to_list() == [0, 1]


def test_ghost_time_alignment():
    # first-seen ghost jatuh tepat di first-seen pemain
    assert ghost_to_replay_tick(5000, 5000, 12852, 64, 64) == 12852
    # 1 detik setelah first-seen di demo ghost = 1 detik setelah first-seen di replay
    assert ghost_to_replay_tick(5064, 5000, 12852, 64, 64) == 12916
    # tick rate berbeda: 128 tick ghost = 1 detik = 64 tick replay
    assert ghost_to_replay_tick(5128, 5000, 12852, 64, 128) == 12916


def _fog_ticks():
    """Ticks 0..19 of a round: target (CT, slot 0), a teammate (CT, slot 1), enemies A, B, C (T, slots 2-4).

    A: on the team radar via the teammate at ticks 2-5, seen by the target at tick 13.
    B: on the radar via the target's own bit at tick 9, dead from tick 14.
    C: only an enemy's bit in its mask (slot 3 = B), never known to the CT team.
    """
    rows = []
    for t in range(20):
        rows.append((t, 1, 3, 100, 0.0, 0.0, 0.0, 0))
        rows.append((t, 2, 3, 100, 0.0, 0.0, 0.0, 0))
        rows.append((t, 10, 2, 100, 10.0 * t, 0.0, 0.0, (1 << 1) if 2 <= t <= 5 else 0))
        rows.append((t, 11, 2, 0 if t >= 14 else 100, 0.0, 0.0, 0.0, (1 << 0) if t == 9 else 0))
        rows.append((t, 12, 2, 100, 0.0, 0.0, 0.0, 1 << 3))
    return pl.DataFrame(rows, schema={"tick": pl.Int64, "steamid": pl.UInt64, "team_num": pl.Int64, "health": pl.Int64,
                                      "x": pl.Float64, "y": pl.Float64, "z": pl.Float64, "spotted_mask": pl.UInt64},
                        orient="row")


def test_fog_states_and_last_known_position():
    from road_to_donk.replay import build_fog

    seen = pl.DataFrame({"tick": [13], "enemy": [10]}, schema={"tick": pl.Int64, "enemy": pl.UInt64})
    slots = {1: 0, 2: 1, 10: 2, 11: 3, 12: 4}
    # tick rate 4: memory of 2 s = 8 ticks; frames every 4 ticks
    fog = build_fog(_fog_ticks(), seen, slots, 1, [0, 4, 8, 12, 16], MAP, 4.0, step=4, memory_s=2.0)
    assert fog["viewer"] == "1" and fog["memory_s"] == 2.0
    by = {e["sid"]: e for e in fog["enemies"]}
    assert set(by) == {"10", "11", "12"}  # enemies only, not the teammate
    # A: unknown, radar (ticks 2-4), radar (tick 5), memory (last known at tick 5, 7 ticks ago), seen
    assert by["10"]["states"] == "02213"
    assert by["10"]["memory"] == [[3, 656.0, 342.6, 0, 5]]  # x = 50 at tick 5
    # B: radar at frame 12 (tick 9 in its window), dead at frame 16
    assert by["11"]["states"] == "00020" and by["11"]["memory"] == []
    # C: a bit of its own team does not put it on the CT radar
    assert by["12"]["states"] == "00000"


def test_fog_memory_expires_and_needs_the_target():
    from road_to_donk.replay import build_fog

    none = pl.DataFrame(schema={"tick": pl.Int64, "enemy": pl.UInt64})
    slots = {1: 0, 2: 1, 10: 2, 11: 3, 12: 4}
    fog = build_fog(_fog_ticks(), none, slots, 1, [0, 4, 8, 12, 16], MAP, 4.0, step=4, memory_s=1.0)
    # memory of 4 ticks: the tick-5 contact is forgotten by frame 12
    assert next(e for e in fog["enemies"] if e["sid"] == "10")["states"] == "02200"
    assert build_fog(_fog_ticks(), none, slots, 99, [0, 4], MAP, 4.0) is None  # target not in the round

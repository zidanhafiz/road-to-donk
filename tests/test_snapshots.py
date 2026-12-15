"""Snapshots from synthetic ticks: 2v2, one round, tick rate 8 (one sample every 4 ticks at 2 Hz)."""

import polars as pl
import pytest

from road_to_donk import snapshots
from road_to_donk.config import MATE_NEAR_UNITS, RADAR_MEMORY_SECONDS, SNAPSHOT_HZ

RATE = 8.0
FREEZE, END = 100, 260
STEP = int(RATE / SNAPSHOT_HZ)
MEM = int(RADAR_MEMORY_SECONDS * RATE)
# steamid -> (team_num, spotted_mask bit)
BASE = 76561190000000000  # realistic steamids (small ids are bot pseudo ids)
CT1, CT2, T1, T2 = BASE + 11, BASE + 12, BASE + 21, BASE + 22
PLAYERS = {CT1: (3, 0), CT2: (3, 1), T1: (2, 2), T2: (2, 3)}
META = {"demo_id": "synthetic", "source": "pro", "map_name": "de_mirage", "tick_rate": RATE,
        "slots": {str(s): b for s, (_, b) in PLAYERS.items()}}


def _state(sid, t, plan):
    """Default state of player `sid` at tick t, overridden by plan[sid](t) -> dict."""
    team, _ = PLAYERS[sid]
    row = {"tick": t, "steamid": sid, "round_num": 1, "x": 0.0 if team == 3 else 3000.0, "y": 0.0, "z": 0.0,
           "vx": 0.0, "vy": 0.0, "health": 100, "team_num": team, "spotted_mask": 0,
           "util_he": 0, "util_flash": 1, "util_smoke": 0, "util_fire": 0}
    if sid == CT2:
        row["x"] = 5000.0  # far from CT1 unless a test moves it
    row.update(plan.get(sid, lambda t: {})(t))
    return row


def _build(plan=None, bomb_tick=None):
    plan = plan or {}
    rows = [_state(s, t, plan) for t in range(FREEZE, END + 1) for s in PLAYERS]
    ticks = pl.DataFrame(rows, schema_overrides={"steamid": pl.UInt64, "spotted_mask": pl.UInt64,
                                                 "round_num": pl.Int32})
    rounds = pl.DataFrame({"round_num": [1], "freeze_end_tick": [FREEZE], "end_tick": [END],
                           "is_knife_round": [False]}, schema_overrides={"round_num": pl.Int32})
    bomb = pl.DataFrame({"tick": [bomb_tick] if bomb_tick else [], "round_num": [1] if bomb_tick else []},
                        schema={"tick": pl.Int32, "round_num": pl.Int32})
    economy = pl.DataFrame({"round_num": [1] * 4, "steamid": list(PLAYERS),
                            "team_num": [PLAYERS[s][0] for s in PLAYERS], "equip_freeze": [4000, 5000, 1000, 2000]},
                           schema_overrides={"steamid": pl.UInt64, "round_num": pl.Int32})
    return snapshots.build_snapshots(ticks, rounds, bomb, economy, META)


def _row(df, sid, tick):
    r = df.filter((pl.col("steamid") == sid) & (pl.col("tick") == tick))
    assert r.height == 1, f"no single row for {sid} at {tick}"
    return r.row(0, named=True)


def _bit(sid):
    return 1 << PLAYERS[sid][1]


def test_sampling_clock_and_side():
    df = _build()
    ticks = sorted(df["tick"].unique())
    assert ticks == list(range(FREEZE, END + 1, STEP))
    assert df.height == len(ticks) * 4
    r = _row(df, CT1, FREEZE + 3 * STEP)
    assert r["clock"] == pytest.approx(3 / SNAPSHOT_HZ)
    assert r["side"] == "CT" and _row(df, T1, FREEZE)["side"] == "T"
    assert r["map"] == "mirage" and r["source"] == "pro" and r["demo_id"] == "synthetic"
    assert r["team_equip"] == pytest.approx(4500) and _row(df, T2, FREEZE)["team_equip"] == pytest.approx(1500)
    assert r["util_flash"] == 1


def test_alive_counts_and_dead_rows_dropped():
    death = FREEZE + 40
    df = _build({T2: lambda t: {"health": 0 if t >= death else 100}})
    assert df.filter((pl.col("steamid") == T2) & (pl.col("tick") >= death)).is_empty()
    before, after = _row(df, CT1, death - STEP), _row(df, CT1, death)
    assert (before["alive_own"], before["alive_enemy"]) == (2, 2)
    assert (after["alive_own"], after["alive_enemy"]) == (2, 1)
    assert _row(df, T1, death)["alive_own"] == 1


def test_radar_memory_window():
    seen_from, seen_to = FREEZE + 20, FREEZE + 23  # CT2 spots T1 on these ticks
    df = _build({T1: lambda t: {"spotted_mask": _bit(CT2) if seen_from <= t <= seen_to else 0}})
    assert _row(df, CT1, seen_from - STEP)["enemies_known"] == 0  # never before first spotted
    assert _row(df, CT1, seen_from)["enemies_known"] == 1  # teammate's spot counts for CT1
    last_in = seen_to + MEM - (seen_to + MEM - FREEZE) % STEP  # last sample inside the window
    assert _row(df, CT1, last_in)["enemies_known"] == 1
    assert _row(df, CT1, last_in + STEP)["enemies_known"] == 0
    assert _row(df, T2, seen_from)["enemies_known"] == 0  # T side knows nothing


def test_known_distance_uses_last_known_position():
    seen_to = FREEZE + 20
    # T1 stands at x=1000 while spotted by CT1, then walks to x=1800 unseen
    df = _build({T1: lambda t: {"x": 1000.0 if t <= seen_to else 1800.0,
                                "spotted_mask": _bit(CT1) if t <= seen_to else 0}})
    r = _row(df, CT1, seen_to + 2 * STEP)
    assert r["enemies_known"] == 1
    assert r["known_enemy_dist"] == pytest.approx(1000.0)  # not 1800 (hindsight)
    assert _row(df, CT1, FREEZE)["known_enemy_dist"] == pytest.approx(1000.0)


def test_dead_spotter_and_dead_enemy_do_not_count():
    death = FREEZE + 40
    df = _build({
        # CT2 dies; its bit stays set in T1's mask afterwards (stale flag)
        CT2: lambda t: {"health": 0 if t >= death else 100},
        T1: lambda t: {"spotted_mask": _bit(CT2) if t >= death else 0},
        # T2 is spotted by CT1 and then dies
        T2: lambda t: {"spotted_mask": _bit(CT1) if t < death else 0, "health": 0 if t >= death else 100},
    })
    assert _row(df, CT1, death - STEP)["enemies_known"] == 1  # T2
    assert _row(df, CT1, death + STEP)["enemies_known"] == 0  # T2 dead, CT2 dead spotter


def test_mates_near():
    near, far = FREEZE + 8, FREEZE + 16
    df = _build({CT2: lambda t: {"x": MATE_NEAR_UNITS - 1 if t < far else MATE_NEAR_UNITS + 1}})
    assert _row(df, CT1, near)["mates_near"] == 1 and _row(df, CT2, near)["mates_near"] == 1
    assert _row(df, CT1, far)["mates_near"] == 0
    assert _row(df, T1, near)["mates_near"] == 1  # T1 and T2 stand together by default


def test_since_contact():
    seen_to = FREEZE + 20
    # CT2 sees T1 (CT2's bit in T1's mask); T2 sees CT1 (T2's bit in CT1's mask)
    df = _build({T1: lambda t: {"spotted_mask": _bit(CT2) if FREEZE + 16 <= t <= seen_to else 0},
                 CT1: lambda t: {"spotted_mask": _bit(T2) if t == FREEZE + 4 else 0}})
    assert _row(df, CT2, FREEZE)["since_contact"] is None
    assert _row(df, CT2, seen_to + 4)["since_contact"] == pytest.approx(4 / RATE)
    assert _row(df, T1, seen_to + 4)["since_contact"] == pytest.approx(4 / RATE)  # being seen is contact
    assert _row(df, CT1, FREEZE + 12)["since_contact"] == pytest.approx(8 / RATE)
    assert _row(df, T2, FREEZE + 12)["since_contact"] == pytest.approx(8 / RATE)


def test_bomb_columns():
    plant = FREEZE + 41
    df = _build(bomb_tick=plant)
    assert _row(df, CT1, FREEZE + 40)["bomb_planted"] == 0 and _row(df, CT1, FREEZE + 40)["since_plant"] is None
    r = _row(df, CT1, FREEZE + 48)
    assert r["bomb_planted"] == 1 and r["since_plant"] == pytest.approx(7 / RATE)


def test_nearest_snapshots_filters_group_and_dedupes():
    df = _build()
    q = _row(df, CT1, FREEZE + 40)
    other = df.with_columns(pl.lit("other").alias("demo_id"))
    other_map = df.with_columns(pl.lit("nuke").alias("map"), pl.lit("x").alias("demo_id"))
    nn = snapshots.nearest_snapshots(q, pl.concat([other, other_map]), k=5)
    assert set(nn["map"]) == {"mirage"} and set(nn["side"]) == {"CT"}
    assert nn.select("demo_id", "round_num", "steamid").is_duplicated().sum() == 0
    top = nn.row(0, named=True)
    assert top["steamid"] == CT1 and top["tick"] == q["tick"] and top["distance"] == pytest.approx(0.0)


def test_bot_counts_as_alive_and_known_but_has_no_rows():
    plan = {T2: lambda t: {"steamid": 0, "x": 1200.0, "spotted_mask": _bit(CT1) if t == FREEZE else 0}}
    df = _build(plan)
    assert df.filter(pl.col("steamid") == 0).is_empty()
    r = _row(df, CT1, FREEZE + STEP)
    assert r["alive_enemy"] == 2 and r["enemies_known"] == 1
    assert r["known_enemy_dist"] == pytest.approx(1200.0)
    assert _row(df, T1, FREEZE)["alive_own"] == 2

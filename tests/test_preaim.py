"""Pre-aim map (Phase 7 G6) on synthetic data: binning, cells, contact and flash filter, donk_cover,
missed_common_angle, leave-own-demo-out, common angles."""

import numpy as np
import polars as pl
import pytest

from road_to_donk import preaim
from road_to_donk.config import (
    PREAIM_BIN_DEG, PREAIM_CELL_UNITS, PREAIM_COMMON_FRAC, PREAIM_MIN_SAMPLES, PREAIM_MISS_DEG,
)

RATE = 64.0
DONK = 1


# --- geometry -------------------------------------------------------------------------------------

@pytest.mark.parametrize("yaw, b", [(0.0, 0), (4.99, 0), (5.0, 1), (90.0, 18), (179.9, 35), (-180.0, 36),
                                    (-0.1, 71), (359.9, 71), (720.0, 0)])
def test_yaw_bin(yaw, b):
    assert PREAIM_BIN_DEG == 5.0
    assert pl.select(preaim.yaw_bin(pl.lit(yaw)))[0, 0] == b


def test_angle_window_is_centred_and_wraps():
    assert preaim.window_bins(100.0) == [17, 18, 19, 20, 21, 22]  # [85, 115)
    assert preaim.window_bins(2.0) == [69, 70, 71, 0, 1, 2]  # [345, 15): across 0
    assert len(preaim.window_bins(123.4)) == preaim.WINDOW_BINS == 6


def test_bearing_convention_matches_yaw():
    assert preaim.bearing_deg(1, 0) == 0
    assert preaim.bearing_deg(0, 1) == 90
    assert preaim.bearing_deg(-1, 0) == 180
    assert preaim.bearing_deg(0, -1) == 270


def test_cell_assignment_and_layers():
    c = PREAIM_CELL_UNITS
    df = pl.DataFrame({"x": [0.0, c - 0.1, c, -0.1], "y": [0.0, -c, 2.5 * c, 0.0], "z": [0.0, -500.0, 10.0, -10.0]})
    one = df.select(preaim.cell_exprs(None))
    assert one["cx"].to_list() == [0, 0, 1, -1]
    assert one["cy"].to_list() == [0, -1, 2, 0]
    assert one["layer"].to_list() == [0, 0, 0, 0]
    two = df.select(preaim.cell_exprs(-100.0))  # lower level below z = -100 (Nuke style)
    assert two["layer"].to_list() == [0, 1, 0, 0]


def test_window_sums_circular():
    c = np.zeros((1, 72))
    c[0, 70], c[0, 1] = 3, 2
    s = preaim.window_sums(c, 6)
    assert s[0, 68] == 5  # bins 68..73 -> 68..71, 0, 1
    assert s[0, 70] == 5 and s[0, 2] == 0


def test_common_angles_greedy_non_overlapping():
    c = np.zeros(72)
    c[18:24] = 10  # 60 samples around 90-120 deg: window centre 105
    c[54:57] = 5  # 15 samples at 270-285
    c[30] = 4  # 4 samples at 150: share 4/79 < PREAIM_DRAW_MIN_SHARE
    (angles,) = preaim.common_angles(c[None, :])
    assert [a for a, _ in angles] == [105.0, angles[1][0]]
    assert angles[0][1] == pytest.approx(60 / 79)
    assert 265 <= angles[1][0] <= 290 and angles[1][1] == pytest.approx(15 / 79)
    assert len(angles) == 2


# --- samples: contact and flash filter -------------------------------------------------------------

def _ticks(n_ticks=320, yaw=90.0, flash=None):
    t = np.arange(n_ticks)
    fd = np.zeros(n_ticks)
    if flash:
        start, dur = flash
        fd[start:] = dur  # the stored value outlives the flash
    return pl.DataFrame({
        "tick": t, "round_num": np.ones(n_ticks, int), "steamid": np.full(n_ticks, DONK, dtype=np.uint64),
        "x": np.full(n_ticks, 10.0), "y": np.full(n_ticks, 10.0), "z": np.zeros(n_ticks), "yaw": np.full(n_ticks, yaw),
        "health": np.full(n_ticks, 100), "team_num": np.full(n_ticks, 3), "flash_duration": fd,
    })


def _contacts(seen=(), seen_by=()):
    pairs = pl.DataFrame({"round_num": [1] * (len(seen) + 1), "tick": [*seen, 0], "ray_vis": [True] * len(seen) + [False]})
    by = pl.DataFrame({"round_num": [1] * len(seen_by), "tick": list(seen_by)}, schema={"round_num": pl.Int64, "tick": pl.Int64})
    return preaim.contact_ticks(pairs, by)


def test_samples_8hz_alive_and_no_contact():
    s = preaim.donk_samples(_ticks(), _contacts(), DONK, RATE, None)
    assert s["tick"].to_list() == list(range(0, 320, 8))
    assert set(s["bin"].to_list()) == {18} and set(s["side"].to_list()) == {"CT"}

    # donk sees an enemy at tick 64, an enemy sees donk at tick 200: 1.5 s (96 ticks) after each is out
    s = preaim.donk_samples(_ticks(), _contacts(seen=[64], seen_by=[200]), DONK, RATE, None)
    kept = s["tick"].to_list()
    assert 56 in kept and 64 not in kept and 160 not in kept and 168 in kept  # 168 - 64 = 104 > 96
    assert 192 in kept and 200 not in kept and 296 not in kept and 304 in kept


def test_samples_skip_dead_and_blind():
    t = _ticks(flash=(80, 1.0)).with_columns(pl.when(pl.col("tick") >= 300).then(0).otherwise(pl.col("health"))
                                              .alias("health"))
    kept = preaim.donk_samples(t, _contacts(), DONK, RATE, None)["tick"].to_list()
    assert 72 in kept and 80 not in kept and 136 not in kept and 144 in kept  # blind for 64 ticks only
    assert 296 in kept and 304 not in kept  # dead


# --- donk_cover, missed_common_angle, leave-own-demo-out ---------------------------------------------

def _counts(rows):
    """rows: (demo_id, bin, count) in cell (mirage, CT, 0, 0, 0)."""
    return pl.DataFrame(
        [{"map": "mirage", "side": "CT", "layer": 0, "cx": 0, "cy": 0, "demo_id": d, "source": "pro", "bin": b,
          "count": n} for d, b, n in rows],
        schema={"map": pl.String, "side": pl.String, "layer": pl.Int8, "cx": pl.Int16, "cy": pl.Int16,
                "demo_id": pl.String, "source": pl.String, "bin": pl.Int16, "count": pl.Int32},
    )


def _eval(counts, *, demo="q", bearing_to=(0.0, 500.0), xh=20.0, player_xy=(10.0, 10.0)):
    """One engagement of a player at player_xy whose enemy stands at player_xy + bearing_to."""
    eng = pl.DataFrame({
        "engagement_id": ["e1"], "demo_id": [demo], "source": ["faceit"], "map": ["mirage"], "player": ["jkowi"],
        "round_num": [1], "side": ["CT"], "first_seen_tick": [100], "opponent_steamid": [7], "player_steamid": [5],
        "engaged": [True], "outcome": ["loss"], "appear_type": ["edge"],
    }).with_columns(pl.col("opponent_steamid", "player_steamid").cast(pl.UInt64))
    px, py = player_xy
    ticks = pl.DataFrame({"tick": [100, 100], "steamid": [5, 7], "x": [px, px + bearing_to[0]],
                          "y": [py, py + bearing_to[1]], "z": [0.0, 0.0]}).with_columns(pl.col("steamid").cast(pl.UInt64))
    xh_df = pl.DataFrame({"engagement_id": ["e1"], "xh_err_deg": [xh]})
    return preaim.evaluate(eng, xh_df, ticks, counts, None).row(0, named=True)


def test_donk_cover_and_missed_common_angle():
    # 30 samples looking north (bins 17-22 = 85-115 deg) and 30 east, from two demos
    counts = _counts([("a", 18, 15), ("b", 19, 15), ("a", 0, 15), ("b", 1, 15)])
    r = _eval(counts)  # enemy due north (90 deg)
    assert r["bearing_deg"] == 90.0 and (r["layer"], r["cx"], r["cy"]) == (0, 0, 0)
    assert r["cell_n"] == 60 and r["cell_demos"] == 2 and 60 >= PREAIM_MIN_SAMPLES
    assert r["donk_cover"] == pytest.approx(0.5)
    assert r["common_angle"] is True and r["missed_common_angle"] is True  # xh 20 > PREAIM_MISS_DEG
    assert _eval(counts, xh=PREAIM_MISS_DEG - 1)["missed_common_angle"] is False  # crosshair was on it
    w = _eval(counts, bearing_to=(-500.0, 0.0))  # enemy due west: donk never looks there
    assert w["donk_cover"] == 0 and w["common_angle"] is False and w["missed_common_angle"] is False
    assert PREAIM_COMMON_FRAC <= 0.5


def test_not_enough_donk_data_is_null():
    few = _eval(_counts([("a", 18, 10), ("b", 19, 10)]))  # 20 < PREAIM_MIN_SAMPLES
    assert few["donk_cover"] is None and few["common_angle"] is None and few["missed_common_angle"] is None
    one_demo = _eval(_counts([("a", 18, 100)]))  # one demo only
    assert one_demo["cell_n"] == 100 and one_demo["donk_cover"] is None
    elsewhere = _eval(_counts([("a", 18, 50), ("b", 18, 50)]), player_xy=(5000.0, 0.0))  # another cell
    assert elsewhere["cell_n"] == 0 and elsewhere["donk_cover"] is None


def test_leave_own_demo_out():
    # demo "a" (the engagement's own demo) looks north; "b" and "c" look east
    counts = _counts([("a", 18, 200), ("b", 0, 30), ("c", 1, 30)])
    own = _eval(counts, demo="a")
    assert own["cell_n"] == 60 and own["cell_demos"] == 2 and own["donk_cover"] == 0  # a's samples are out
    other = _eval(counts, demo="q")
    assert other["cell_n"] == 260 and other["donk_cover"] == pytest.approx(200 / 260)


def test_cell_summary_sources_and_shares():
    counts = pl.concat([_counts([("a", 18, 30), ("b", 18, 10)]),
                        _counts([("f", 0, 20)]).with_columns(pl.lit("faceit").alias("source"))])
    s = preaim.cell_summary(counts)
    by = {r["source"]: r for r in s.iter_rows(named=True)}
    assert set(by) == {"all", "pro", "faceit"}
    assert by["all"]["n"] == 60 and by["all"]["demos"] == 3 and by["pro"]["n"] == 40
    assert sum(by["all"]["shares"]) == pytest.approx(1.0)
    assert by["pro"]["angle_share"][0] == pytest.approx(1.0)
    assert by["all"]["angle_share"][0] == pytest.approx(40 / 60)


def test_common_angle_is_centred_on_a_narrow_peak():
    c = np.zeros(72)
    c[40] = 50  # every sample at 200-205 deg: six windows hold all of them; the centred one wins
    c[41] = 10
    (angles,) = preaim.common_angles(c[None, :])
    assert angles[0] == (205.0, 1.0)  # window [190, 220) has bins 40 and 41 in its middle

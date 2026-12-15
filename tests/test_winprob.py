import polars as pl
import pytest

from road_to_donk import winprob as w
from road_to_donk.config import WP_BUY_ECO_MAX, WP_BUY_FULL_MIN, WP_MIN_CELL, WP_TIME_BUCKETS

TR = 64.0  # tick rate


@pytest.fixture(autouse=True)
def plain_backoff(monkeypatch):
    """Most tests check exact backoff values: default to plain backoff without clipping.
    Smoothing and clipping tests pass `smoothing` / `clip` explicitly."""
    monkeypatch.setattr(w, "WP_SMOOTHING", 0.0)
    monkeypatch.setattr(w, "WP_CLIP", 0.0)
CT_S, T_S = "counter-terrorist", "terrorist"


def _rounds(rows):
    """rows: (round_num, freeze_end_tick, end_tick, winner, is_knife)."""
    return pl.DataFrame(
        [{"round_num": r, "freeze_end_tick": f, "end_tick": e, "official_end_tick": e + 448, "winner": win,
          "winner_side": {3: CT_S, 2: T_S}.get(win), "is_knife_round": knife} for r, f, e, win, knife in rows],
        schema_overrides={"round_num": pl.Int32, "freeze_end_tick": pl.Int32, "end_tick": pl.Int32,
                          "official_end_tick": pl.Int32, "winner": pl.Int32},
    )


def _kills(rows):
    """rows: (tick, attacker_steamid, attacker_side, victim_steamid, victim_side)."""
    return pl.DataFrame(
        [{"tick": t, "attacker_steamid": a, "attacker_side": asd, "victim_steamid": v, "victim_side": vsd,
          "weapon": "ak47"} for t, a, asd, v, vsd in rows],
        schema={"tick": pl.Int32, "attacker_steamid": pl.UInt64, "attacker_side": pl.String,
                "victim_steamid": pl.UInt64, "victim_side": pl.String, "weapon": pl.String},
    )


def _bomb(rows):
    """rows: (round_num, tick, planter)."""
    return pl.DataFrame([{"tick": t, "bombsite": "A", "steamid": s, "round_num": r} for r, t, s in rows],
                        schema={"tick": pl.Int32, "bombsite": pl.String, "steamid": pl.UInt64, "round_num": pl.Int32})


def _economy(round_equips):
    """{round_num: (ct_equip_each, t_equip_each)} for five players per team, plus a coach with 0."""
    rows = []
    for r, (ct, t) in round_equips.items():
        rows += [{"round_num": r, "steamid": 100 + i, "team_num": 3, "equip_freeze": ct} for i in range(5)]
        rows += [{"round_num": r, "steamid": 200 + i, "team_num": 2, "equip_freeze": t} for i in range(5)]
        rows += [{"round_num": r, "steamid": 999, "team_num": 3, "equip_freeze": 0}]  # coach
    return pl.DataFrame(rows, schema={"round_num": pl.Int32, "steamid": pl.UInt64, "team_num": pl.Int64,
                                      "equip_freeze": pl.Int32})


def _points(rounds, kills, bomb=None, economy=None, demo_id="d1", source="faceit"):
    tables = {"rounds": rounds, "kills": kills, "bomb": bomb if bomb is not None else _bomb([]),
              "economy": economy if economy is not None else _economy({1: (5000, 5000)})}
    return w.state_points(tables, TR, demo_id, source, "mirage")


def test_alive_counting_and_edge_cases():
    rounds = _rounds([(0, 0, 500, 2, True), (1, 1000, 5000, 3, False)])
    kills = _kills([
        (100, 101, CT_S, 201, T_S),  # knife round: ignored
        (900, 101, CT_S, 201, T_S),  # before freeze end: ignored
        (1100, 101, CT_S, 201, T_S),  # T dies -> 5v4
        (1200, 202, T_S, 202, T_S),  # suicide: T dies -> 5v3
        (1300, 103, CT_S, 102, CT_S),  # team kill: CT dies -> 4v3
        (1400, 0, None, 0, T_S),  # bot T killed by the world: still a player -> 4v2
        (1500, None, None, None, None),  # non-player entity: ignored
        (5000, 101, CT_S, 203, T_S),  # on end_tick: counts -> 4v1
        (5100, 101, CT_S, 204, T_S),  # after the round was decided: ignored
    ])
    p = _points(rounds, kills, economy=_economy({1: (5000, 5000)}))
    assert p["round_num"].unique().to_list() == [1]
    assert p["event"].to_list() == ["freeze_end", "kill", "kill", "kill", "kill", "kill"]
    assert list(zip(p["alive_ct"], p["alive_t"])) == [(5, 5), (5, 4), (5, 3), (4, 3), (4, 2), (4, 1)]
    assert p["seq"].to_list() == list(range(6))
    assert p["victim_side"].to_list()[1:] == ["t", "t", "ct", "t", "t"]
    assert (p["ct_win"] == 1).all()


def test_alive_never_below_zero_and_terminal():
    rounds = _rounds([(1, 0, 9000, 2, False)])
    kills = _kills([(100 + i, 201, T_S, 100 + i, CT_S) for i in range(6)])  # 6 CT deaths (bad data)
    p = _points(rounds, kills)
    assert p["alive_ct"].min() == 0
    assert p.filter(pl.col("alive_ct") == 0)["terminal"].all()
    assert not p.filter(pl.col("alive_ct") > 0)["terminal"].any()


def test_plant_and_time_bucket():
    pre_lo, pre_hi = WP_TIME_BUCKETS["pre_plant"]
    post_lo, _ = WP_TIME_BUCKETS["post_plant"]
    f = 1000
    plant = f + int((pre_hi + 1) * TR)
    rounds = _rounds([(1, f, f + 200 * 64, 2, False)])
    kills = _kills([
        (f + int((pre_lo - 1) * TR), 201, T_S, 101, CT_S),  # early
        (f + int((pre_lo + 1) * TR), 201, T_S, 102, CT_S),  # mid
        (plant + int((post_lo - 1) * TR), 201, T_S, 103, CT_S),  # after plant: bucket by time since plant
        (plant + int((post_lo + 1) * TR), 101, CT_S, 202, T_S),
    ])
    bomb = _bomb([(1, plant, 201), (1, plant + 640, 201)])  # second plant row ignored
    p = _points(rounds, kills, bomb=bomb)
    assert p["event"].to_list() == ["freeze_end", "kill", "kill", "plant", "kill", "kill"]
    assert p["bomb_planted"].to_list() == [0, 0, 0, 1, 1, 1]
    assert p["time_bucket"].to_list() == [0, 0, 1, 0, 0, 1]
    assert p.filter(pl.col("event") == "plant")["actor_steamid"].item() == 201
    assert p["since_plant_s"][4] == pytest.approx(post_lo - 1, abs=0.02)


def test_buy_class_and_missing_economy():
    rounds = _rounds([(1, 0, 6400, 3, False), (2, 7000, 9000, 3, False), (3, 10000, 12000, 3, False)])
    eco = _economy({1: (WP_BUY_ECO_MAX - 1, WP_BUY_FULL_MIN), 2: (WP_BUY_ECO_MAX, WP_BUY_FULL_MIN - 1)})
    p = _points(rounds, _kills([]), economy=eco).filter(pl.col("event") == "freeze_end")
    assert p["buy_ct"].to_list() == ["eco", "force", None]
    assert p["buy_t"].to_list() == ["full", "force", None]
    assert p["equip_ct"][0] == WP_BUY_ECO_MAX - 1  # the coach (equipment 0) is not in the mean


def _table(cells):
    """cells: list of (demo_id, source, alive_ct, alive_t, bomb, bucket, buy_ct, buy_t, ct_wins, n)."""
    return pl.DataFrame(
        [{"demo_id": d, "source": s, "map": "mirage", "alive_ct": a, "alive_t": b, "bomb_planted": bp,
          "time_bucket": tb, "buy_ct": bc, "buy_t": bt, "ct_wins": cw, "n": n}
         for d, s, a, b, bp, tb, bc, bt, cw, n in cells],
        schema_overrides={"alive_ct": pl.Int8, "alive_t": pl.Int8, "bomb_planted": pl.Int8, "time_bucket": pl.Int8,
                          "buy_ct": pl.String, "buy_t": pl.String},
    )


def _state(demo_id="q", alive=(3, 3), bomb=0, bucket=0, buy=("full", "full"), terminal=False, source="faceit"):
    return pl.DataFrame([{"demo_id": demo_id, "source": source, "alive_ct": alive[0], "alive_t": alive[1],
                          "bomb_planted": bomb, "time_bucket": bucket, "buy_ct": buy[0], "buy_t": buy[1],
                          "terminal": terminal, "ct_win": 1}],
                        schema_overrides={"alive_ct": pl.Int8, "alive_t": pl.Int8, "bomb_planted": pl.Int8,
                                          "time_bucket": pl.Int8, "buy_ct": pl.String, "buy_t": pl.String})


def test_backoff_order():
    m = WP_MIN_CELL
    t = _table([
        ("a", "pro", 3, 3, 0, 0, "full", "full", 1, m - 1),  # full cell: too small
        ("a", "pro", 3, 3, 0, 1, "full", "full", m, m),  # same key, other time bucket
        ("b", "pro", 3, 3, 0, 0, "eco", "eco", 0, 2 * m),
        ("b", "pro", 3, 3, 1, 0, "eco", "eco", 0, 5 * m),
    ])
    # level 1 (no time): (m-1) + m points, ct_wins 1 + m
    r = w.predict(_state(), t)
    assert r["wp_level"].item() == 1 and r["wp_n"].item() == 2 * m - 1
    assert r["wp_ct"].item() == pytest.approx((1 + m) / (2 * m - 1))
    # eco vs force has no data: level 2 (alive + bomb) uses every buy class
    r = w.predict(_state(buy=("eco", "force")), t)
    assert r["wp_level"].item() == 2 and r["wp_n"].item() == 4 * m - 1
    # bomb planted at 3v3 only in demo b with eco/eco; a full/full query backs off to level 2 there (n=5m)
    r = w.predict(_state(bomb=1, buy=("full", "full")), t)
    assert r["wp_level"].item() == 2 and r["wp_ct"].item() == 0.0
    # 4v2 has no data at all: alive difference (none either) -> all points
    r = w.predict(_state(alive=(4, 2)), t)
    assert r["wp_level"].item() == 5 and r["wp_n"].item() == 9 * m - 1
    # missing economy (null buy) skips the levels that use buy class even if a null cell exists
    t2 = pl.concat([t, _table([("c", "pro", 3, 3, 0, 0, None, None, 0, 10 * m)])])
    r = w.predict(_state(buy=(None, None)), t2)
    assert r["wp_level"].item() == 2


def test_leave_own_demo_out():
    m = WP_MIN_CELL
    t = _table([
        ("own", "faceit", 2, 2, 0, 0, "full", "full", m, m),  # own demo: CT always won
        ("other", "faceit", 2, 2, 0, 0, "full", "full", 0, m),  # other demo: CT never won
    ])
    q = _state(demo_id="own", alive=(2, 2))
    assert w.predict(q, t)["wp_ct"].item() == 0.0  # own counts subtracted
    assert w.predict(q, t, leave_own_demo_out=False)["wp_ct"].item() == 0.5
    assert w.predict(_state(demo_id="new", alive=(2, 2)), t)["wp_ct"].item() == 0.5  # not in table
    # scoring "other" leaves only the own demo's counts: CT always won
    r = w.predict(_state(demo_id="other", alive=(2, 2)), t)
    assert r["wp_n"].item() == m and r["wp_ct"].item() == 1.0


def test_source_filter():
    m = WP_MIN_CELL
    t = _table([("f", "faceit", 2, 2, 0, 0, "full", "full", m, m), ("p", "pro", 2, 2, 0, 0, "full", "full", 0, m)])
    assert w.predict(_state(alive=(2, 2)), t, source="faceit")["wp_ct"].item() == 1.0
    assert w.predict(_state(alive=(2, 2)), t)["wp_ct"].item() == 0.5


def test_terminal_states():
    t = _table([("x", "pro", 0, 2, 1, 0, "full", "full", 5, 100), ("x", "pro", 2, 0, 1, 0, "full", "full", 60, 100)])
    assert w.predict(_state(alive=(0, 3), terminal=True), t)["wp_ct"].item() == 0.0
    assert w.predict(_state(alive=(2, 0), terminal=True), t)["wp_ct"].item() == 1.0
    r = w.predict(_state(alive=(2, 0), bomb=1), t)  # T dead, bomb down: CT still has to defuse
    assert r["wp_ct"].item() == 0.6 and r["wp_level"].item() == 0


def test_cell_counts_skip_terminal():
    rounds = _rounds([(1, 0, 6400, 3, False), (2, 7000, 13000, 2, False)])
    kills = _kills([(100, 101, CT_S, 200 + i, T_S) for i in range(5)] + [(7100, 201, T_S, 101, CT_S)])
    c = w.cell_counts(_points(rounds, kills, economy=_economy({1: (5000, 5000), 2: (5000, 5000)})))
    assert c["n"].sum() == 6 + 2 - 1  # 8 points, the 5v0 point is terminal
    five_five = c.filter((pl.col("alive_ct") == 5) & (pl.col("alive_t") == 5))
    assert five_five["n"].item() == 2 and five_five["ct_wins"].item() == 1


def test_player_events_and_side_wp(monkeypatch):
    rounds = _rounds([(1, 0, 6400, 2, False)])
    kills = _kills([(100, 101, CT_S, 201, T_S), (200, 202, T_S, 101, CT_S), (300, 102, CT_S, 102, CT_S)])
    pts = _points(rounds, kills, demo_id="d1")
    monkeypatch.setattr(w, "demo_state_points", lambda demo_id: pts)
    m = WP_MIN_CELL
    t = _table([
        ("other", "pro", 5, 5, 0, 0, "full", "full", m // 2, m),  # 0.5 (rounded down for odd m)
        ("other", "pro", 5, 4, 0, 0, "full", "full", m, m),  # 1.0
        ("other", "pro", 4, 4, 0, 0, "full", "full", 0, m),  # 0.0
        ("other", "pro", 3, 4, 0, 0, "full", "full", 0, m),
    ])
    wp55 = (m // 2) / m
    ev = w.player_events("d1", 101, t)
    assert ev["event"].to_list() == ["kill", "death"]
    kill, death = ev.row(0, named=True), ev.row(1, named=True)
    assert kill["side"] == "ct" and kill["wp_before"] == pytest.approx(wp55) and kill["wp_after"] == 1.0
    assert kill["wp_added"] == pytest.approx(1.0 - wp55) and kill["wp_lost"] is None
    assert death["wp_before"] == 1.0 and death["wp_after"] == 0.0 and death["wp_lost"] == 1.0
    # the T killer's view of the same kill: T's win probability went from 0 to 1
    tk = w.player_events("d1", 202, t).row(0, named=True)
    assert tk["side"] == "t" and tk["wp_before"] == 0.0 and tk["wp_after"] == 1.0
    # a suicide is only a death
    assert w.player_events("d1", 102, t)["event"].to_list() == ["death"]
    s = pl.DataFrame({"wp": [0.7, 0.7, 0.7], "side": ["ct", "t", None]})
    out = s.select(w.side_wp(pl.col("wp"), pl.col("side")))["wp"].to_list()
    assert out[0] == pytest.approx(0.7) and out[1] == pytest.approx(0.3) and out[2] is None


def test_smoothing_shrinks_small_cell_toward_parent():
    m = WP_MIN_CELL
    t = _table([
        ("a", "pro", 3, 3, 0, 0, "full", "full", 4, 4),  # tiny full cell: CT always won
        ("b", "pro", 3, 3, 0, 1, "full", "full", 0, 4 * m),  # same state, other time bucket: CT never won
    ])
    k = 10.0
    r = w.predict(_state(), t, smoothing=k, clip=0)
    # every coarser level holds the same points (4 wins / 4 + 4m), so the parent value is that rate
    parent = 4 / (4 + 4 * m)
    assert r["wp_ct"].item() == pytest.approx((4 + k * parent) / (4 + k))
    assert r["wp_level"].item() == 0 and r["wp_n"].item() == 4  # finest level with data
    # plain backoff ignores the 4-point cell and uses the parent level
    assert w.predict(_state(), t, smoothing=0, clip=0)["wp_ct"].item() == pytest.approx(parent)
    # a cell with no data takes the parent's smoothed value; null buy skips the buy levels
    assert w.predict(_state(bucket=2), t, smoothing=k, clip=0)["wp_level"].item() == 1
    assert w.predict(_state(buy=(None, None)), t, smoothing=k, clip=0)["wp_level"].item() == 2


def test_clip_open_states_only():
    t = _table([("x", "pro", 3, 1, 0, 0, "full", "full", 100, 100), ("x", "pro", 0, 2, 0, 0, "full", "full", 0, 100)])
    assert w.predict(_state(alive=(3, 1)), t, smoothing=0, clip=0.01)["wp_ct"].item() == pytest.approx(0.99)
    assert w.predict(_state(alive=(3, 1)), t, smoothing=0, clip=0)["wp_ct"].item() == 1.0
    # terminal states stay certain
    assert w.predict(_state(alive=(0, 2), terminal=True), t, clip=0.01)["wp_ct"].item() == 0.0
    assert w.predict(_state(alive=(2, 0), terminal=True), t, clip=0.01)["wp_ct"].item() == 1.0

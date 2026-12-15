"""References in the review (Phase 7 G9b / G10c): reference examples as a replay ghost synced at the
decision point, the replay route's ref_death parameter, the references prebuild after ingest jobs, and
the match review on the real data (labels, short references, avoidable loss, coach input unchanged)."""

import sys
import time
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from road_to_donk import references_match as rm
from road_to_donk import replay, store, views
from road_to_donk.config import REF_GHOST_POST_SECONDS, REF_GHOST_PRE_SECONDS, REF_PLAYER
from road_to_donk.jobs import JobQueue, prebuild_command, references_command

MAP = {"pos_x": -3230.0, "pos_y": 1713.0, "scale": 5.0, "lower_max": None}
ME, MATE, E1, E2 = 101, 102, 201, 202  # example player and a teammate (CT); two enemies (T)
SLOTS = {ME: 0, MATE: 1, E1: 2, E2: 3}


def _ticks(n=1200, contact_at=None, contact_with=E2, rnd=3):
    """One round, ticks 0..n-1. E1 stands 300 u from the example player, E2 1000 u. With contact_at,
    the example player's mask carries contact_with's bit from that tick on (it spots him)."""
    rows = []
    for t in range(n):
        mask = (1 << SLOTS[contact_with]) if contact_at is not None and t >= contact_at else 0
        rows += [(t, ME, rnd, 3, 0.0 + t, 0.0, 0.0, 90.0, 100, mask),
                 (t, MATE, rnd, 3, 50.0, 50.0, 0.0, 0.0, 100, 0),
                 (t, E1, rnd, 2, 300.0, 0.0, 0.0, 180.0, 100, 0),
                 (t, E2, rnd, 2, 1000.0, 0.0, 0.0, 180.0, 100, 0)]
    return pl.DataFrame(rows, orient="row", schema={
        "tick": pl.Int32, "steamid": pl.UInt64, "round_num": pl.Int32, "team_num": pl.Int8, "x": pl.Float32,
        "y": pl.Float32, "z": pl.Float32, "yaw": pl.Float32, "health": pl.Int16, "spotted_mask": pl.UInt64})


def test_contact_enemy_two_way_flag_or_nearest():
    t = _ticks(contact_at=500)
    assert replay.contact_enemy(t, ME, SLOTS, 400, 656) == E2  # first contact, though E1 is nearer
    assert replay.contact_enemy(t, ME, SLOTS, 400, 450) == E1  # no contact in the window: nearest at t0
    # the enemy spots the example player (his bit in the enemy's mask) also counts
    rev = _ticks().with_columns(pl.when((pl.col("steamid") == E2) & (pl.col("tick") >= 420))
                                .then(pl.lit(1 << SLOTS[ME], pl.UInt64)).otherwise(pl.col("spotted_mask"))
                                .alias("spotted_mask"))
    assert replay.contact_enemy(rev, ME, SLOTS, 400, 656) == E2
    assert replay.contact_enemy(t, 999, SLOTS, 400, 656) is None  # not in the round


@pytest.fixture
def ghost_demo(tmp_path, monkeypatch):
    """A stored reference demo 'ex1' (128 tick, round 3: ticks 0..2999, contact with E2 at tick 1100)."""
    monkeypatch.setattr(store, "PARSED_DIR", tmp_path / "parsed")
    store.write_meta("ex1", {"demo_id": "ex1", "tick_rate": 128.0, "map_name": "de_mirage",
                             "roster": {str(s): n for s, n in [(ME, "Bymas"), (MATE, "m"), (E1, "a"), (E2, "b")]},
                             "slots": {str(k): v for k, v in SLOTS.items()}})
    d = store.demo_dir("ex1")
    _ticks(n=3000, contact_at=1100).write_parquet(d / "ticks.parquet")
    pl.DataFrame({"round_num": [3], "freeze_end_tick": [100], "official_end_tick": [2900]},
                 schema={"round_num": pl.Int32, "freeze_end_tick": pl.Int32, "official_end_tick": pl.Int32}
                 ).write_parquet(d / "rounds.parquet")
    pl.DataFrame({"tick": [1200, 1300], "attacker_steamid": [ME, E1], "victim_steamid": [E2, MATE],
                  "weapon": ["ak47", "awp"], "victim_x": [1000.0, 50.0], "victim_y": [0.0, 50.0],
                  "victim_z": [0.0, 0.0]},
                 schema_overrides={"attacker_steamid": pl.UInt64, "victim_steamid": pl.UInt64}
                 ).write_parquet(d / "kills.parquet")
    pl.DataFrame({"tick": [1190, 1195, 1250], "steamid": [ME, ME, E1], "weapon": ["ak47", "hegrenade", "awp"]},
                 schema_overrides={"steamid": pl.UInt64}).write_parquet(d / "shots.parquet")
    return {"demo_id": "ex1", "round": 3, "tick": 1000, "steamid": str(ME), "is_donk": False, "source": "pro",
            "map": "mirage", "distance": 1.3, "wp_delta": 0.25, "choice": "hold", "replay_player": "donk"}


def test_ref_ghost_synced_at_the_decision_point(ghost_demo):
    sync = 56099  # the case's decision tick in the replay (64 tick)
    g = replay.build_ref_ghost(ghost_demo, sync, 64.0, MAP)
    # the example's decision tick (1000) lands on the case's decision tick; 128 -> 64 tick halves the steps
    assert g["seen"] == sync and replay.ghost_to_replay_tick(1000, 1000, sync, 64.0, 128.0) == sync
    assert sync in g["frames"] and g["step"] == 2.0
    i = g["frames"].index(sync)
    assert g["donk"]["pos"][i][0] == pytest.approx((1000.0 - MAP["pos_x"]) / MAP["scale"], abs=0.1)
    # window: REF_GHOST_PRE_SECONDS before to REF_GHOST_POST_SECONDS after (clipped to the round)
    assert g["frames"][0] == pytest.approx(sync - REF_GHOST_PRE_SECONDS * 64, abs=2)
    assert g["frames"][-1] <= sync + REF_GHOST_POST_SECONDS * 64
    # the enemy is the one of the first contact (E2), not the nearest (E1)
    assert g["enemy"]["team"] == "T" and g["enemy"]["pos"][i][0] == pytest.approx((1000.0 - MAP["pos_x"]) / 5, abs=0.1)
    assert g["kills"] == [{"t": sync + 100.0, "donk_died": False, "w": "ak47", "px": pytest.approx(846.0),
                           "py": pytest.approx(342.6), "lvl": 0}]
    assert g["shots"] == [sync + 95.0]  # the grenade is not a shot; E1's shot is not the ghost's
    assert (g["kind"], g["sync"], g["name"], g["is_donk"], g["choice"]) == ("reference", "decision", "Bymas", False, "hold")
    assert g["outcome"] == "hold" and g["source"] == "pro" and g["round"] == 3


# --- Match review: references from a fresh cache only ---------------------------------------------

def test_match_review_reads_references_from_a_fresh_cache_only(monkeypatch):
    from road_to_donk import match_report

    deaths = [{"round": 3, "death_tick": 3000, "label": "blunder", "reference": None},
              {"round": 7, "death_tick": 7000, "label": None, "reference": None}]
    s = {"demo_id": "d1", "player": "jkowi", "map": "mirage", "death_list": deaths}
    case = {"round": 3, "death_tick": 3000, "level": "L2", "n": 24, "n_donk": 3, "decision_tick": 2800,
            "own": {"choice": "solo_peek"}, "examples": [],
            "suggestion": {"status": "no_clear", "n": 24, "best": None, "against": None, "diff": None}}
    monkeypatch.setattr(store, "read_meta", lambda demo_id: {"map_name": "de_mirage"})
    built = []
    monkeypatch.setattr(rm, "load_references", lambda demo_id, player: built.append(demo_id) or {"cases": [case]})
    for state in ("missing", "stale"):
        monkeypatch.setattr(rm, "cached_references", lambda demo_id, player, st=state: (None, st))
        out = match_report.with_references(s, "cache")
        assert out["references_state"] == state and out["references_error"] is None
        assert [d["reference"] for d in out["death_list"]] == [None, None]
    monkeypatch.setattr(rm, "cached_references", lambda demo_id, player: ({"cases": [case]}, "fresh"))
    out = match_report.with_references(s, "cache")
    assert out["references_state"] == "fresh" and built == []  # never built in cache mode
    assert out["death_list"][0]["reference"]["decision_tick"] == 2800 and out["death_list"][1]["reference"] is None
    assert out["death_list"][0]["label"] == "blunder" and s["death_list"][0]["reference"] is None  # input untouched
    assert match_report.with_references(s, "build")["references_state"] == "fresh" and built == ["d1"]
    assert match_report.with_references(s | {"player": REF_PLAYER}, "cache")["references_state"] == "none"

    def broken(demo_id, player):
        raise FileNotFoundError("no reference demos")
    monkeypatch.setattr(rm, "load_references", broken)
    out = match_report.with_references(s, "build")
    assert out["references_state"] == "error" and "no reference demos" in out["references_error"]


# --- Replay route: ref_death / ref_ex ------------------------------------------------------------

@pytest.fixture
def route(monkeypatch, tmp_path):
    from road_to_donk.api.app import create_app
    from road_to_donk.api.routes import replay as r

    monkeypatch.setattr(store, "PARSED_DIR", tmp_path / "parsed")
    store.demo_dir("own").mkdir(parents=True)
    pl.DataFrame({"round_num": [9]}).write_parquet(store.demo_dir("own") / "rounds.parquet")
    monkeypatch.setattr(r, "match_row", lambda demo_id, player: {})
    ex = {"demo_id": "ex1", "round": 3, "tick": 1000, "map": "mirage"}
    case = {"round": 9, "death_tick": 56313, "decision_tick": 56099,
            "examples": [ex, {**ex, "demo_id": "ex2", "map": "nuke"}]}
    monkeypatch.setattr(rm, "load_references", lambda demo_id, player: {"map": "mirage", "cases": [case]})
    calls = []
    monkeypatch.setattr(r.replay, "build_payload", lambda *a, **kw: calls.append((a, kw)) or {"ok": True})
    return TestClient(create_app(static_dir=tmp_path), base_url="http://127.0.0.1:8502"), calls


def test_replay_route_reference_ghost(route):
    client, calls = route
    assert client.get("/api/replay/own/9?ref_death=56313").status_code == 200
    a, kw = calls[-1]
    assert kw["ref"] == ({"demo_id": "ex1", "round": 3, "tick": 1000, "map": "mirage"}, 56099) and kw["ghost"] is None
    assert client.get("/api/replay/own/9?ref_death=56313&ref_ex=2").status_code == 409  # another map: no ghost
    assert client.get("/api/replay/own/9?ref_death=56313&ref_ex=3").status_code == 404
    assert client.get("/api/replay/own/9?ref_death=1").status_code == 404
    assert client.get("/api/replay/own/9?ref_death=56313&ghost_query=x").status_code == 400
    assert client.get(f"/api/replay/own/9?ref_death=56313&player={REF_PLAYER}").status_code == 404
    assert len(calls) == 1


# --- Prebuild after ingest jobs -------------------------------------------------------------------

def _wait(job, timeout=30):
    end = time.monotonic() + timeout
    while job.status in ("queued", "running"):
        assert time.monotonic() < end, f"job {job.id} still {job.status}"
        time.sleep(0.02)
    return job


def _py(code):
    return lambda *_: [sys.executable, "-c", code]


def test_prebuild_once_after_the_last_queued_ingest():
    seen = []

    def prebuild(ids):
        seen.append(list(ids))
        return [sys.executable, "-c", f"print('references built: {' '.join(ids)}')"]

    q = JobQueue(command=_py("import time; time.sleep(0.3); print('ok')"), prebuild=prebuild)
    try:
        a = q.ingest(Path("demos/1-aaaaaaaa-0000-0000-0000-000000000000-1-1.dem"))
        b = q.ingest(Path("demos/1-bbbbbbbb-0000-0000-0000-000000000000-1-1.dem"))
        _wait(a), _wait(b)
        assert seen == [["aaaaaaaa", "bbbbbbbb"]]  # once, when the queue held no other ingest
        assert "references built: aaaaaaaa bbbbbbbb" in b.log and not any("references" in ln for ln in a.log)
        assert any(ln.startswith("references: prebuild done in ") for ln in b.log)
        assert a.status == b.status == "done" and b.message == "ok"
    finally:
        q.stop()


def test_prebuild_failure_never_fails_the_ingest():
    q = JobQueue(command=_py("print('abcdef12: selesai (jkowi)')"),
                 prebuild=lambda ids: [sys.executable, "-c", "raise SystemExit('no reference demos')"])
    try:
        job = _wait(q.ingest(Path("demos/1-abcdef12-0000-0000-0000-000000000000-1-1.dem")))
        assert job.status == "done" and job.message == "abcdef12: selesai (jkowi)"
        assert any(ln.startswith("references: prebuild failed (no reference demos) after ") for ln in job.log)
    finally:
        q.stop()
    # a failed ingest builds nothing; without a prebuild command nothing is run either
    q = JobQueue(command=_py("raise SystemExit(1)"), prebuild=lambda ids: pytest.fail("prebuild after a failure"))
    try:
        assert _wait(q.ingest(Path("x.dem"))).status == "failed"
    finally:
        q.stop()


def test_references_command_and_cli_demo_list(monkeypatch):
    assert references_command(["a1", "b2"])[-5:] == ["references", "--demo", "a1", "--demo", "b2"]
    # the prebuild after ingests builds every stale match, not only the new demos (the win probability
    # table changes with every ingest, which makes every cache stale)
    assert prebuild_command(["a1"])[-1] == "references" and references_command()[-1] == "references"
    from road_to_donk import cli

    got = {}
    monkeypatch.setattr(rm, "build_all", lambda force, demo_ids: got.update(force=force, ids=demo_ids) or [])
    assert cli.main(["references", "--demo", "a1", "--demo", "b2"]) == 0 and got == {"force": False, "ids": ["a1", "b2"]}
    assert cli.main(["references"]) == 0 and got["ids"] is None


# --- Real data ------------------------------------------------------------------------------------

def _jkowi_demos():
    try:
        return [m["demo_id"] for m in store.all_metas() if rm.target_players(m)] if views.has_data() else []
    except Exception:
        return []


@pytest.mark.skipif(not _jkowi_demos(), reason="no ingested jkowi demo in data/")
def test_real_match_review_fields_and_coach_input_unchanged():
    from road_to_donk import coach, match_report
    from road_to_donk.api.schemas import Death, DeathSummary

    demo = _jkowi_demos()[0]
    plain = match_report.match_summary(demo, "jkowi")
    full = match_report.match_summary(demo, "jkowi", review=True)
    assert full["references_error"] is None and "references_error" not in plain
    # the coach input reads match_summary without review; with it, summary_text drops the G9b keys too
    assert match_report.summary_text(full)["death_list"] == match_report.summary_text(plain)["death_list"]
    cases = {(c["round"], c["death_tick"]): c for c in rm.load_references(demo, "jkowi")["cases"]}
    for d in full["death_list"]:
        Death.model_validate(d)
        c = cases.get((d["round"], d["death_tick"]))
        assert (d["reference"] is None) == (c is None)
        if c:
            assert d["label"] == c["label"] and d["reference"]["decision_tick"] == c["decision_tick"]
    ds = DeathSummary.model_validate(full["death_summary"])
    avoid = [d for d in full["death_list"] if d["label"] in ("mistake", "blunder") and d["wp_lost"] is not None]
    assert ds.deaths_avoidable >= len(avoid)
    assert ds.wp_lost_avoidable == pytest.approx(sum(d["wp_lost"] for d in avoid))
    assert sum(ds.labels.values()) == sum(1 for d in full["death_list"] if d["label"])
    assert "moment_idx" not in coach.coach_input_json(demo)


@pytest.mark.skipif(not _jkowi_demos(), reason="no ingested jkowi demo in data/")
def test_real_reference_ghost_in_the_replay():
    from road_to_donk.api.app import create_app
    from road_to_donk.api.schemas import Replay

    client = TestClient(create_app(), base_url="http://127.0.0.1:8502")
    for demo in _jkowi_demos():
        doc = rm.load_references(demo, "jkowi")
        case = next((c for c in doc["cases"] if any(e["map"] == doc["map"] for e in c["examples"])), None)
        if case is None:
            continue
        n = next(i for i, e in enumerate(case["examples"], 1) if e["map"] == doc["map"])
        r = client.get(f"/api/replay/{demo}/{case['round']}?ref_death={case['death_tick']}&ref_ex={n}")
        assert r.status_code == 200, r.text[:300]
        g = Replay.model_validate(r.json()).ghost
        assert g is not None and g.kind == "reference" and g.sync == "decision" and g.seen == case["decision_tick"]
        assert g.demo_id == case["examples"][n - 1]["demo_id"] and g.frames[0] < g.seen < g.frames[-1]
        d = client.get(f"/api/matches/{demo}").json()
        assert d["references_state"] == "fresh"  # load_references above made the cache fresh
        death = next(x for x in d["deaths"] if x["death_tick"] == case["death_tick"])
        assert death["reference"]["decision_tick"] == case["decision_tick"] and death["label"] == case["label"]
        # /api/references carries the same short reference, for a page that got the match without it
        refs = client.get(f"/api/references/{demo}").json()
        short = next(c["short"] for c in refs["cases"] if c["death_tick"] == case["death_tick"])
        assert short == death["reference"]
        return
    pytest.skip("no reference example on the match's own map")

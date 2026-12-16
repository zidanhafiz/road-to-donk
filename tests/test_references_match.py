"""References per match (G5 module): demo roles, cache invalidation, the API route (synthetic), and a
run on the real data when it is there."""

import json
import os
import time

import pytest
from fastapi.testclient import TestClient

from road_to_donk import references_match as rm
from road_to_donk import review_text as rt
from road_to_donk import store
from road_to_donk.api.schemas import MatchReferences
from road_to_donk.config import ANALYSIS_VERSION, REF_PLAYER, REFERENCES_VERSION


def _meta(demo_id, source, players, map_name="de_mirage", version=ANALYSIS_VERSION):
    return {"demo_id": demo_id, "source": source, "players_done": players, "map_name": map_name,
            "parse_version": 7, "analysis_version": version, "tick_rate": 64.0}


def test_reference_demos_and_target_players():
    metas = [_meta("p1", "pro", [REF_PLAYER]), _meta("f1", "faceit", [REF_PLAYER]), _meta("j1", "faceit", ["jkowi"]),
             _meta("old", "pro", [REF_PLAYER], version=ANALYSIS_VERSION - 1)]
    assert [m["demo_id"] for m in rm.reference_metas(metas)] == ["p1", "f1"]
    assert rm.target_players(metas[2]) == ["jkowi"]
    assert rm.target_players(metas[0]) == []  # the reference player gets no cases
    assert rm.replay_player(metas[0]) == REF_PLAYER and rm.replay_player({"players_done": []}) is None


# --- Cache invalidation --------------------------------------------------------------------------

@pytest.fixture
def parsed(tmp_path, monkeypatch):
    """A data/parsed tree with one jkowi demo and one reference demo; every input file exists."""
    root = tmp_path / "parsed"
    monkeypatch.setattr(store, "PARSED_DIR", root)
    monkeypatch.setattr(rm, "WINPROB_PATH", tmp_path / "winprob.parquet")
    (tmp_path / "winprob.parquet").write_bytes(b"x")
    for m in (_meta("own", "faceit", ["jkowi"]), _meta("ref1", "pro", [REF_PLAYER])):
        store.write_meta(m["demo_id"], m)
        d = store.demo_dir(m["demo_id"])
        for f in ("ticks.parquet", "snapshots.parquet", "kills.parquet", "rounds.parquet", "deaths_jkowi.parquet",
                  "engagements_jkowi.parquet", "moments_jkowi.parquet"):
            (d / f).write_bytes(b"x")
    old = time.time() - 100
    for p in [*root.rglob("*"), tmp_path / "winprob.parquet"]:
        os.utime(p, (old, old))
    return root


def _write_cache(**over):
    doc = {"references_version": REFERENCES_VERSION, "demo_id": "own", "player": "jkowi", "map": "mirage",
           "ref_demos": ["ref1"], "seconds": 1.0, "cases": [], **over}
    rm._path("own", "jkowi").write_text(json.dumps(doc), encoding="utf-8")


def _touch(path):
    t = time.time() + 10
    os.utime(path, (t, t))


def test_cache_fresh_then_stale_on_each_input(parsed, tmp_path):
    _write_cache()
    assert rm.is_fresh("own", "jkowi")
    for f in [parsed / "own" / "snapshots.parquet", parsed / "own" / "moments_jkowi.parquet",
              parsed / "own" / "deaths_jkowi.parquet", parsed / "ref1" / "ticks.parquet",
              parsed / "ref1" / "snapshots.parquet", tmp_path / "winprob.parquet"]:
        _write_cache()
        assert rm.is_fresh("own", "jkowi"), f
        _touch(f)
        assert not rm.is_fresh("own", "jkowi"), f
        os.utime(f, (time.time() - 100, time.time() - 100))


def test_cache_stale_on_version_or_reference_set(parsed):
    _write_cache(references_version=REFERENCES_VERSION + 1)
    assert not rm.is_fresh("own", "jkowi")
    _write_cache()
    assert rm.is_fresh("own", "jkowi")
    store.write_meta("ref2", _meta("ref2", "pro", [REF_PLAYER]))  # a new reference demo
    assert not rm.is_fresh("own", "jkowi")
    _write_cache(ref_demos=["ref1", "ref2"])
    assert rm.is_fresh("own", "jkowi")
    rm._path("own", "jkowi").write_text("{broken", encoding="utf-8")
    assert not rm.is_fresh("own", "jkowi")
    assert not rm.is_fresh("own", "donk")  # no file


def test_pool_cache_invalidation(parsed):
    import polars as pl

    assert not rm.pool_is_fresh("ref1")
    pl.DataFrame({"references_version": [REFERENCES_VERSION]}).write_parquet(rm._pool_path("ref1"))
    assert rm.pool_is_fresh("ref1")
    _touch(parsed / "ref1" / "snapshots.parquet")
    assert not rm.pool_is_fresh("ref1")
    pl.DataFrame({"references_version": [REFERENCES_VERSION - 1]}).write_parquet(rm._pool_path("ref1"))
    assert not rm.pool_is_fresh("ref1")


# --- API route (synthetic) -----------------------------------------------------------------------

def sample_case(level="L3", status="suggest") -> dict:
    case = {
        "round": 4, "death_tick": 27069, "moment_idx": 3, "label": "mistake", "wp_before": 0.74, "wp_after": 0.5,
        "wp_lost": 0.24, "tags": ["lost_first_sight"], "killer_steamid": "76561190000000011",
        "contact_tick": 27039, "decision_tick": 26961, "decision_rule": "still", "lead_s": 1.22,
        "situation": {"side": "T", "place": "BombsiteA", "x": 1.0, "y": 2.0, "z": 3.0, "speed": 0.0, "clock": 68.0,
                      "bomb_planted": True, "since_plant": 0.5, "alive_own": 1, "alive_enemy": 1, "team_equip": 4360.0,
                      "util_he": 0, "util_flash": 0, "util_smoke": 0, "util_fire": 0, "mates_near": 0,
                      "enemies_known": 0, "known_enemy_dist": None, "since_contact": 19.9},
        "own": {"choice": "solo_peek", "wp_t0": 0.74, "wp_delta": -0.56, "survived": False, "kill": False,
                "damage": 0, "round_won": False, "contact_tick": 27072, "displacement": 102.0, "thrown": False,
                "ref_change": 61.0, "speed_at_contact": 118.0, "mate_contact": False, "mate_close": False},
        "level": level, "n": 17, "n_donk": 1, "n_pool": 49, "median_distance": 2.13,
        "choices": [{"choice": "hold", "n": 13, "share": 0.76, "wp_delta": 0.1, "ci_lo": 0.05, "ci_hi": 0.15,
                     "survived": 0.38, "kill": 0.31, "round_won": 0.69, "n_donk": 1, "few_cases": False},
                    {"choice": "solo_peek", "n": 4, "share": 0.24, "wp_delta": -0.3, "ci_lo": -0.4, "ci_hi": -0.2,
                     "survived": 0.0, "kill": 0.0, "round_won": 0.25, "n_donk": 0, "few_cases": True}],
        "avoidance": {"n": 49, "n_avoided": 40, "share": 0.82, "wp_delta": -0.01, "survived": 0.9,
                      "wp_delta_contact": -0.05, "survived_contact": 0.33},
        "suggestion": {"status": status, "n": 17, "best": "hold", "against": "others", "diff": 0.4,
                       "diff_ci": [0.3, 0.5]},
        "examples": [{"demo_id": "ref1", "round": 7, "tick": 56561, "steamid": "76561198071096426", "is_donk": False,
                      "source": "pro", "map": "nuke", "distance": 2.15, "wp_delta": 0.23, "choice": "hold",
                      "replay_player": REF_PLAYER}],
        "hindsight": {"enemies_alive": 1, "unknown_enemies": 1, "unknown_near": 1, "killer_known": False,
                      "killer_last_seen_s": 19.0},
        "seconds": 0.02,
    }
    case["items"] = rt.case_items(case)
    return case


def test_case_items_from_the_module_shape():
    keys = [i["key"] for i in sample_case()["items"]]
    assert keys[:3] == ["ref.you_did", "ref.similar", "ref.level_l3"]
    assert "ref.choice_row.own_few" in keys and "ref.suggest.vs_others" in keys
    assert keys[-1] == "hindsight.killer.last_seen"
    for lang in rt.LANGS:
        rt.render_lines(sample_case()["items"], lang)


@pytest.fixture
def api(monkeypatch, tmp_path):
    from road_to_donk.api.app import create_app
    from road_to_donk.api.routes import references as route

    calls = []
    monkeypatch.setattr(route, "match_row", lambda demo_id, player: {"map": "de_mirage"})

    def load(demo_id, player):
        calls.append((demo_id, player))
        return {"references_version": REFERENCES_VERSION, "demo_id": demo_id, "player": player, "map": "mirage",
                "ref_demos": ["ref1", "ref2"], "seconds": 1.5, "cases": [sample_case(), sample_case("L1", "no_clear")]}

    monkeypatch.setattr(rm, "load_references", load)
    return TestClient(create_app(static_dir=tmp_path), base_url="http://127.0.0.1:8502"), calls


def test_references_route(api):
    client, calls = api
    r = client.get("/api/references/own?player=jkowi")
    assert r.status_code == 200, r.text
    m = MatchReferences.model_validate(r.json())
    assert m.n_ref_demos == 2 and [c.level for c in m.cases] == ["L3", "L1"]
    assert m.cases[0].examples[0].steamid == "76561198071096426"  # steamids as strings (JS numbers lose digits)
    assert m.cases[0].items[0].key == "ref.you_did" and m.cases[0].items[-1].hindsight
    assert calls == [("own", "jkowi")]
    # the reference player has no cases and nothing is built
    r = client.get(f"/api/references/own?player={REF_PLAYER}")
    assert r.status_code == 200 and r.json()["cases"] == [] and len(calls) == 1
    assert client.get("/api/references/own?player=nobody").status_code == 422


# --- Real data -----------------------------------------------------------------------------------

def _jkowi_metas():
    try:
        return [m for m in store.all_metas() if rm.target_players(m)]
    except Exception:
        return []


@pytest.mark.skipif(not _jkowi_metas(), reason="no ingested jkowi demo in data/")
def test_real_match_references():
    meta = next(m for m in _jkowi_metas() if m["map_name"] == "de_inferno") if any(
        m["map_name"] == "de_inferno" for m in _jkowi_metas()) else _jkowi_metas()[0]
    from road_to_donk.api.routes.references import match_references

    doc = rm.load_references(meta["demo_id"], "jkowi")
    MatchReferences.model_validate(match_references(meta["demo_id"], "jkowi"))
    assert meta["demo_id"] not in doc["ref_demos"]
    deaths = rm.player_cases(meta, "jkowi")
    assert len(doc["cases"]) <= deaths.height and doc["cases"]
    for c in doc["cases"]:
        assert c["level"] in ("L1", "L2", "L3")
        assert all(e["demo_id"] != meta["demo_id"] for e in c["examples"])
        assert (c["suggestion"]["status"] == "suggest") or not c["examples"]
        assert c["decision_tick"] < c["contact_tick"] or c["decision_rule"] == "earliest"
        for lang in rt.LANGS:
            rt.render_lines(c["items"], lang)
    if meta["map_name"] == "de_inferno":  # no reference demo on Inferno: every case is cross-map
        assert {c["level"] for c in doc["cases"]} == {"L3"}

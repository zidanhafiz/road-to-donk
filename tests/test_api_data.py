"""Every API endpoint against the real processed data (data/). Skipped on a fresh clone without data.

Responses are checked against the Pydantic schemas, including the replay, which the endpoint itself
returns without per-request validation.
"""

import pytest
from fastapi.testclient import TestClient

from road_to_donk import views
from road_to_donk.api.app import create_app
from road_to_donk.api.schemas import Replay

pytestmark = pytest.mark.skipif(not views.has_data(), reason="no processed data in data/")


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(), base_url="http://127.0.0.1:8502")


@pytest.fixture(scope="module")
def matches(client):
    return client.get("/api/matches").json()["matches"]


def ok(client, url):
    r = client.get(url)
    assert r.status_code == 200, (url, r.status_code, r.text[:300])
    return r.json()


def test_players_and_lists(client, matches):
    players = ok(client, "/api/players")
    assert players[0]["default"] and {p["key"] for p in players} >= {"jkowi"}
    assert matches and all(m["result"] in ("win", "loss", "draw") for m in matches)
    assert ok(client, "/api/matches?player=donk")["matches"]
    assert client.get("/api/matches?player=nobody").status_code == 422


def test_every_match_detail_and_coach(client, matches):
    for m in matches:
        d = ok(client, f"/api/matches/{m['demo_id']}")
        assert d["match"]["demo_id"] == m["demo_id"] and d["rounds"]
        assert [x["row"] for x in d["mechanics"]][0] == "this_match"
        assert len(d["deaths"]) == (m["deaths"] or 0)
        c = ok(client, f"/api/matches/{m['demo_id']}/coach")
        assert isinstance(c["available"], bool)


def test_ghosts_and_replay(client, matches):
    demo = matches[0]["demo_id"]
    rounds = ok(client, f"/api/matches/{demo}")["rounds"]
    plain = Replay.model_validate(ok(client, f"/api/replay/{demo}/{rounds[0]['round_num']}"))
    assert plain.players and plain.frames and plain.ghost is None
    ghosts = ok(client, f"/api/matches/{demo}/ghosts")
    if ghosts:
        g = ghosts[0]
        assert ok(client, f"/api/matches/{demo}/ghosts?round={g['round_num']}")
        r = Replay.model_validate(ok(client, f"/api/replay/{demo}/{g['round_num']}?ghost_query={g['query_id']}"
                                             f"&ghost_rank={g['rank']}"))
        assert r.ghost is not None and r.ghost.demo_id == g["ghost_demo"]
        other = next(x["round_num"] for x in rounds if x["round_num"] != g["round_num"])
        assert client.get(f"/api/replay/{demo}/{other}?ghost_query={g['query_id']}").status_code == 404
    assert ok(client, "/api/matches/" + ok(client, "/api/matches?player=donk")["matches"][0]["demo_id"]
              + "/ghosts?player=donk") == []


def test_replay_page_gets_what_the_streamlit_page_got(client, matches):
    """Phase 6.3 parity: the React Replay page is fed the same data as the Streamlit Radar replay page."""
    import base64
    import json

    import polars as pl

    from road_to_donk import store
    from road_to_donk.replay import build_payload

    demo = matches[0]["demo_id"]
    ghosts = ok(client, f"/api/matches/{demo}/ghosts")
    if not ghosts:
        pytest.skip("no ghost options in the newest match")
    g = max(ghosts, key=lambda r: r["rank"])  # not just rank 1
    rnd, tick_rate = g["round_num"], store.read_meta(demo)["tick_rate"]
    start = g["first_seen_tick"] - round(3 * tick_rate)  # what both pages start from with a ghost

    api = ok(client, f"/api/replay/{demo}/{rnd}?start={start}&ghost_query={g['query_id']}&ghost_rank={g['rank']}")
    row = next(r for r in views.ghost_rows(demo, "jkowi") if r["query_id"] == g["query_id"] and r["rank"] == g["rank"])
    old = json.loads(json.dumps(build_payload(demo, rnd, "jkowi", start, ghost=row)))  # Streamlit's payload
    radar, radar_lower = old.pop("radar"), old.pop("radar_lower")
    assert api.pop("has_lower") == (radar_lower is not None)
    assert api == old

    # radar images: the same PNG bytes the Streamlit player embedded
    png = client.get(f"/api/maps/{old['map']}/radar.png")
    assert png.content == base64.b64decode(radar)
    if radar_lower:
        assert client.get(f"/api/maps/{old['map']}/radar.png?lower=true").content == base64.b64decode(radar_lower)

    # round picker: Streamlit listed rounds.parquet without knife rounds
    detail = ok(client, f"/api/matches/{demo}")
    knife_free = pl.read_parquet(store.demo_dir(demo) / "rounds.parquet").filter(~pl.col("is_knife_round"))
    assert [r["round_num"] for r in detail["rounds"]] == knife_free["round_num"].to_list()

    # death captions: Streamlit showed every death of the player in the round, with killer and tags
    D = views.deaths().filter((pl.col("demo_id") == demo) & (pl.col("player") == "jkowi"))
    want = sorted((r["round_num"], r["killer"] or r["killer_weapon"], tuple(r["tags"])) for r in D.iter_rows(named=True))
    got = sorted((d["round"], d["killer"] or d["killer_weapon"], tuple(d["tags"])) for d in detail["deaths"])
    assert got == want


def test_not_found_and_unknown_ids(client, matches):
    demo = matches[0]["demo_id"]
    donk_only = next(m["demo_id"] for m in ok(client, "/api/matches?player=donk")["matches"]
                     if m["demo_id"] not in {x["demo_id"] for x in matches})
    for url in [f"/api/matches/nope", f"/api/matches/{donk_only}",  # exists, but not for jkowi
                f"/api/matches/{demo}/coach?player=donk" if demo != donk_only else "/api/matches/nope/coach",
                f"/api/replay/{demo}/999", "/api/replay/..%2F..%2Fdata/1", f"/api/replay/{demo}/1?ghost_query=x"]:
        assert client.get(url).status_code == 404, url


def test_radar_images(client):
    r = client.get("/api/maps/de_nuke/radar.png?lower=true")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG"
    assert "max-age" in r.headers["cache-control"]
    for url in ["/api/maps/de_mirage/radar.png?lower=true", "/api/maps/nope/radar.png",
                "/api/maps/..%2F..%2Fsecret/radar.png"]:
        assert client.get(url).status_code == 404, url


def test_progress_benchmark_faceit(client):
    p = ok(client, "/api/progress")
    assert p["matches"] and set(p["donk"]["death_tag_pct"]) == set(p["matches"][0]["death_tag_pct"])
    b = ok(client, "/api/benchmark")
    assert {g["group"] for g in b["mechanics"]} >= {"jkowi", "donk FACEIT"} and b["maps"]
    f = ok(client, f"/api/benchmark?map={b['maps'][0]}&weapon=rifle&appear=crosshair")
    assert f["maps"] == b["maps"]
    assert client.get("/api/benchmark?weapon=knife").status_code == 422
    fc = ok(client, "/api/faceit")
    assert isinstance(fc["configured"], bool) and isinstance(fc["elo"], list)

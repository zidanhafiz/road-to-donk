"""Every API endpoint against the real processed data (data/). Skipped on a fresh clone without data.

Responses are checked against the Pydantic schemas, including the replay, which the endpoint itself
returns without per-request validation.
"""

import pytest
from fastapi.testclient import TestClient

from road_to_donk import review_text, views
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
        # G9a: costliest first, deaths without a win probability last; the summary agrees with the list
        assert [x["cost_rank"] for x in d["deaths"]] == list(range(1, len(d["deaths"]) + 1))
        lost = [x["wp_lost"] for x in d["deaths"]]
        costed = [v for v in lost if v is not None]
        assert costed == sorted(costed, reverse=True) and lost[:len(costed)] == costed
        ds = d["death_summary"]
        assert ds["deaths_with_wp"] == len(costed)
        assert [c["cost_rank"] for c in ds["costliest"]] == list(range(1, min(3, len(costed)) + 1))
        assert sorted(x["rank"] for x in d["deaths"]) == list(range(1, len(d["deaths"]) + 1))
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


def test_replay_fog_of_war(client, matches):
    """Fog per enemy and frame for target players (pairs table); the states agree with the positions."""
    demo = matches[0]["demo_id"]
    rnd = ok(client, f"/api/matches/{demo}")["rounds"][0]["round_num"]
    P = Replay.model_validate(ok(client, f"/api/replay/{demo}/{rnd}"))
    assert P.fog is not None and P.fog.viewer == next(p.sid for p in P.players if p.target)
    me = next(p for p in P.players if p.target)
    enemies = {p.sid: p for p in P.players if p.team != me.team}
    assert {e.sid for e in P.fog.enemies} == set(enemies)
    for e in P.fog.enemies:
        assert len(e.states) == len(P.frames) and set(e.states) <= set("0123")
        pos = enemies[e.sid].pos
        assert all(pos[i] is not None for i, s in enumerate(e.states) if s != "0")  # known enemies are alive
        starts = [int(m[0]) for m in e.memory]
        assert starts == sorted(starts) and all(e.states[i] == "1" for i in starts)
        assert all(e.states[i] != "1" or any(s <= i for s in starts) for i in range(len(e.states)))


def test_review_endpoints(client, matches):
    from road_to_donk.api.schemas import MatchReviewSummary, RoundReview

    demo = matches[0]["demo_id"]
    rounds = ok(client, f"/api/matches/{demo}")["rounds"]
    S = MatchReviewSummary.model_validate(ok(client, f"/api/review/{demo}"))
    assert [r.round for r in S.rounds] == [r["round_num"] for r in rounds]
    assert sum(S.labels.values()) == sum(sum(r.labels.values()) for r in S.rounds)
    for r in rounds[:6]:
        R = RoundReview.model_validate(ok(client, f"/api/review/{demo}/{r['round_num']}"))
        assert R.side == r["side"] and R.result == r["result"]
        assert R.steps[0].event == "freeze_end" and R.steps[-1].event == "round_end"
        assert R.steps[-1].wp == (1.0 if r["result"] == "win" else 0.0)
        assert [s.tick for s in R.steps] == sorted(s.tick for s in R.steps)
        assert all(0.0 <= s.wp <= 1.0 for s in R.steps)
        assert [m.idx for m in R.moments] == list(range(len(R.moments)))
        summary = next(x for x in S.rounds if x.round == r["round_num"])
        assert summary.moments == len(R.moments)
        assert (summary.decisive.idx if summary.decisive else None) == R.decisive_idx
        # G7 texts: the round card starts with its header, every moment has a headline, all keys render
        head = R.card[0]
        assert head.key == "round.header" and head.params["round"] == r["round_num"] and head.params["side"] == r["side"]
        assert head.params["result"] == ("won" if r["result"] == "win" else "lost")
        assert (R.decisive_idx is not None) == any(i.key == "round.decisive" for i in R.card)
        for m in R.moments:
            assert m.text and m.text[0].key.startswith("moment.")
            hs = [i.hindsight for i in m.text]
            assert hs == sorted(hs)  # hindsight last
        for item in [*R.card, *(i for m in R.moments for i in m.text)]:
            assert item.key in review_text.TEMPLATES and set(item.params) == set(review_text.TEMPLATES[item.key])
            assert review_text.render(item.model_dump(), "id")
        # the eval bar after a kill or death of the player is that moment's wp_after
        for m in R.moments:
            if m.type in ("kill", "death") and m.wp_after is not None and not m.after_round_end:
                assert any(s.tick == m.tick and abs(s.wp - m.wp_after) < 1e-3 for s in R.steps), (r, m)
    assert ok(client, f"/api/review/{demo}/{rounds[0]['round_num']}?player=jkowi")
    for url in [f"/api/review/{demo}/999", "/api/review/nope", "/api/review/nope/1", f"/api/review/{demo}/1?player=x"]:
        assert client.get(url).status_code in (404, 422), url


def test_references_endpoint(client, matches):
    from road_to_donk.api.schemas import MatchReferences

    demo = matches[0]["demo_id"]
    m = MatchReferences.model_validate(ok(client, f"/api/references/{demo}"))
    assert m.demo_id == demo and m.player == "jkowi" and m.n_ref_demos > 0
    for c in m.cases:
        assert c.items and c.items[0].key == "ref.you_did"
        assert [i.hindsight for i in c.items] == sorted(i.hindsight for i in c.items)  # hindsight last
        assert all(e.demo_id != demo for e in c.examples)
    for url in ["/api/references/nope", f"/api/references/{demo}?player=x"]:
        assert client.get(url).status_code in (404, 422), url


def test_replay_page_sources(client, matches):
    """The Replay page's pickers and captions show what the data holds (the Streamlit page's sources,
    checked for parity in Phase 6.3): rounds without knife rounds, every death with killer and tags."""
    import polars as pl

    from road_to_donk import store

    demo = matches[0]["demo_id"]
    detail = ok(client, f"/api/matches/{demo}")
    knife_free = pl.read_parquet(store.demo_dir(demo) / "rounds.parquet").filter(~pl.col("is_knife_round"))
    assert [r["round_num"] for r in detail["rounds"]] == knife_free["round_num"].to_list()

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


def test_every_match_stats(client, matches):
    """Phase 9 Mechanics tabs: rows in order, this match first; kills and deaths agree with the match list."""
    for player in ("jkowi", "donk"):
        ms = matches if player == "jkowi" else ok(client, "/api/matches?player=donk")["matches"]
        for m in ms:
            s = ok(client, f"/api/matches/{m['demo_id']}/stats?player={player}")
            rows = [r["row"] for r in s["rows"]]
            assert rows[0] == "this_match" and rows == sorted(rows, key=["this_match", "other_matches", "donk_faceit_map",
                                                                          "donk_faceit", "donk_pro"].index)
            me = s["rows"][0]
            assert me["matches"] == 1 and me["rounds"] == m["rounds_won"] + m["rounds_lost"], m["demo_id"]
            assert (me["kills"], me["deaths"]) == (m["kills"] or 0, m["deaths"] or 0), m["demo_id"]
            assert s["compare_row"] in ("donk_faceit_map", "donk_faceit")
    assert client.get(f"/api/matches/{matches[0]['demo_id']}/stats?player=donk").status_code == 404

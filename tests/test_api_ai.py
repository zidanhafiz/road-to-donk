"""Phase 7 G8 endpoints: settings, and paid generation refused without the mode or the confirmation.
The client is a fake; nothing here calls the Anthropic API."""

import pytest
from fastapi.testclient import TestClient

from road_to_donk import review_ai as ra, views
from road_to_donk.api.app import create_app
from road_to_donk.api.routes import ai as ai_routes
from test_review_ai import FakeClient, _summary, game  # noqa: F401  (fixture)


@pytest.fixture
def client(game, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ai_routes, "match_row", lambda demo_id, player: {"demo_id": demo_id})
    monkeypatch.setattr(ra, "has_key", lambda: True)
    fake = FakeClient(_summary(), ra.RoundExplanation(summary="s", moments=[], takeaway="t", hindsight=[]))
    fake.outputs = [_summary()]
    monkeypatch.setattr(ra, "_client", lambda: fake)
    c = TestClient(create_app(), base_url="http://127.0.0.1:8502")
    c.fake = fake
    return c


def _mode(client, mode, model="claude-haiku-5-5"):
    r = client.put("/api/settings/ai", json={"mode": mode, "model": model})
    assert r.status_code == 200, r.text
    return r.json()


def test_settings_default_off_and_put(client):
    s = client.get("/api/settings/ai").json()
    assert s["mode"] == "off" and s["modes"] == ["off", "match_summary", "round_on_demand"]
    assert s["available"] is True and "claude-haiku-5-5" in s["models"]
    assert _mode(client, "match_summary")["mode"] == "match_summary"
    assert client.get("/api/settings/ai").json()["model"] == "claude-haiku-5-5"
    assert client.put("/api/settings/ai", json={"mode": "always", "model": "claude-haiku-5-5"}).status_code == 422
    assert client.put("/api/settings/ai", json={"mode": "off", "model": "gpt"}).status_code == 422


def test_get_is_free_and_shows_the_estimate(client):
    s = client.get("/api/ai/d1/summary?lang=en").json()
    assert (s["mode"], s["allowed"], s["result"]) == ("off", False, None)
    assert s["estimate"]["usd"] > 0 and s["estimate"]["method"] == "chars"
    r = client.get("/api/ai/d1/rounds/1?lang=id").json()
    assert r["round"] == 1 and r["result"] is None
    assert client.get("/api/ai/d1/rounds/9").status_code == 404
    assert not client.fake.requests and not client.fake.beta_requests


def test_paid_calls_refused_when_off_without_confirmation_or_key(client, monkeypatch):
    assert client.post("/api/ai/d1/summary", json={"confirm": True}).status_code == 403  # mode off
    _mode(client, "match_summary")
    assert client.post("/api/ai/d1/summary", json={"confirm": False}).status_code == 400
    assert client.post("/api/ai/d1/rounds/1", json={"confirm": True}).status_code == 403  # needs round_on_demand
    monkeypatch.setattr(ra, "has_key", lambda: False)
    assert client.post("/api/ai/d1/summary", json={"confirm": True}).status_code == 409
    assert not client.fake.requests and not client.fake.beta_requests


def test_summary_is_made_once_then_served_from_the_cache(client):
    _mode(client, "match_summary")
    s = client.post("/api/ai/d1/summary?lang=en", json={"confirm": True}).json()
    assert s["result"]["passed"] and s["result"]["result"]["summary"].startswith("You lost round 1")
    assert s["result"]["model"] == "claude-haiku-5-5" and s["result"]["via"] == "direct" and not s["result"]["stale"]
    assert s["result"]["input_tokens"] == 1300  # uncached + cache write + cache read
    assert len(client.fake.requests) == 1
    assert client.get("/api/ai/d1/summary?lang=en").json()["result"]["passed"]
    client.post("/api/ai/d1/summary?lang=en", json={"confirm": True})  # cached: not paid again
    assert len(client.fake.requests) == 1
    client.post("/api/ai/d1/summary?lang=en", json={"confirm": True, "force": True})
    assert len(client.fake.requests) == 2
    assert client.get("/api/ai/d1/summary?lang=id").json()["result"] is None  # another language


def test_round_explanation_with_round_on_demand(client):
    _mode(client, "round_on_demand")
    client.fake.outputs = [ra.RoundExplanation(summary="60% → 20%.", moments=[ra.MomentNote(idx=1, explanation="x")],
                                               takeaway="t", hindsight=[])]
    r = client.post("/api/ai/d1/rounds/1?lang=en", json={"confirm": True}).json()
    assert r["round"] == 1 and r["result"]["passed"] and r["result"]["result"]["moments"][0]["idx"] == 1
    assert client.get("/api/ai/d1/rounds/2?lang=en").json()["result"] is None
    assert len(client.fake.requests) == 1


def test_api_error_is_reported_not_raised(client, monkeypatch):
    _mode(client, "match_summary")

    def boom(**kw):
        raise RuntimeError("the model refused")
    client.fake.messages.parse = boom
    r = client.post("/api/ai/d1/summary", json={"confirm": True})
    assert r.status_code == 502 and "refused" in r.json()["detail"]
    assert not ra.lock.locked()


@pytest.mark.skipif(not views.has_data(), reason="no processed data in data/")
def test_real_data_get_endpoints(monkeypatch, tmp_path):
    from road_to_donk import config

    monkeypatch.setattr(config, "AI_DIR", tmp_path / "ai")
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")
    c = TestClient(create_app(), base_url="http://127.0.0.1:8502")
    demo_id = views.match_table("jkowi")["demo_id"][0]
    s = c.get(f"/api/ai/{demo_id}/summary").json()
    assert s["mode"] == "off" and s["result"] is None and s["estimate"]["input_tokens"] > 1000
    rn = views.round_table(demo_id, "jkowi")["round_num"][0]
    assert c.get(f"/api/ai/{demo_id}/rounds/{rn}?lang=id").status_code == 200

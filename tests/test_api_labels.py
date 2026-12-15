"""Death tag labels API (Phase 7 G0): GET/PUT /api/matches/{demo_id}/labels, on synthetic deaths."""

import polars as pl
import pytest
from fastapi.testclient import TestClient

from road_to_donk import labels, views
from road_to_donk.api.app import create_app

DEMO = "demo_a"


def deaths_df():
    return pl.DataFrame({
        "demo_id": [DEMO] * 3, "player": ["jkowi"] * 3, "round_num": [3, 7, 12],
        "death_tick": [5000, 20000, 41000],
        "tags": [["moving_shot", "not_traded"], ["crossfire"], []],
    }, schema_overrides={"round_num": pl.Int32, "death_tick": pl.Int32})


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(labels, "DEATH_TAGS_FILE", tmp_path / "labels" / "death_tags.csv")
    monkeypatch.setattr(views, "has_data", lambda: True)
    monkeypatch.setattr(views, "match_table", lambda player="jkowi": pl.DataFrame({"demo_id": [DEMO]}))
    monkeypatch.setattr(views, "deaths", lambda: deaths_df())
    return TestClient(create_app(static_dir=tmp_path / "no-build"), base_url="http://127.0.0.1:8502")


def test_api_get_and_put(client):
    url = f"/api/matches/{DEMO}/labels"
    assert client.get(url).json() == []
    r = client.put(url, json={"labels": [
        {"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": "wrong", "note": "standing still"},
        {"round_num": 7, "death_tick": 20000, "tag": "crossfire", "verdict": "correct"},
    ]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [(x["tag"], x["verdict"], x["note"]) for x in body] == [
        ("moving_shot", "wrong", "standing still"), ("crossfire", "correct", None)]
    assert client.get(url).json() == body
    r = client.put(url, json={"labels": [{"round_num": 7, "death_tick": 20000, "tag": "crossfire", "verdict": None}]})
    assert [x["tag"] for x in r.json()] == ["moving_shot"]


@pytest.mark.parametrize("item, status", [
    ({"round_num": 3, "death_tick": 4999, "tag": "moving_shot", "verdict": "wrong"}, 422),  # no such death
    ({"round_num": 3, "death_tick": 5000, "tag": "crossfire", "verdict": "wrong"}, 422),  # tag not on it
    ({"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": "maybe"}, 422),  # schema
    ({"round_num": 3, "death_tick": 5000, "tag": "moving_shot"}, 422),  # verdict is required (null clears)
])
def test_api_refuses_bad_labels(client, item, status):
    r = client.put(f"/api/matches/{DEMO}/labels", json={"labels": [item]})
    assert r.status_code == status
    assert not labels.DEATH_TAGS_FILE.exists()


def test_api_unknown_match_and_guards(client):
    assert client.get("/api/matches/nope/labels").status_code == 404
    item = {"round_num": 3, "death_tick": 5000, "tag": "moving_shot", "verdict": "correct"}
    assert client.put("/api/matches/nope/labels", json={"labels": [item]}).status_code == 404
    assert client.put(f"/api/matches/{DEMO}/labels", json={"labels": []}).status_code == 422
    # Writes follow the app's cross-site guard like every other unsafe method
    assert client.put(f"/api/matches/{DEMO}/labels", json={"labels": [item]},
                      headers={"origin": "https://evil.example"}).status_code == 403

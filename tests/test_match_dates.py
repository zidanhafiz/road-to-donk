"""Match dates entered by hand (match_dates.py) and PUT /api/matches/{demo_id}/date."""

from datetime import datetime, timezone

import polars as pl
import pytest
from fastapi.testclient import TestClient

from road_to_donk import match_dates, store, views
from road_to_donk.api.app import create_app

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


def matches_df():
    """Three jkowi matches downloaded in one batch (same file time) and one donk match."""
    return pl.DataFrame({
        "demo_id": ["a", "b", "c", "d"], "player": ["jkowi", "jkowi", "jkowi", "donk"],
        "started_at": [None, None, "2026-12-10T18:00:00+00:00", None],
        "build_num": [10955, 10955, 10955, 10955],
        "file_time": ["2026-12-15T05:50:00+00:00", "2026-12-15T05:51:00+00:00", "2026-12-15T05:52:00+00:00",
                      "2026-12-01T10:00:00+00:00"],
        "match_no": [9, 9, 9, 9],  # stale numbers from an older matches.parquet are replaced
    }, schema_overrides={"started_at": pl.String})


@pytest.mark.parametrize("value, stored", [
    ("2026-12-14T21:30:00+07:00", "2026-12-14T14:30:00+00:00"),  # converted to UTC
    ("2026-12-14T14:30:00Z", "2026-12-14T14:30:00+00:00"),
    (" 2026-12-14T14:30:15.250+00:00 ", "2026-12-14T14:30:15+00:00"),
])
def test_parse_played_at(value, stored):
    assert match_dates.parse_played_at(value, NOW) == stored


@pytest.mark.parametrize("value", [
    "2026-12-14T21:30:00",  # no time zone: ambiguous
    "14/12/2026 21:30",
    "2023-01-01T12:00:00Z",  # before CS2
    "2026-12-18T12:00:00Z",  # future
])
def test_parse_played_at_refuses(value):
    with pytest.raises(match_dates.MatchDateError):
        match_dates.parse_played_at(value, NOW)


def test_set_and_clear(tmp_path):
    f = tmp_path / "labels" / "match_dates.csv"
    assert match_dates.read(f) == {}
    assert match_dates.set_date("b", "2026-12-14T21:30:00+07:00", f, NOW) == "2026-12-14T14:30:00+00:00"
    match_dates.set_date("a", "2026-12-13T20:00:00+07:00", f, NOW)
    assert match_dates.read(f) == {"a": "2026-12-13T13:00:00+00:00", "b": "2026-12-14T14:30:00+00:00"}
    assert f.read_text().splitlines()[1].startswith("a,")  # sorted by demo_id
    match_dates.set_date("b", "2026-12-14T22:00:00+07:00", f, NOW)  # replaced, not added
    assert match_dates.read(f)["b"] == "2026-12-14T15:00:00+00:00"
    assert match_dates.set_date("b", None, f, NOW) is None
    assert match_dates.read(f) == {"a": "2026-12-13T13:00:00+00:00"}


def test_refused_date_writes_nothing(tmp_path):
    f = tmp_path / "match_dates.csv"
    with pytest.raises(match_dates.MatchDateError):
        match_dates.set_date("a", "yesterday", f, NOW)
    assert not f.exists()
    assert match_dates.set_date("a", None, f, NOW) is None  # clearing a match without a date
    assert not f.exists()


def test_with_dates_defaults_to_estimate_and_faceit():
    X = match_dates.with_dates(matches_df(), {})
    rows = {r["demo_id"]: r for r in X.to_dicts()}
    assert rows["a"]["played_at"] == "2026-12-15T05:50:00+00:00"
    assert (rows["a"]["date_source"], rows["a"]["date_known"]) == ("estimate", False)
    assert (rows["c"]["date_source"], rows["c"]["date_known"]) == ("faceit", True)
    # FACEIT start 10 Dec is older than the downloads of a and b
    assert [rows[k]["match_no"] for k in "cab"] == [1, 2, 3]
    assert rows["d"]["match_no"] == 1  # numbered per player


def test_entered_date_wins_and_reorders():
    X = match_dates.with_dates(matches_df(), {"b": "2026-12-09T12:00:00+00:00", "c": "2026-12-12T12:00:00+00:00"})
    rows = {r["demo_id"]: r for r in X.to_dicts()}
    assert rows["c"]["played_at"] == "2026-12-12T12:00:00+00:00"  # entered beats FACEIT
    assert (rows["b"]["date_source"], rows["b"]["date_known"]) == ("manual", True)
    assert [rows[k]["match_no"] for k in "bca"] == [1, 2, 3]
    assert "manual_at" not in X.columns


def test_with_dates_empty():
    assert match_dates.with_dates(pl.DataFrame(), {}).is_empty()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(match_dates, "DATES_FILE", tmp_path / "labels" / "match_dates.csv")
    monkeypatch.setattr(views, "has_data", lambda: True)

    def table(player="jkowi"):  # the real chain: load_matches() -> with_dates(), minus the metrics
        X = match_dates.with_dates(matches_df()).filter(pl.col("player") == player)
        return X.with_columns(
            pl.lit("faceit").alias("source"), pl.lit("mirage").alias("map"), pl.lit(None, pl.String).alias("faceit_match_id"),
            pl.lit(None, pl.String).alias("faceit_url"), pl.lit(24).alias("rounds"), pl.lit(13).alias("rounds_won"),
            pl.lit(11).alias("rounds_lost"), pl.lit("win").alias("result"),
            *[pl.lit(None, pl.Float64).alias(c) for c in ("kills", "deaths", "engaged", "xh_deg", "ttd_ms", "acc_pct",
                                                          "duel_win_pct", "top_tag_n")],
            pl.lit(None, pl.String).alias("top_tag"),
        ).sort("match_no", descending=True)

    monkeypatch.setattr(views, "match_table", table)
    monkeypatch.setattr(views, "recent_form", lambda player="jkowi": None)
    return TestClient(create_app(static_dir=tmp_path / "no-build"), base_url="http://127.0.0.1:8502")


def test_api_set_and_clear_date(client):
    r = client.put("/api/matches/b/date", json={"played_at": "2026-12-09T19:00:00+07:00"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["played_at"], body["date_source"], body["date_known"], body["match_no"]) == (
        "2026-12-09T12:00:00+00:00", "manual", True, 1)
    nos = {m["demo_id"]: m["match_no"] for m in client.get("/api/matches").json()["matches"]}
    assert nos == {"b": 1, "c": 2, "a": 3}
    r = client.put("/api/matches/b/date", json={"played_at": None})
    assert (r.json()["date_source"], r.json()["played_at"]) == ("estimate", "2026-12-15T05:51:00+00:00")


@pytest.mark.parametrize("demo_id, body, status", [
    ("b", {"played_at": "2026-12-09T19:00:00"}, 422),  # no time zone
    ("b", {"played_at": "2099-01-01T00:00:00Z"}, 422),  # future
    ("b", {}, 422),  # played_at is required (null clears)
    ("nope", {"played_at": "2026-12-09T12:00:00Z"}, 404),
])
def test_api_refuses_bad_dates(client, demo_id, body, status):
    assert client.put(f"/api/matches/{demo_id}/date", json=body).status_code == status
    assert not match_dates.DATES_FILE.exists()


def test_cache_follows_entered_dates(tmp_path, monkeypatch):
    """views caches are keyed by data_version(): entering a date must change it."""
    monkeypatch.setattr(match_dates, "DATES_FILE", tmp_path / "match_dates.csv")
    before = views.data_version()
    match_dates.set_date("a", "2026-12-09T12:00:00Z")
    assert views.data_version() != before


def test_load_matches_applies_dates(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(match_dates, "DATES_FILE", tmp_path / "match_dates.csv")
    matches_df().drop("match_no").write_parquet(tmp_path / "matches.parquet")
    match_dates.set_date("a", "2026-12-01T12:00:00Z")
    X = store.load_matches().filter(pl.col("player") == "jkowi").sort("match_no")
    assert X["demo_id"].to_list() == ["a", "c", "b"]

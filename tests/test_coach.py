"""Input AI coach: hanya angka dari ringkasan match, tanpa nama pemain lain, JSON valid."""

import json

import pytest

from road_to_donk import coach


@pytest.fixture
def summary(monkeypatch):
    s = {
        "demo_id": "abcd1234", "player": "jkowi", "map": "mirage", "source": "faceit", "match_no": 3,
        "playdemo": "1-abcd1234-xxxx", "rounds_won": 13, "rounds_lost": 9, "kills": 20, "deaths": 2,
        "mechanics": [{"pembanding": "Match ini", "engaged": 30, "xh_med_deg": 2.5}],
        "death_tags": [{"tag": "moving_shot", "match_ini": "1/2", "pct_match_ini": 50}],
        "death_list": [
            {"rank": 1, "round": 4, "time": "0:31", "side": "CT", "killer": "SomeEnemyNick",
             "killer_weapon": "ak47", "headshot": True, "kill_type": "enemy", "tags": ["moving_shot"],
             "priority": 3, "note": "tembakan terakhir 120 u/s (m4a1)", "goto_tick": 5000},
            {"rank": 2, "round": 9, "time": "1:02", "side": "T", "killer": None,
             "killer_weapon": "planted_c4", "headshot": False, "kill_type": "world", "tags": [],
             "priority": 0, "note": "world", "goto_tick": 9000},
        ],
    }
    monkeypatch.setattr(coach, "match_summary", lambda demo_id, player: s)
    return s


def test_no_other_player_names(summary):
    out = coach.coach_input_json("abcd1234")
    assert "SomeEnemyNick" not in out
    assert all("killer" not in d for d in json.loads(out)["deaths"])


def test_numbers_pass_through(summary):
    c = coach.coach_input("abcd1234")
    assert c["match"]["score"] == "13-9"
    assert c["mechanics"] == summary["mechanics"]
    assert [d["goto_tick"] for d in c["deaths"]] == [5000, 9000]
    assert set(c["definitions"]["death_tags"]) == set(coach.TAG_DEFS)


def test_nan_rejected(summary):
    summary["mechanics"][0]["xh_med_deg"] = float("nan")
    with pytest.raises(ValueError):
        coach.coach_input_json("abcd1234")

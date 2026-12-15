from pathlib import Path

import pytest

from road_to_donk.parse import demo_id_from_path, detect_source


@pytest.mark.parametrize(
    "name, expected",
    [
        ("1-364184f1-3dce-46fa-bb03-e4033a037ce8-1-1.dem", "364184f1"),
        ("1-364184f1-3dce-46fa-bb03-e4033a037ce8-1-1.dem.zst", "364184f1"),
        ("spirit-vs-furia-m1-ancient.dem", "spirit-vs-furia-m1-ancient"),
        ("Spirit vs FURIA M2.dem", "spirit-vs-furia-m2"),
    ],
)
def test_demo_id(name, expected):
    assert demo_id_from_path(Path("demos") / name) == expected


def test_detect_source():
    assert detect_source({"server_name": "FACEIT.com register to play here"}) == "faceit"
    assert detect_source({"server_name": "BLAST.tv Premier CS2 Server"}) == "pro"


def test_faceit_match_id():
    from road_to_donk.faceit import faceit_match_id

    assert faceit_match_id("1-364184f1-3dce-46fa-bb03-e4033a037ce8-1-1.dem.zst") == "1-364184f1-3dce-46fa-bb03-e4033a037ce8"
    assert faceit_match_id("demos/pro/spirit-vs-furia-m1-ancient.dem") is None


def test_faceit_match_summary_from_player_side():
    from road_to_donk.faceit import match_summary

    raw = {
        "started_at": 1765700000, "finished_at": 1765702000,
        "teams": {"faction1": {"roster": [{"nickname": "someone"}]},
                  "faction2": {"roster": [{"nickname": "JKOWI"}]}},
        "results": {"winner": "faction2", "score": {"faction1": 9, "faction2": 13}},
        "voting": {"map": {"pick": ["de_mirage"]}},
        "faceit_url": "https://www.faceit.com/{lang}/cs2/room/1-abc",
    }
    s = match_summary(raw, "jkowi")
    assert s["my_score"] == 13 and s["their_score"] == 9 and s["won"] is True
    assert s["map"] == "de_mirage" and s["faceit_url"].endswith("/en/cs2/room/1-abc")
    assert s["started_at"].startswith("2025-")

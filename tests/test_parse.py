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

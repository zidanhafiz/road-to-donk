from road_to_donk.importer import pro_demo_name
from road_to_donk.parse import demo_id_from_path
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "archive, member, expected",
    [
        ("pgl-masters-bucharest-2026-spirit-vs-furia-bo3-X0JMy3EQtOQXJWQ36LN2Ww.rar",
         "spirit-vs-furia-m3-mirage.dem", "pgl-masters-bucharest-2026_spirit-vs-furia-m3-mirage.dem"),
        ("esports-world-cup-2026-fut-vs-spirit-bo5-MuiKCi8gawBtTubmSFrxLN.rar",
         "fut-vs-spirit-m4-nuke.dem", "esports-world-cup-2026_fut-vs-spirit-m4-nuke.dem"),
        ("blast-rivals-2026-season-2-spirit-vs-g2-bo3-_xom0Gp1BTcvL2TIoylxPg.rar",
         "spirit-vs-g2-m1-mirage.dem", "blast-rivals-2026-season-2_spirit-vs-g2-m1-mirage.dem"),
        ("pgl-masters-bucharest-2026-spirit-vs-natus-vincere-bo3-0eFUVoPIe6B-OrB0vyih9b.rar",
         "spirit-vs-natus-vincere-m3-anubis.dem", "pgl-masters-bucharest-2026_spirit-vs-natus-vincere-m3-anubis.dem"),
        # nama map di arsip tidak mengikuti pola: buang -boN-<hash> saja
        ("some-event-2026-a-vs-b-bo3-abc123.rar", "map1.dem", "some-event-2026-a-vs-b_map1.dem"),
    ],
)
def test_pro_demo_name(archive, member, expected):
    assert pro_demo_name(archive, member) == expected


def test_same_map_name_in_two_events_gets_different_demo_ids():
    a = pro_demo_name("pgl-major-singapore-2026-furia-vs-spirit-bo3-x.rar", "spirit-vs-furia-m3-mirage.dem")
    b = pro_demo_name("pgl-masters-bucharest-2026-spirit-vs-furia-bo3-y.rar", "spirit-vs-furia-m3-mirage.dem")
    assert demo_id_from_path(Path(a)) != demo_id_from_path(Path(b))

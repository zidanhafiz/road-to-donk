from road_to_donk.match_report import death_facts, note_text


def test_death_facts_are_data_and_note_is_built_from_them():
    r = {"lost_first_sight": True, "first_seen_tick": 1000, "killer_first_seen_tick": 1035,
         "seen_from_edge": False, "moving_shot": True, "last_shot_speed": 143.6, "last_shot_weapon": "ak47",
         "crossfire": True, "crossfire_viewers": 2, "flashed": True, "flashed_by": "team",
         "not_traded": True, "teammates_alive": 3, "kill_type": "enemy", "death_tick": 1100}
    f = death_facts(r, 64)
    assert f == {"saw_first_s": 0.55, "last_shot_speed": 144, "last_shot_weapon": "ak47", "crossfire_viewers": 2,
                 "flashed_by": "team", "teammates_alive": 3}
    assert note_text(death_facts(r, 64), r.get("kill_type")) == ("kamu lihat 0.55 dtk lebih dulu; tembakan terakhir 144 u/s (ak47); "
                                 "2 musuh melihatmu; kena flash rekan; tidak di-trade (3 rekan hidup)")


def test_unseen_killer_and_untagged_deaths():
    r = {"seen_from_edge": True, "engagement_id": None, "first_seen_tick": None, "killer_first_seen_tick": 900,
         "death_tick": 1028, "kill_type": "enemy"}
    f = death_facts(r, 64)
    assert f == {"killer_never_seen": True, "killer_watched_s": 2.0}
    assert note_text(f, "enemy") == "pembunuh tidak pernah terlihat (dia melihatmu 2.0 dtk)"
    assert note_text({}, "enemy") == "kalah duel tanpa tag (cek aim/posisi di demo)"
    assert note_text({}, "world") == "world"
    assert note_text({"seen_first_s": 0.2}, "enemy") == "dia lihat kamu 0.20 dtk lebih dulu"

"""Input AI coach: hanya angka dari ringkasan match, tanpa nama pemain lain, JSON valid."""

import json

import pytest

from road_to_donk import coach


@pytest.fixture
def summary(monkeypatch):
    s = {
        "demo_id": "abcd1234", "player": "jkowi", "map": "mirage", "source": "faceit", "match_no": 3,
        "playdemo": "1-abcd1234-xxxx", "rounds_won": 13, "rounds_lost": 9, "kills": 20, "deaths": 2,
        "mechanics": [{"row": "this_match", "engaged": 30, "xh_med_deg": 2.5}],
        "death_tags": [{"tag": "moving_shot", "n_this": 1, "deaths_this": 2, "pct_this": 50,
                        "pct_other_matches": None, "pct_donk_faceit": None}],
        "death_list": [
            {"rank": 1, "round": 4, "time": "0:31", "side": "CT", "killer": "SomeEnemyNick",
             "killer_weapon": "ak47", "headshot": True, "kill_type": "enemy", "tags": ["moving_shot"],
             "priority": 3, "facts": {"last_shot_speed": 120, "last_shot_weapon": "m4a1"}, "goto_tick": 5000},
            {"rank": 2, "round": 9, "time": "1:02", "side": "T", "killer": None,
             "killer_weapon": "planted_c4", "headshot": False, "kill_type": "world", "tags": [],
             "priority": 0, "facts": {}, "goto_tick": 9000},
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
    assert (c["match"]["result"], c["match"]["rounds_won"], c["match"]["rounds_lost"]) == ("menang", 13, 9)
    # structured summary -> Indonesian shape the prompt refers to (labels, match_ini, note)
    assert c["mechanics"] == [{"pembanding": "Match ini", "engaged": 30, "xh_med_deg": 2.5}]
    assert c["death_tags"][0]["match_ini"] == "1/2" and c["death_tags"][0]["pct_kamu_biasanya"] is None
    assert [d["note"] for d in c["deaths"]] == ["tembakan terakhir 120 u/s (m4a1)", "world"]
    assert all("facts" not in d for d in c["deaths"])
    assert [d["goto_tick"] for d in c["deaths"]] == [5000, 9000]
    assert set(c["definitions"]["death_tags"]) == set(coach.TAG_DEFS)


def test_nan_rejected(summary):
    summary["mechanics"][0]["xh_med_deg"] = float("nan")
    with pytest.raises(ValueError):
        coach.coach_input_json("abcd1234")


def _mistake(title, **kw):
    base = dict(title=title, explanation="xh 2.5 derajat", evidence_metrics=["xh_med_deg"],
                evidence_tags=["moving_shot"], death_ranks=[1])
    return coach.Mistake(**(base | kw))


def _review(**kw):
    base = dict(
        summary="Match oke, skor 13-9.",
        mistakes=[_mistake(f"k{i}") for i in range(3)],
        moments=[coach.Moment(death_rank=1, round=4, goto_tick=5000, what_to_watch="lihat crosshair")],
        drills=[coach.Drill(name="dm", how="20 menit, 3x seminggu", for_mistake="k0"),
                coach.Drill(name="prefire", how="10 menit", for_mistake="k1")],
    )
    return coach.CoachReview(**(base | kw))


def test_check_passes(summary):
    assert coach.check_review(_review(), coach.coach_input("abcd1234")) == []


def test_check_invented_number(summary):
    p = coach.check_review(_review(summary="Kamu 125 ms lebih lambat."), coach.coach_input("abcd1234"))
    assert len(p) == 1 and "125" in p[0]


def test_check_comma_decimal_and_drill_how_exempt(summary):
    # 2,5 = 2.5 ada di input; angka di Drill.how (20, 3, 10) tidak dicek
    assert coach.check_review(_review(summary="xh 2,5 derajat"), coach.coach_input("abcd1234")) == []


def test_check_moment_must_match_death(summary):
    inp = coach.coach_input("abcd1234")
    wrong_tick = _review(moments=[coach.Moment(death_rank=1, round=4, goto_tick=5001, what_to_watch="x")])
    missing = _review(moments=[coach.Moment(death_rank=7, round=4, goto_tick=5000, what_to_watch="x")])
    assert any("goto_tick" in p for p in coach.check_review(wrong_tick, inp))
    assert any("tidak ada" in p for p in coach.check_review(missing, inp))


def test_check_counts(summary):
    p = coach.check_review(_review(mistakes=[], drills=[]), coach.coach_input("abcd1234"))
    assert any("3 kesalahan" in x for x in p) and any("latihan" in x for x in p)


def test_check_death_must_carry_evidence_tag(summary):
    # kematian rank 2 tidak punya tag: tidak boleh dijadikan contoh kesalahan
    r = _review(mistakes=[_mistake("a", death_ranks=[1, 2]), _mistake("b"), _mistake("c")])
    p = coach.check_review(r, coach.coach_input("abcd1234"))
    assert len(p) == 1 and "[2]" in p[0]


def test_check_not_traded_and_unknown_evidence(summary):
    r = _review(mistakes=[_mistake("a", evidence_tags=["not_traded"], death_ranks=[]),
                          _mistake("b", evidence_metrics=["kd_ratio"]),
                          _mistake("c", evidence_metrics=[], evidence_tags=[], death_ranks=[])])
    p = " | ".join(coach.check_review(r, coach.coach_input("abcd1234")))
    assert "not_traded" in p and "kd_ratio" in p and "tanpa bukti" in p


# --- review language (Phase 6.4) -----------------------------------------------------------------------

class _FakeResp:
    def __init__(self, review):
        self.stop_reason, self.stop_details, self._request_id, self.model = "end_turn", None, "req_1", "fake"
        self.parsed_output = review
        self.usage = type("U", (), {"input_tokens": 1, "output_tokens": 1})()


class _FakeClient:
    """Records the requests instead of calling the (paid) API."""

    def __init__(self, review):
        self.requests, self.review = [], review
        self.messages = self.beta = type("M", (), {})()
        self.messages.parse = self._parse
        self.beta.messages = self.messages

    def _parse(self, **kw):
        self.requests.append(kw)
        return _FakeResp(self.review)


@pytest.fixture
def fake_api(summary, monkeypatch, tmp_path):
    # a review that passes check_review, so each review() is exactly one request
    review = coach.CoachReview(
        summary="s",
        mistakes=[coach.Mistake(title=t, explanation="e", evidence_metrics=["xh_med_deg"], evidence_tags=[],
                                death_ranks=[]) for t in ("a", "b", "c")],
        moments=[coach.Moment(death_rank=1, round=4, goto_tick=5000, what_to_watch="w")],
        drills=[coach.Drill(name=n, how="h", for_mistake="a") for n in ("x", "y")],
    )
    client = _FakeClient(review)
    monkeypatch.setattr(coach, "_client", lambda: client)
    monkeypatch.setattr(coach, "COACH_DIR", tmp_path)
    return client


def test_indonesian_keeps_the_old_cache_file_and_old_reviews_read_as_indonesian(fake_api, tmp_path):
    assert coach.cache_path("abcd1234", "m", "id") == tmp_path / "abcd1234.m.json"  # name from before languages
    assert coach.cache_path("abcd1234", "m", "en") == tmp_path / "abcd1234.m.en.json"
    (tmp_path / "abcd1234.m.json").write_text('{"demo_id": "abcd1234"}', encoding="utf-8")  # no "lang" in it
    assert coach.load_cached("abcd1234", "m", "id")["lang"] == "id"
    assert coach.load_cached("abcd1234", "m", "en") is None
    with pytest.raises(ValueError):
        coach.cache_path("abcd1234", "m", "fr")


def test_review_language_picks_the_prompt_and_its_own_cache(fake_api, tmp_path):
    en = coach.review("abcd1234", model="m", lang="en")
    assert en["lang"] == "en" and en["passed"] and (tmp_path / "abcd1234.m.en.json").exists()
    assert fake_api.requests[-1]["system"] == coach.SYSTEM_PROMPT_EN
    assert fake_api.requests[-1]["messages"][0]["content"].startswith("Match summary (JSON):")
    idr = coach.review("abcd1234", model="m", lang="id")
    assert idr["lang"] == "id" and fake_api.requests[-1]["system"] == coach.SYSTEM_PROMPT
    assert len(fake_api.requests) == 2
    assert coach.review("abcd1234", model="m", lang="en")["cached"] and len(fake_api.requests) == 2  # not paid again


def test_english_prompt_keeps_every_rule_of_the_indonesian_one():
    # same structure: the field names the rules refer to appear in both prompts
    for word in ("death_rank", "goto_tick", "evidence_metrics", "evidence_tags", "death_ranks", "not_traded",
                 "`how`", "`summary`", "pct_acc_speed", "83909", "donk"):
        assert word in coach.SYSTEM_PROMPT and word in coach.SYSTEM_PROMPT_EN, word


def test_english_markdown(fake_api):
    out = coach.review("abcd1234", model="m", lang="en")
    md = coach.render_md(out)
    assert md.startswith("# AI coach review: abcd1234 (mirage, win 13-9, K/D 20/2)")
    assert "## Drills this week" in md and "percobaan" not in md

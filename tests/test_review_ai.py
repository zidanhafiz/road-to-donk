"""Phase 7 G8 (review_ai.py, settings.py): input, number check, retries, cache, batch. Never calls the API:
every client here is a fake that records the requests."""

import json

import polars as pl
import pytest

from road_to_donk import config, review_ai as ra, settings, store, views

NICK = "EnemyNick"


def _row(rn, idx, typ, label, *, evaluated=True, reasons=(), context=(), params=None, wp=(None, None), clock=10.0,
         tick=1000):
    return {"round_num": rn, "moment_idx": idx, "tick": tick, "clock_s": clock, "type": typ, "label": label,
            "evaluated": evaluated, "reasons": list(reasons), "context": list(context),
            "params": json.dumps(params or {}), "wp_before": wp[0], "wp_after": wp[1], "team_kill": False,
            "after_round_end": False, "grenade": None, "opponent": NICK, "opponent_steamid": 765}


ROWS = [
    _row(1, 0, "kill", "great", reasons=["high_impact"], wp=(0.40, 0.62), clock=12.4, tick=1200),
    _row(1, 1, "death", "blunder", reasons=["moving_shot", "crossfire"], context=["not_traded"],
         params={"moving_shot": {"shot": "last", "speed": 182, "limit": 73}, "crossfire": {"viewers": 7},
                 "not_traded": {"teammates_alive": 2}}, wp=(0.62, 0.18), clock=75.0, tick=5000),
    _row(2, 0, "grenade", "good", evaluated=False, clock=5.0, tick=7000) | {"grenade": "flash"},
    _row(2, 1, "duel", "inaccuracy", reasons=["slow_first_shot"],
         params={"slow_first_shot": {"tts_ms": 1250, "limit": 600}}, wp=(0.5, 0.5), clock=30.0, tick=8000),
]
INFO = {1: {"side": "CT", "won": False, "buy": "full"}, 2: {"side": "T", "won": True, "buy": "eco"}}
DEATHS = [{"round": 1, "time": "1:15", "tick": 4680, "label": "blunder", "tags": ["moving_shot", "crossfire"], "lost_pp": 40},
          {"round": 2, "time": "1:30", "tick": 7600, "label": None, "tags": [], "lost_pp": None}]


def _bar():
    rows = []
    for rn, steps in ((1, [(0.0, "freeze_end", 0.55, 5, 5), (12.4, "kill", 0.62, 5, 4), (75.0, "kill", 0.18, 4, 4),
                           (90.0, "round_end", 0.0, 2, 3)]),
                      (2, [(0.0, "freeze_end", 0.45, 5, 5), (95.0, "round_end", 0.0, 4, 0)])):
        for seq, (c, ev, wp_ct, a_ct, a_t) in enumerate(steps):
            rows.append({"round_num": rn, "seq": seq, "tick": 100 * seq, "clock_s": c, "event": ev, "wp_ct": wp_ct,
                         "wp_n": 40, "wp_level": 0, "alive_ct": a_ct, "alive_t": a_t, "bomb_planted": False})
    return pl.DataFrame(rows)


@pytest.fixture
def game(monkeypatch, tmp_path):
    monkeypatch.setattr(ra, "_load", lambda demo_id, player: (INFO, [dict(r) for r in ROWS], _bar()))
    monkeypatch.setattr(ra, "_preaim", lambda demo_id, player: {})
    monkeypatch.setattr(ra, "reference_input", lambda demo_id, player: None)
    monkeypatch.setattr(ra, "_match_header", lambda demo_id, player: {
        "map": "mirage", "source": "faceit", "result": "loss", "rounds_won": 1, "rounds_lost": 1, "kills": 1, "deaths": 1})
    monkeypatch.setattr(ra, "_death_summary", lambda demo_id, player: {
        "rounds_lost_through_deaths": 0.44, "deaths_with_win_probability": 1,
        "costliest": [{"round": 1, "time": "1:15", "wp_before_pct": 60, "wp_after_pct": 20, "lost_pp": 40}]})
    monkeypatch.setattr(ra, "_stats", lambda demo_id, player: {
        "this_match": {"adr": 61.5, "kpr": 0.5}, "you_usually": {"adr": 80.2, "kpr": 0.66},
        "donk": {"adr": 134.4, "kpr": 1.12}, "donk_is": "donk FACEIT, all maps"})
    monkeypatch.setattr(ra, "_death_part", lambda demo_id, player: (
        [{"tag": "moving_shot", "this_match": "1/1", "pct_this": 100, "pct_usually": 12, "pct_donk": 6}],
        DEATHS))
    monkeypatch.setattr(config, "AI_DIR", tmp_path / "ai")
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")


# --- input -------------------------------------------------------------------------------------------------

def test_match_input_has_no_nicknames_and_keeps_hindsight_apart(game):
    inp = ra.match_input("d1", lang="en")
    s = ra.input_json(inp)
    assert NICK not in s and "765" not in s
    # Phase 9: only rounds with a great, mistake or blunder moment (round 2 has an inaccuracy only), no card
    assert [r["round"] for r in inp["rounds"]] == [1]
    r1 = inp["rounds"][0]
    assert (r1["side"], r1["result"], r1["buy"], r1["wp_path"]) == ("CT", "lost", "full", [55, 60, 20, 0])
    assert "card" not in r1 and [m["label"] for m in r1["moments"]] == ["great", "blunder"]
    assert inp["stats"]["donk"]["adr"] == 134.4 and inp["deaths"] == DEATHS and inp["death_tags"][0]["tag"] == "moving_shot"
    death = r1["moments"][1]
    assert (death["idx"], death["time"], death["type"], death["label"]) == (1, "1:15", "death", "blunder")
    # the crossfire line is hindsight: only in the separate part, never in the moment text
    assert not any("crossfire" in t for t in death["text"])
    assert inp["hindsight"] == [{"round": 1, "moment_idx": 1, "text": [
        "7 enemies had you in sight in your last second (crossfire)."]}]
    assert inp["references"] is None
    # the round input keeps every moment (grenades too), the round card and every eval step
    r2 = ra.round_input("d1", 2)["round"]
    assert [m["type"] for m in r2["moments"]] == ["grenade", "duel"] and r2["card"]


def test_round_input_and_numbers_as_shown(game):
    inp = ra.round_input("d1", 1, lang="en")
    r = inp["round"]
    assert [s["event"] for s in r["eval_steps"]] == ["freeze_end", "kill", "kill", "round_end"]
    assert r["eval_steps"][2] == {"time": "1:15", "event": "kill", "wp_pct": 20, "alive_own": 4, "alive_enemy": 4}
    text = " ".join(r["moments"][1]["text"])
    assert "60%" in text and "20%" in text and "182" in text  # rounded to 5% as in the UI, whole u/s
    known, every = ra._allowed(inp)
    assert {60, 20, 182, 73, 2} <= known and 7 not in known and 7 in every  # 7 viewers: hindsight only
    with pytest.raises(ValueError):
        ra.round_input("d1", 9)


def test_round_input_in_indonesian(game):
    inp = ra.round_input("d1", 2, lang="id")
    assert inp["lang"] == "id"
    assert "1.250" in ra.input_json(inp)  # Indonesian digit grouping, as the UI shows it


def test_references_hook(game):
    items = [{"key": "ref.not_enough", "params": {"n": 4, "min_cases": 15}, "hindsight": False},
             {"key": "hindsight.killer.never", "params": {}, "hindsight": True}]
    inp = ra.match_input("d1", references=[{"round": 1, "tick": 5000, "items": items},
                                           {"round": 2, "tick": 9999, "items": items}])  # not an avoidable death
    assert inp["references"] == [{"round": 1, "moment_idx": 1, "text": [ra.rt.render(items[0], "en")]}]
    assert inp["hindsight"][-1]["source"] == "reference" and inp["hindsight"][-1]["moment_idx"] == 1
    assert ra.round_input("d1", 2, references=[{"round": 1, "tick": 5000, "items": items}])["references"] == []


def test_references_and_preaim_by_default(game, monkeypatch):
    """Without the argument the input loads the match's references (G5) and the pre-aim facts (G6)."""
    items = [{"key": "ref.not_enough", "params": {"n": 4, "min_cases": 15}, "hindsight": False},
             {"key": "hindsight.killer.never", "params": {}, "hindsight": True}]
    monkeypatch.setattr(ra, "reference_input", lambda demo_id, player: [{"round": 1, "tick": 5000, "items": items}])
    rows = [dict(r) | ({"engagement_id": "e9"} if r["type"] == "duel" else {}) for r in ROWS]
    monkeypatch.setattr(ra, "_load", lambda demo_id, player: (INFO, rows, _bar()))
    monkeypatch.setattr(ra, "_preaim", lambda demo_id, player: {"e9": {
        "donk_cover": 0.41, "xh_err_deg": 27.6, "common_angle": True, "missed_common_angle": True}})
    inp = ra.match_input("d1")
    assert inp["version"] == ra.AI_INPUT_VERSION == 3
    assert inp["references"] == [{"round": 1, "moment_idx": 1, "text": [ra.rt.render(items[0], "en")]}]
    assert inp["hindsight"][-1] == {"round": 1, "moment_idx": 1, "source": "reference",
                                    "text": [ra.rt.render(items[1], "en")]}
    known, _ = ra._allowed(inp)
    assert {4, 15} <= known  # reference numbers are quotable outside hindsight
    r2 = ra.round_input("d1", 2)
    duel = r2["round"]["moments"][1]["text"]
    assert duel[-1] == ra.rt.render(ra.rt._item("preaim.missed", cover_pct=41, xh_err_deg=28), "en")
    assert {41, 28} <= ra._allowed(r2)[0]  # pre-aim numbers too
    assert ra.round_input("d1", 2)["references"] == []  # the round's own references only
    assert ra.round_input("d1", 1)["references"][0]["moment_idx"] == 1


def test_no_nan_reaches_the_model(game):
    with pytest.raises(ValueError):
        ra.input_json({"x": float("nan")})


# --- number and reference check ------------------------------------------------------------------------------

def _review(**kw):
    base = dict(verdict="You lost round 1 at 60% → 20%.",
                points=[ra.AiPoint(kind="fix", title="Moving shots", detail="182 u/s, above 73.", rounds=[1]),
                        ra.AiPoint(kind="keep", title="Opening kill", detail="Your kill took the round to 60%.", rounds=[1]),
                        ra.AiPoint(kind="fix", title="Low damage", detail="ADR 61.5 vs your usual 80.2.", rounds=[])],
                drills=[ra.AiDrill(name="Counter-strafe map", how="15 minutes, 3 sets of 20 stops.", for_point=1)],
                rewatch=[ra.AiRewatch(round=1, tick=4680, look_for="Your speed before the last shot."),
                         ra.AiRewatch(round=2, tick=7600, look_for="Where the enemy came from.")],
                hindsight=[])
    return ra.MatchReview(**(base | kw))


def test_check_review_passes_and_catches_invented_numbers(game):
    inp = ra.match_input("d1")
    assert ra.check_review(_review(), inp) == []  # the drill's minutes and sets are allowed
    p = ra.check_review(_review(verdict="You lost 42 points."), inp)
    assert len(p) == 1 and "42" in p[0] and p[0].startswith("verdict")


def test_hindsight_numbers_only_in_the_hindsight_field(game):
    inp = ra.match_input("d1")
    p = ra.check_review(_review(verdict="7 enemies had you in a crossfire."), inp)
    assert len(p) == 1 and "hindsight" in p[0]
    assert ra.check_review(_review(hindsight=["7 enemies had you in sight."]), inp) == []
    assert "hindsight 1" in ra.check_review(_review(hindsight=["9 enemies"]), inp)[0]


def test_check_review_counts_rounds_and_rewatch(game):
    inp = ra.match_input("d1")
    keep = ra.AiPoint(kind="keep", title="Kill", detail="Good.", rounds=[9])
    bad = _review(points=[keep, keep], drills=[], rewatch=[ra.AiRewatch(round=1, tick=4681, look_for="x")] * 2,
                  hindsight=["a", "b", "c"])
    p = " | ".join(ra.check_review(bad, inp))
    for part in ("exactly 3 points", "at least one point must be a fix", "rounds [9]", "1 or 2 drills", "tick 4681 is not a death",
                 "appears twice", "0 to 2 hindsight"):
        assert part in p, part
    drill = ra.AiDrill(name="DM", how="x", for_point=4)
    assert "for_point 4" in " | ".join(ra.check_review(_review(drills=[drill]), inp))


def test_check_review_plain_words_not_keys(game):
    inp = ra.match_input("d1")
    p = ra.check_review(_review(verdict="Most deaths were seen_from_edge."), inp)
    assert p == ["verdict: write seen_from_edge in plain words, not as a key"]
    hind = ra.check_round(ra.RoundExplanation(summary="ok", moments=[], takeaway="Fix pct_acc_speed.", hindsight=[]),
                          ra.round_input("d1", 1))
    assert hind == ["takeaway: write pct_acc_speed in plain words, not as a key"]


def test_check_review_lengths(game):
    inp = ra.match_input("d1")
    long = "a" * (config.AI_MAX_CHARS["verdict"] + 1)
    p = ra.check_review(_review(verdict=long), inp)
    assert p == [f"verdict: {len(long)} characters, at most {config.AI_MAX_CHARS['verdict']}"]
    pt = ra.AiPoint(kind="fix", title="t" * 61, detail="d" * 221, rounds=[])
    p = " | ".join(ra.check_review(_review(points=[pt, *_review().points[1:]]), inp))
    assert "title: 61 characters" in p and "detail: 221 characters" in p


def test_drills_are_in_game_only(game):
    inp = ra.match_input("d1")
    demo = ra.AiDrill(name="Pre-aim sudut", how="Review demo ronde 2 dengan satu fokus.", for_point=1)
    p = ra.check_review(_review(drills=[demo]), inp)
    assert p == ["drill 'Pre-aim sudut': a drill is played in the game, not a demo to watch "
                 "(deaths to watch go in `rewatch`)"]
    dm = ra.AiDrill(name="Deathmatch", how="10 minutes, stop before each shot.", for_point=1)
    assert ra.check_review(_review(drills=[dm]), inp) == []
    assert "demo review" not in ra.TASK["match"] and "in the game" in ra.TASK["match"]


def test_indonesian_limits_are_longer(game):
    look = "x" * 101  # the line that cost the first Indonesian review a retry
    rewatch = [ra.AiRewatch(round=w.round, tick=w.tick, look_for=look) for w in _review().rewatch]
    en = ra.check_review(_review(rewatch=rewatch), ra.match_input("d1", lang="en"))
    assert any("101 characters, at most 100" in p for p in en)
    assert ra.check_review(_review(rewatch=rewatch), ra.match_input("d1", lang="id")) == []
    assert [ra.max_chars(k, "id") for k in ("verdict", "look_for", "title")] == [322, 115, 69]
    assert "look_for 115" in ra.LANGUAGE["id"] and "verdict 322" in ra.LANGUAGE["id"]


def test_grouped_numbers_match_both_spellings():
    allowed = ra.numbers("first shot took 1,250 ms, 2.5 deg")
    assert ra.bad_numbers("1250 ms", allowed) == [] and ra.bad_numbers("1.250 ms", allowed) == []
    assert ra.bad_numbers("2,5 deg", allowed) == [] and ra.bad_numbers("125 ms", allowed) == ["125"]
    assert ra.numbers("0.125") == {0.125}  # a leading zero is never a thousands group


def test_check_round(game):
    inp = ra.round_input("d1", 1)
    ok = ra.RoundExplanation(summary="60% → 20% after your death.", moments=[ra.MomentNote(idx=1, explanation="182 u/s")],
                             takeaway="Stop first.", hindsight=["7 enemies saw you."])
    assert ra.check_round(ok, inp) == []
    bad = ok.model_copy(update={"moments": [ra.MomentNote(idx=5, explanation="x"), ra.MomentNote(idx=5, explanation="y")],
                                "takeaway": "Do it 13 times."})
    p = " | ".join(ra.check_round(bad, inp))
    assert "[5]" in p and "twice" in p and "takeaway" in p and "13" in p
    long = ok.model_copy(update={"summary": "s" * 301, "moments": [ra.MomentNote(idx=1, explanation="n" * 161)]})
    p = " | ".join(ra.check_round(long, inp))
    assert "summary: 301 characters, at most 300" in p and "moment 1: 161 characters" in p


# --- calls (fake client) ---------------------------------------------------------------------------------------

class _Resp:
    def __init__(self, parsed, model):
        self.stop_reason, self.stop_details, self._request_id, self.model = "end_turn", None, "req_x", model
        self.parsed_output = parsed
        self.usage = type("U", (), {"input_tokens": 100, "output_tokens": 50, "cache_creation_input_tokens": 1200,
                                    "cache_read_input_tokens": 0})()


class FakeClient:
    """Records requests instead of calling the (paid) API; answers with the given outputs in turn."""

    def __init__(self, *outputs):
        self.outputs, self.requests, self.beta_requests = list(outputs), [], []
        self.messages = type("M", (), {})()
        self.messages.parse = lambda **kw: self._answer(self.requests, kw)
        self.beta = type("B", (), {})()
        self.beta.messages = type("BM", (), {})()
        self.beta.messages.parse = lambda **kw: self._answer(self.beta_requests, kw)

    def _answer(self, log, kw):
        log.append(kw)
        return _Resp(self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0], kw["model"])


def test_failed_check_is_retried_once_with_the_problems_then_stored_as_not_passed(game):
    bad = _review(verdict="You lost 42 points.")
    client = FakeClient(bad, bad)
    out = ra.summarize("d1", model="claude-haiku-5-5", lang="en", client=client)
    assert len(client.requests) == 2 and not out["passed"] and "42" in out["problems"][0]
    retry = client.requests[1]["messages"][0]["content"]
    assert "The previous answer was rejected because:" in retry and "42" in retry
    saved = json.loads(ra.cache_path("d1", "match", "claude-haiku-5-5", "en").read_text(encoding="utf-8"))
    assert saved["passed"] is False and len(saved["attempts"]) == 2 and saved["via"] == "direct"


def test_retry_that_passes_and_cache_is_not_paid_twice(game):
    client = FakeClient(_review(verdict="42"), _review())
    out = ra.summarize("d1", model="claude-haiku-5-5", client=client)
    assert out["passed"] and len(out["attempts"]) == 2 and not out["cached"]
    again = ra.summarize("d1", model="claude-haiku-5-5", client=client)
    assert again["cached"] and len(client.requests) == 2
    ra.summarize("d1", model="claude-haiku-5-5", client=client, force=True)
    assert len(client.requests) == 3


def test_cache_key_is_match_kind_round_model_language_and_input_version(game, tmp_path):
    v = ra.AI_INPUT_VERSION
    assert ra.cache_path("d1", "match", "m", "en") == tmp_path / "ai" / "d1" / f"summary.m.en.v{v}.json"
    assert ra.cache_path("d1", "round", "m", "id", 7) == tmp_path / "ai" / "d1" / f"round07.m.id.v{v}.json"
    with pytest.raises(ValueError):
        ra.cache_path("d1", "match", "m", "fr")
    ok = ra.RoundExplanation(summary="s", moments=[], takeaway="t", hindsight=[])
    client = FakeClient(ok)
    ra.explain_round("d1", 1, model="m", lang="en", client=client)
    ra.explain_round("d1", 1, model="m", lang="id", client=client)  # another language: its own result
    ra.explain_round("d1", 2, model="m", lang="en", client=client)  # another round: its own result
    ra.explain_round("d1", 1, model="m", lang="en", client=client)  # cached
    assert len(client.requests) == 3


def test_stale_when_the_input_changes(game):
    client = FakeClient(_review())
    out = ra.summarize("d1", model="m", client=client)
    inp = ra.match_input("d1")
    assert not ra.is_stale(out, inp)
    assert ra.is_stale(out, inp | {"labels": {}}) and ra.is_stale(out | {"prompt_version": 0})


def test_fallback_only_for_models_that_support_it_and_definitions_are_cached(game):
    client = FakeClient(_review())
    ra.summarize("d1", model="claude-sonnet-5-5", client=client)
    (kw,) = client.beta_requests
    assert kw["fallbacks"] == "default" and kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert kw["output_format"] is ra.MatchReview and kw["output_config"] == {"effort": config.AI_EFFORT}
    ra.summarize("d1", model="claude-haiku-5-5", lang="id", client=client)
    (kw2,) = client.requests
    assert "fallbacks" not in kw2
    # the definitions block is identical for both tasks and languages, and is the cached one
    sys_ = kw["system"]
    assert sys_[0]["cache_control"] == {"type": "ephemeral"} and all("cache_control" not in b for b in sys_[1:])
    assert ra.system_blocks("round", "id")[0] == sys_[0] == kw2["system"][0]
    assert "Indonesian" in kw2["system"][2]["text"]


def test_refusal_and_cutoff_raise(game):
    client = FakeClient(_review())
    resp = _Resp(None, "m")
    resp.stop_reason = "refusal"
    client.messages.parse = lambda **kw: resp
    with pytest.raises(RuntimeError, match="refused"):
        ra.summarize("d1", model="m", client=client)
    assert not ra.cache_path("d1", "match", "m", "en").exists()


def test_estimate(game):
    inp = ra.match_input("d1")
    e = ra.estimate("match", inp, "claude-sonnet-5-5")
    assert e["input_tokens"] > 1000 and e["output_tokens"] == config.AI_EST_OUTPUT_TOKENS["match"] and e["usd"] > 0
    assert ra.estimate("match", inp, "claude-sonnet-5-5", batch=True)["usd"] == pytest.approx(e["usd"] / 2, abs=1e-4)
    assert ra.estimate("match", inp, "claude-haiku-5-5")["usd"] < e["usd"]


# --- Message Batches API --------------------------------------------------------------------------------------

class _Batches:
    def __init__(self, results):
        self.created, self.results_by_id, self.status = [], results, "ended"

    def create(self, requests):
        self.created.append(requests)
        return type("B", (), {"id": f"msgbatch_{len(self.created)}"})()

    def retrieve(self, batch_id):
        return type("B", (), {"processing_status": self.status})()

    def results(self, batch_id):
        return iter(self.results_by_id.get(batch_id, []))


def _result(cid, summary: ra.MatchReview | None, kind="succeeded"):
    msg = type("Msg", (), {"id": "msg_1", "model": "m", "content": [type("T", (), {
        "type": "text", "text": summary.model_dump_json() if summary else ""})()],
        "usage": type("U", (), {"input_tokens": 10, "output_tokens": 5})()})()
    return type("R", (), {"custom_id": cid, "result": type("Res", (), {"type": kind, "message": msg})()})()


def _batch_client(results):
    c = type("C", (), {})()
    c.messages = type("M", (), {})()
    c.messages.batches = _Batches(results)
    return c


def test_batch_request_shape(game):
    inp = ra.match_input("d1", lang="id")
    req = ra.batch_request(ra.custom_id("d1", "id"), inp, "claude-sonnet-5-5", "medium")
    assert req["custom_id"] == "summary-d1-id"
    p = req["params"]
    assert "fallbacks" not in p and "stream" not in p and p["model"] == "claude-sonnet-5-5"
    assert p["system"] == ra.system_blocks("match", "id") and p["system"][0]["cache_control"]
    assert p["messages"][0]["content"] == ra.user_content(ra.input_json(inp), "id")
    fmt = p["output_config"]["format"]
    assert p["output_config"]["effort"] == "medium" and fmt["type"] == "json_schema"
    assert fmt["schema"]["additionalProperties"] is False
    assert set(fmt["schema"]["required"]) == set(ra.MatchReview.model_fields)
    assert ra.custom_id("a.b/c", "en") == "summary-a_b_c-en"


def test_batch_submit_collect_retry_then_store(game):
    inp = {d: ra.match_input(d) for d in ("d1", "d2")}
    client = _batch_client({})
    bid = ra.submit_batch([{"demo_id": d, "player": "jkowi", "input": inp[d]} for d in inp], "m", client=client)
    assert ra.pending_batches() == [bid] and len(client.messages.batches.created[0]) == 2
    client.messages.batches.status = "in_progress"
    assert ra.collect_batch(bid, client=client)["status"] == "in_progress" and ra.pending_batches() == [bid]
    client.messages.batches.status = "ended"
    bad = _review(verdict="42")
    client.messages.batches.results_by_id[bid] = [_result("summary-d1-en", _review()),
                                                  _result("summary-d2-en", bad)]
    r = ra.collect_batch(bid, client=client)
    assert r["saved"] == [ra.cache_path("d1", "match", "m", "en")] and r["retry_batch"] == "msgbatch_2"
    retry_req = client.messages.batches.created[1]
    assert [q["custom_id"] for q in retry_req] == ["summary-d2-en"]
    assert "rejected because" in retry_req[0]["params"]["messages"][0]["content"]
    assert ra.pending_batches() == ["msgbatch_2"]
    client.messages.batches.results_by_id["msgbatch_2"] = [_result("summary-d2-en", bad)]
    r2 = ra.collect_batch("msgbatch_2", client=client)
    out = json.loads(r2["saved"][0].read_text(encoding="utf-8"))
    assert r2["retry_batch"] is None and out["passed"] is False and len(out["attempts"]) == 2 and out["via"] == "batch"
    assert ra.load_cached("d1", "match", "m", "en")["passed"] and ra.pending_batches() == []


def test_batch_errors_are_reported(game):
    client = _batch_client({})
    bid = ra.submit_batch([{"demo_id": "d1", "player": "jkowi", "input": ra.match_input("d1")}], "m", client=client)
    client.messages.batches.results_by_id[bid] = [_result("summary-d1-en", None, kind="expired")]
    r = ra.collect_batch(bid, client=client)
    assert r["errors"] == ["summary-d1-en: expired"] and r["saved"] == []


# --- settings ------------------------------------------------------------------------------------------------

def test_settings_default_off_and_round_trip(game, tmp_path):
    assert settings.load_ai() == settings.AiSettings(mode="off", model=config.AI_DEFAULT_MODEL)
    assert config.AI_DEFAULT_MODE == "off"
    (tmp_path / "settings.json").write_text('{"other": {"x": 1}, "ai": {"mode": "bogus"}}', encoding="utf-8")
    assert settings.load_ai().mode == "off"  # an invalid value never turns the AI on
    (tmp_path / "settings.json").write_text("not json", encoding="utf-8")
    assert settings.load_ai().mode == "off"
    (tmp_path / "settings.json").write_text('{"other": {"x": 1}}', encoding="utf-8")
    settings.save_ai(settings.AiSettings(mode="round_on_demand", model="claude-haiku-5-5"))
    assert settings.load_ai().mode == "round_on_demand"
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["other"] == {"x": 1}


def test_modes_are_cumulative_levels():
    assert not settings.allows("off", "match_summary") and not settings.allows("off", "round_on_demand")
    assert settings.allows("match_summary", "match_summary") and not settings.allows("match_summary", "round_on_demand")
    assert settings.allows("round_on_demand", "match_summary") and settings.allows("round_on_demand", "round_on_demand")


# --- real data (skipped without data/) ---------------------------------------------------------------------------

@pytest.mark.skipif(not views.has_data(), reason="no processed data in data/")
def test_real_match_input_has_no_other_player_names():
    demo_id = views.match_table("jkowi")["demo_id"][0]
    roster = store.read_meta(demo_id)["roster"]
    me = config.PLAYERS["jkowi"].steamid
    names = [n for sid, n in roster.items() if int(sid) != me and len(n) >= 4]
    for lang in ("en", "id"):
        s = ra.input_json(ra.match_input(demo_id, "jkowi", lang)).lower()
        assert not [n for n in names if n.lower() in s]
    rn = ra.match_input(demo_id)["rounds"][0]["round"]
    assert ra.round_input(demo_id, rn)["round"]["round"] == rn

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
    monkeypatch.setattr(config, "AI_DIR", tmp_path / "ai")
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")


# --- input -------------------------------------------------------------------------------------------------

def test_match_input_has_no_nicknames_and_keeps_hindsight_apart(game):
    inp = ra.match_input("d1", lang="en")
    s = ra.input_json(inp)
    assert NICK not in s and "765" not in s
    assert [r["round"] for r in inp["rounds"]] == [1, 2]
    r1 = inp["rounds"][0]
    assert (r1["side"], r1["result"], r1["buy"], r1["wp_path"]) == ("CT", "lost", "full", [55, 60, 20, 0])
    death = r1["moments"][1]
    assert (death["idx"], death["time"], death["type"], death["label"]) == (1, "1:15", "death", "blunder")
    # the crossfire line is hindsight: only in the separate part, never in the moment text
    assert not any("crossfire" in t for t in death["text"])
    assert inp["hindsight"] == [{"round": 1, "moment_idx": 1, "text": [
        "7 enemies had you in sight in your last second (crossfire)."]}]
    assert inp["references"] is None
    # the match summary skips grenades; the round input keeps them and every eval step
    assert [m["type"] for m in inp["rounds"][1]["moments"]] == ["duel"]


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
    inp = ra.match_input("d1", references=[{"round": 1, "tick": 5000, "items": items}])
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
    assert inp["version"] == ra.AI_INPUT_VERSION == 2
    assert inp["references"] == [{"round": 1, "moment_idx": 1, "text": [ra.rt.render(items[0], "en")]}]
    assert inp["hindsight"][-1] == {"round": 1, "moment_idx": 1, "source": "reference",
                                    "text": [ra.rt.render(items[1], "en")]}
    duel = inp["rounds"][1]["moments"][0]["text"]
    assert duel[-1] == ra.rt.render(ra.rt._item("preaim.missed", cover_pct=41, xh_err_deg=28), "en")
    known, _ = ra._allowed(inp)
    assert {41, 28, 4, 15} <= known  # pre-aim and reference numbers are quotable outside hindsight
    assert ra.round_input("d1", 2)["references"] == []  # the round's own references only
    assert ra.round_input("d1", 1)["references"][0]["moment_idx"] == 1


def test_no_nan_reaches_the_model(game):
    with pytest.raises(ValueError):
        ra.input_json({"x": float("nan")})


# --- number and reference check ------------------------------------------------------------------------------

def _summary(**kw):
    base = dict(summary="You lost round 1 at 60% → 20%.",
                key_rounds=[ra.KeyRound(round=1, why="win chance 60% to 20%"), ra.KeyRound(round=2, why="eco won")],
                patterns=[ra.Pattern(title="Moving shots", explanation="182 u/s, above 73", rounds=[1])],
                focus=["Stop before shooting"], hindsight=[])
    return ra.MatchSummary(**(base | kw))


def test_check_summary_passes_and_catches_invented_numbers(game):
    inp = ra.match_input("d1")
    assert ra.check_summary(_summary(), inp) == []
    p = ra.check_summary(_summary(summary="You lost 42 points."), inp)
    assert len(p) == 1 and "42" in p[0] and p[0].startswith("summary")


def test_hindsight_numbers_only_in_the_hindsight_field(game):
    inp = ra.match_input("d1")
    p = ra.check_summary(_summary(summary="7 enemies had you in a crossfire."), inp)
    assert len(p) == 1 and "hindsight" in p[0]
    assert ra.check_summary(_summary(hindsight=["7 enemies had you in sight."]), inp) == []
    assert "hindsight 1" in ra.check_summary(_summary(hindsight=["9 enemies"]), inp)[0]


def test_check_summary_counts_and_rounds(game):
    inp = ra.match_input("d1")
    p = " | ".join(ra.check_summary(_summary(key_rounds=[ra.KeyRound(round=9, why="x")], patterns=[], focus=[]), inp))
    assert "2 to 5 key rounds" in p and "1 to 3 patterns" in p and "1 to 3 focus" in p and "key round 9" in p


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
    bad = _summary(summary="You lost 42 points.")
    client = FakeClient(bad, bad)
    out = ra.summarize("d1", model="claude-haiku-5-5", lang="en", client=client)
    assert len(client.requests) == 2 and not out["passed"] and "42" in out["problems"][0]
    retry = client.requests[1]["messages"][0]["content"]
    assert "The previous answer was rejected because:" in retry and "42" in retry
    saved = json.loads(ra.cache_path("d1", "match", "claude-haiku-5-5", "en").read_text(encoding="utf-8"))
    assert saved["passed"] is False and len(saved["attempts"]) == 2 and saved["via"] == "direct"


def test_retry_that_passes_and_cache_is_not_paid_twice(game):
    client = FakeClient(_summary(summary="42"), _summary())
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
    client = FakeClient(_summary())
    out = ra.summarize("d1", model="m", client=client)
    inp = ra.match_input("d1")
    assert not ra.is_stale(out, inp)
    assert ra.is_stale(out, inp | {"labels": {}}) and ra.is_stale(out | {"prompt_version": 0})


def test_fallback_only_for_models_that_support_it_and_definitions_are_cached(game):
    client = FakeClient(_summary())
    ra.summarize("d1", model="claude-sonnet-5-5", client=client)
    (kw,) = client.beta_requests
    assert kw["fallbacks"] == "default" and kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert kw["output_format"] is ra.MatchSummary and kw["output_config"] == {"effort": config.AI_EFFORT}
    ra.summarize("d1", model="claude-haiku-5-5", lang="id", client=client)
    (kw2,) = client.requests
    assert "fallbacks" not in kw2
    # the definitions block is identical for both tasks and languages, and is the cached one
    sys_ = kw["system"]
    assert sys_[0]["cache_control"] == {"type": "ephemeral"} and all("cache_control" not in b for b in sys_[1:])
    assert ra.system_blocks("round", "id")[0] == sys_[0] == kw2["system"][0]
    assert "Indonesian" in kw2["system"][2]["text"]


def test_refusal_and_cutoff_raise(game):
    client = FakeClient(_summary())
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


def _result(cid, summary: ra.MatchSummary | None, kind="succeeded"):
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
    assert set(fmt["schema"]["required"]) == set(ra.MatchSummary.model_fields)
    assert ra.custom_id("a.b/c", "en") == "summary-a_b_c-en"


def test_batch_submit_collect_retry_then_store(game):
    inp = {d: ra.match_input(d) for d in ("d1", "d2")}
    client = _batch_client({})
    bid = ra.submit_batch([{"demo_id": d, "player": "jkowi", "input": inp[d]} for d in inp], "m", client=client)
    assert ra.pending_batches() == [bid] and len(client.messages.batches.created[0]) == 2
    client.messages.batches.status = "in_progress"
    assert ra.collect_batch(bid, client=client)["status"] == "in_progress" and ra.pending_batches() == [bid]
    client.messages.batches.status = "ended"
    bad = _summary(summary="42")
    client.messages.batches.results_by_id[bid] = [_result("summary-d1-en", _summary()),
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

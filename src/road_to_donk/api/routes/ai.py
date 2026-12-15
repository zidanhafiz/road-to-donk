"""Optional AI on top of the Game Review (Phase 7 G8): its setting, the match summary, "explain this round".

GETs are free: the setting, the cached result and the estimated cost of a new one. The POSTs are PAID
Claude API calls and are refused unless the AI mode allows them, the body says `confirm: true` (the UI
showed the estimate and the user confirmed), and an API key is configured. Without `force` a cached
result is returned and nothing is paid.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from road_to_donk import review_ai, settings
from road_to_donk.api.deps import DEFAULT_PLAYER, PlayerParam, match_row, not_found
from road_to_donk.api.schemas import (
    AiRequest,
    AiRoundResult,
    AiRoundState,
    AiSettingsBody,
    AiSettingsState,
    AiSummaryResult,
    AiSummaryState,
)
from road_to_donk.config import AI_MODELS, AI_MODES

router = APIRouter(prefix="/api", tags=["ai"])
AiLang = Literal["en", "id"]
LANG_QUERY = Query("en", description="output language (the UI language); each language is a separate result")
FEATURE = {"match": "match_summary", "round": "round_on_demand"}


def _settings_state(s: settings.AiSettings) -> AiSettingsState:
    return AiSettingsState(mode=s.mode, model=s.model, modes=list(AI_MODES), models=list(AI_MODELS),
                           available=review_ai.has_key())


@router.get("/settings/ai", response_model=AiSettingsState)
def get_ai_settings():
    return _settings_state(settings.load_ai())


@router.put("/settings/ai", response_model=AiSettingsState)
def put_ai_settings(body: AiSettingsBody):
    """Save the AI mode and model (data/settings.json). Changing it costs nothing."""
    return _settings_state(settings.save_ai(settings.AiSettings(mode=body.mode, model=body.model)))


def _meta(out: dict, inp: dict) -> dict:
    served = [a.get("served_by") for a in out["attempts"]]
    return dict(
        passed=out["passed"], problems=out["problems"], model=out["model"],
        fallback_models=sorted({s for s in served if s and s != out["model"]}), attempts=len(out["attempts"]),
        input_tokens=sum(a["input_tokens"] + a.get("cache_creation_input_tokens", 0) + a.get("cache_read_input_tokens", 0)
                         for a in out["attempts"]),
        output_tokens=sum(a["output_tokens"] for a in out["attempts"]),
        created_at=out["created_at"], stale=review_ai.is_stale(out, inp), lang=out["lang"], via=out["via"],
    )


def _input(kind: str, demo_id: str, player: str, lang: str, round_num: int | None) -> dict:
    if kind == "match":
        return review_ai.match_input(demo_id, player, lang)
    try:
        return review_ai.round_input(demo_id, round_num, player, lang)
    except ValueError as e:
        raise not_found(f"round {round_num}") from e


def _state(kind: str, demo_id: str, player: str, lang: str, round_num: int | None = None):
    s = settings.load_ai()
    inp = _input(kind, demo_id, player, lang, round_num)
    out = review_ai.load_cached(demo_id, kind, s.model, lang, round_num)
    base = dict(mode=s.mode, allowed=settings.allows(s.mode, FEATURE[kind]), available=review_ai.has_key(),
                model=s.model, estimate=review_ai.estimate(kind, inp, s.model))
    if kind == "match":
        res = None if out is None else AiSummaryResult(result=out["result"], **_meta(out, inp))
        return AiSummaryState(**base, result=res)
    res = None if out is None else AiRoundResult(result=out["result"], **_meta(out, inp))
    return AiRoundState(**base, round=round_num, result=res)


def _make(kind: str, body: AiRequest, demo_id: str, player: str, lang: str, round_num: int | None = None):
    s = settings.load_ai()
    if not settings.allows(s.mode, FEATURE[kind]):
        raise HTTPException(status_code=403, detail=f"the AI mode is {s.mode!r}: turn on {FEATURE[kind]!r} in the AI settings")
    if not body.confirm:
        raise HTTPException(status_code=400, detail="paid call: confirm the cost first (confirm: true)")
    if not review_ai.has_key():
        raise HTTPException(status_code=409, detail="LLM_API_KEY is not set in .env")
    inp = _input(kind, demo_id, player, lang, round_num)
    if not body.force and review_ai.load_cached(demo_id, kind, s.model, lang, round_num) is not None:
        return _state(kind, demo_id, player, lang, round_num)
    if not review_ai.lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="an AI call is already running")
    try:
        review_ai.generate(kind, inp, demo_id, player=player, model=s.model, force=body.force)
    except Exception as e:  # API errors, refusals: report, do not crash the server
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}") from e
    finally:
        review_ai.lock.release()
    return _state(kind, demo_id, player, lang, round_num)


@router.get("/ai/{demo_id}/summary", response_model=AiSummaryState)
def ai_summary(demo_id: str, player: PlayerParam = DEFAULT_PLAYER, lang: AiLang = LANG_QUERY):
    """The cached AI match summary in `lang`, if any, and the estimated cost of a new one (free)."""
    match_row(demo_id, player)
    return _state("match", demo_id, player, lang)


@router.post("/ai/{demo_id}/summary", response_model=AiSummaryState)
def make_ai_summary(demo_id: str, body: AiRequest, player: PlayerParam = DEFAULT_PLAYER, lang: AiLang = LANG_QUERY):
    """Ask Claude for a match summary (paid). Needs an AI mode that allows it and `confirm: true`."""
    match_row(demo_id, player)
    return _make("match", body, demo_id, player, lang)


@router.get("/ai/{demo_id}/rounds/{round_num}", response_model=AiRoundState)
def ai_round(demo_id: str, round_num: int, player: PlayerParam = DEFAULT_PLAYER, lang: AiLang = LANG_QUERY):
    """The cached explanation of one round in `lang`, if any, and the estimated cost of a new one (free)."""
    match_row(demo_id, player)
    return _state("round", demo_id, player, lang, round_num)


@router.post("/ai/{demo_id}/rounds/{round_num}", response_model=AiRoundState)
def make_ai_round(demo_id: str, round_num: int, body: AiRequest, player: PlayerParam = DEFAULT_PLAYER,
                  lang: AiLang = LANG_QUERY):
    """Ask Claude to explain one round (paid, one call per click). Needs mode round_on_demand and `confirm: true`."""
    match_row(demo_id, player)
    return _make("round", body, demo_id, player, lang, round_num)

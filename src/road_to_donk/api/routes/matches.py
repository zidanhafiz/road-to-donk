"""Match list, match review (summary, rounds, deaths), mechanics stats, cached AI coach review, ghost options."""

from __future__ import annotations

import threading
from typing import Literal

import polars as pl
from fastapi import APIRouter, HTTPException, Query

from road_to_donk import coach, match_dates, match_report, match_stats, store, views
from road_to_donk.api.deps import DEFAULT_PLAYER, PlayerParam, match_row, not_found
from road_to_donk.api.schemas import (
    CoachRequest,
    CoachResult,
    CoachState,
    GhostOption,
    MatchDateUpdate,
    MatchDetail,
    MatchList,
    MatchRow,
    MatchStats,
    PlayerInfo,
)
from road_to_donk.config import COACH_COST_HINT, COACH_MODEL, GHOST_LOOSE_DISTANCE, STATS_MIN_N
from road_to_donk.ghost import GHOST_PLAYER

router = APIRouter(prefix="/api", tags=["matches"])
_coach_lock = threading.Lock()  # one paid review at a time (double clicks, two tabs)
CoachLang = Literal["en", "id"]
LANG_QUERY = Query("en", description="review language (the UI language); each language is a separate review")


@router.get("/players", response_model=list[PlayerInfo])
def players():
    return views.players()


@router.get("/matches", response_model=MatchList)
def matches(player: PlayerParam = DEFAULT_PLAYER):
    if not views.has_data():
        return {"player": player, "matches": [], "recent": None}
    M = views.match_table(player)
    return {"player": player, "matches": M.to_dicts(), "recent": views.recent_form(player) if M.height else None}


@router.put("/matches/{demo_id}/date", response_model=MatchRow)
def set_match_date(demo_id: str, body: MatchDateUpdate, player: PlayerParam = DEFAULT_PLAYER):
    """Enter the real start time of a match, or with null go back to the FACEIT or estimated date.
    The order of every match (match_no) follows the dates, so other rows may get a new number."""
    match_row(demo_id, player)
    try:
        match_dates.set_date(demo_id, body.played_at)
    except match_dates.MatchDateError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return match_row(demo_id, player)


@router.get("/matches/{demo_id}", response_model=MatchDetail)
def match_detail(demo_id: str, player: PlayerParam = DEFAULT_PLAYER):
    """The match review. Deaths carry their G3 label and short G5 reference (G9b). References come
    from a fresh cache only, never built here (the Review match and Replay pages must not wait):
    `references_state` "missing" or "stale" means the deaths have none yet; GET /api/references
    builds them (seconds) and each of its cases carries the same short reference."""
    m = match_row(demo_id, player)
    s = match_report.with_references(views.match_summary(demo_id, player, review=True, references="skip"), "cache")
    R = views.round_table(demo_id, player).with_columns(pl.col("tags").fill_null([]))
    return {
        "match": m, "playdemo": s["playdemo"], "tick_rate": store.read_meta(demo_id)["tick_rate"],
        "mechanics": s["mechanics"], "death_tags": s["death_tags"], "deaths": s["death_list"],
        "death_summary": s["death_summary"], "rounds": R.to_dicts(), "references_error": s["references_error"],
        "references_state": s["references_state"],
    }


@router.get("/matches/{demo_id}/stats", response_model=MatchStats)
def stats(demo_id: str, player: PlayerParam = DEFAULT_PLAYER):
    """The Mechanics tabs (General, Aim, Utility, Trades, Clutches): this match, the player's other matches
    and donk (FACEIT on this map, FACEIT, pro). Definitions: docs/plans/review-tabs-plan.md 4.2. The first
    call after an ingest builds the per-demo caches (seconds)."""
    match_row(demo_id, player)
    return match_stats.match_stats(demo_id, player) | {"min_n": STATS_MIN_N}


@router.get("/matches/{demo_id}/coach", response_model=CoachState)
def coach_review(demo_id: str, player: PlayerParam = DEFAULT_PLAYER, lang: CoachLang = LANG_QUERY):
    """The cached review in `lang`, if any. Making one is the paid POST below, never a GET."""
    match_row(demo_id, player)
    out = coach.load_cached(demo_id, lang=lang)
    result = None
    if out is not None:
        served = [a.get("served_by") for a in out["attempts"]]
        result = CoachResult(
            review=out["review"], passed=out["passed"], problems=out["attempts"][-1]["problems"],
            model=out["model"], fallback_models=sorted({s for s in served if s and s != out["model"]}),
            attempts=len(out["attempts"]),
            input_tokens=sum(a["input_tokens"] for a in out["attempts"]),
            output_tokens=sum(a["output_tokens"] for a in out["attempts"]),
            created_at=out["created_at"], stale=coach.is_stale(out), lang=out.get("lang", "id"),
        )
    return CoachState(available=coach.has_key(), model=COACH_MODEL, cost_hint=COACH_COST_HINT.get(COACH_MODEL),
                      result=result)


@router.post("/matches/{demo_id}/coach", response_model=CoachState)
def make_coach_review(demo_id: str, body: CoachRequest, player: PlayerParam = DEFAULT_PLAYER,
                      lang: CoachLang = LANG_QUERY):
    """Ask Claude for a review (paid, ~20-60 s). Needs `confirm: true` after the UI showed `cost_hint`.

    Without `force`, an existing review is returned and nothing is paid.
    """
    match_row(demo_id, player)
    if not body.confirm:
        raise HTTPException(status_code=400, detail="paid call: confirm the cost first (confirm: true)")
    if not coach.has_key():
        raise HTTPException(status_code=409, detail="LLM_API_KEY is not set in .env")
    if not body.force and coach.load_cached(demo_id, lang=lang) is not None:
        return coach_review(demo_id, player, lang)
    if not _coach_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="a review is already being made")
    try:
        try:
            out = coach.review(demo_id, player=player, force=body.force, lang=lang)
        except Exception as e:  # API errors, refusals: report, do not crash the server
            raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}") from e
        coach.write_md(out)
    finally:
        _coach_lock.release()
    return coach_review(demo_id, player, lang)


@router.get("/matches/{demo_id}/ghosts", response_model=list[GhostOption])
def ghost_options(demo_id: str, player: PlayerParam = DEFAULT_PLAYER,
                  round: int | None = Query(None, description="only engagements in this round")):
    """For each engagement of the player, the nearest donk engagements (rank 1..k)."""
    match_row(demo_id, player)
    if player == GHOST_PLAYER:  # donk is the reference, not compared with himself
        return []
    rows = views.ghost_rows(demo_id, player)
    if round is not None:
        rows = [r for r in rows if r["round_num"] == round]
    return [r | {"loose": r["distance"] > GHOST_LOOSE_DISTANCE} for r in rows]


def ghost_row(demo_id: str, player: str, query_id: str, rank: int) -> dict:
    for r in views.ghost_rows(demo_id, player):
        if r["query_id"] == query_id and r["rank"] == rank:
            return r
    raise not_found(f"ghost {query_id!r} rank {rank}")

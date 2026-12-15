"""Game Review (Phase 7 G10): eval bar and moments per round, per-round summary of a match."""

from __future__ import annotations

from fastapi import APIRouter

from road_to_donk import review, views
from road_to_donk.api.deps import DEFAULT_PLAYER, PlayerParam, match_row, not_found
from road_to_donk.api.schemas import MatchReviewSummary, RoundReview

router = APIRouter(prefix="/api", tags=["review"])


@router.get("/review/{demo_id}", response_model=MatchReviewSummary)
def match_review(demo_id: str, player: PlayerParam = DEFAULT_PLAYER):
    match_row(demo_id, player)
    return review.match_review(demo_id, player)


@router.get("/review/{demo_id}/{round_num}", response_model=RoundReview)
def round_review(demo_id: str, round_num: int, player: PlayerParam = DEFAULT_PLAYER):
    match_row(demo_id, player)
    if round_num not in views.round_table(demo_id, player)["round_num"].to_list():
        raise not_found(f"round {round_num}")
    return review.round_review(demo_id, round_num, player)

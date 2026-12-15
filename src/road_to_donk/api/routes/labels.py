"""Hand labels of the death tags (Phase 7 G0): read and set verdicts per (death, tag) of one match."""

from __future__ import annotations

import polars as pl
from fastapi import APIRouter, HTTPException

from road_to_donk import labels, views
from road_to_donk.api.deps import DEFAULT_PLAYER, PlayerParam, match_row
from road_to_donk.api.schemas import DeathTagLabel, LabelsUpdate

router = APIRouter(prefix="/api", tags=["labels"])


def match_deaths(demo_id: str, player: str) -> pl.DataFrame:
    """The player's deaths in the match: round_num, death_tick, tags."""
    D = views.deaths()
    return D.filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player)).select(
        "round_num", "death_tick", "tags"
    )


@router.get("/matches/{demo_id}/labels", response_model=list[DeathTagLabel])
def get_labels(demo_id: str, player: PlayerParam = DEFAULT_PLAYER):
    """Every death tag label of the match (labels/death_tags.csv)."""
    match_row(demo_id, player)
    return labels.for_demo(demo_id)


@router.put("/matches/{demo_id}/labels", response_model=list[DeathTagLabel])
def put_labels(demo_id: str, body: LabelsUpdate, player: PlayerParam = DEFAULT_PLAYER):
    """Set (or with verdict null, remove) labels; each must name a death of the player in this match
    and a tag that death carries. Returns every label of the match."""
    match_row(demo_id, player)
    rows = [r.model_dump() for r in body.labels]
    try:
        labels.check(rows, match_deaths(demo_id, player))
        labels.upsert(demo_id, rows)
    except labels.LabelError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return labels.for_demo(demo_id)

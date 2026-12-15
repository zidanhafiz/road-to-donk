"""Shared request parameters and lookups for the routes."""

from __future__ import annotations

from typing import Annotated, Literal

import polars as pl
from fastapi import HTTPException, Query

from road_to_donk import views
from road_to_donk.config import PLAYERS

PlayerKey = Literal[tuple(sorted(PLAYERS))]  # type: ignore[valid-type]  # enum in OpenAPI -> TS union
PlayerParam = Annotated[PlayerKey, Query(description="player key; default is the tool's owner")]
DEFAULT_PLAYER = views.PLAYER


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{what} not found")


def match_row(demo_id: str, player: str) -> dict:
    """The match_table row, or 404. Also the guard that keeps demo_id a known id: it becomes a
    path component (data/parsed/<demo_id>) further down."""
    if not views.has_data():
        raise not_found("match")
    M = views.match_table(player).filter(pl.col("demo_id") == demo_id)
    if M.is_empty():
        raise not_found(f"match {demo_id!r} for player {player!r}")
    return M.row(0, named=True)

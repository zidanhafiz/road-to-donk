"""Radar replay of one round (optionally with a ghost donk) and the radar images."""

from __future__ import annotations

import polars as pl
from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, JSONResponse

from road_to_donk import replay, store
from road_to_donk.api.deps import DEFAULT_PLAYER, PlayerParam, match_row, not_found
from road_to_donk.api.routes.matches import ghost_row
from road_to_donk.api.schemas import Replay

router = APIRouter(prefix="/api", tags=["replay"])


@router.get("/replay/{demo_id}/{round_num}", response_model=Replay)
def round_replay(demo_id: str, round_num: int, player: PlayerParam = DEFAULT_PLAYER,
                 start: int | None = Query(None, description="tick to start from (clamped to the round)"),
                 ghost_query: str | None = Query(None, description="query_id of a ghost option"),
                 ghost_rank: int = Query(1, ge=1)):
    match_row(demo_id, player)
    rounds = pl.read_parquet(store.demo_dir(demo_id) / "rounds.parquet", columns=["round_num"])
    if round_num not in rounds["round_num"].to_list():
        raise not_found(f"round {round_num}")
    ghost = ghost_row(demo_id, player, ghost_query, ghost_rank) if ghost_query else None
    if ghost is not None and ghost["round_num"] != round_num:
        raise not_found(f"ghost {ghost_query!r} in round {round_num}")
    payload = replay.build_payload(demo_id, round_num, player, start, ghost=ghost, embed_radar=False)
    # Tens of thousands of points: returned as is instead of being validated per request.
    # The Replay model still documents the shape (OpenAPI, TypeScript) and is checked in the tests.
    return JSONResponse(payload)


@router.get("/maps/{map_name}/radar.png", response_class=FileResponse,
            responses={200: {"content": {"image/png": {}}}})
def radar(map_name: str, lower: bool = False):
    path = replay.radar_file(map_name, lower)  # only maps awpy knows; no free-form paths
    if path is None:
        raise not_found(f"radar for {map_name!r}{' (lower)' if lower else ''}")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

"""Radar replay of one round (optionally with a ghost donk) and the radar images."""

from __future__ import annotations

import polars as pl
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse

from road_to_donk import references_match, replay, store
from road_to_donk.api.deps import DEFAULT_PLAYER, PlayerParam, match_row, not_found
from road_to_donk.api.routes.matches import ghost_row
from road_to_donk.api.schemas import Replay
from road_to_donk.config import REF_PLAYER

router = APIRouter(prefix="/api", tags=["replay"])


@router.get("/replay/{demo_id}/{round_num}", response_model=Replay)
def round_replay(demo_id: str, round_num: int, player: PlayerParam = DEFAULT_PLAYER,
                 start: int | None = Query(None, description="tick to start from (clamped to the round)"),
                 ghost_query: str | None = Query(None, description="query_id of a ghost option"),
                 ghost_rank: int = Query(1, ge=1),
                 ref_death: int | None = Query(None, description="death tick of a reference case in this round: "
                                                                 "play one of its examples as the ghost, synced "
                                                                 "at the decision point"),
                 ref_ex: int = Query(1, ge=1, description="which example of that case (1 = the first)")):
    match_row(demo_id, player)
    rounds = pl.read_parquet(store.demo_dir(demo_id) / "rounds.parquet", columns=["round_num"])
    if round_num not in rounds["round_num"].to_list():
        raise not_found(f"round {round_num}")
    if ghost_query and ref_death is not None:
        raise HTTPException(status_code=400, detail="one ghost at a time: ghost_query or ref_death")
    ghost = ghost_row(demo_id, player, ghost_query, ghost_rank) if ghost_query else None
    if ghost is not None and ghost["round_num"] != round_num:
        raise not_found(f"ghost {ghost_query!r} in round {round_num}")
    ref = reference_example(demo_id, round_num, player, ref_death, ref_ex) if ref_death is not None else None
    payload = replay.build_payload(demo_id, round_num, player, start, ghost=ghost, ref=ref)
    # Tens of thousands of points: returned as is instead of being validated per request.
    # The Replay model still documents the shape (OpenAPI, TypeScript) and is checked in the tests.
    return JSONResponse(payload)


def reference_example(demo_id: str, round_num: int, player: str, death_tick: int, n: int) -> tuple[dict, int]:
    """(example, the case's decision tick) for a reference ghost; 404 when the case or example does not
    exist, 409 for an example of another map (L3), which this radar cannot show."""
    if player == REF_PLAYER:
        raise not_found(f"references of {player}")
    doc = references_match.load_references(demo_id, player)
    case = references_match.find_case(doc, round_num, death_tick)
    if case is None:
        raise not_found(f"reference case at tick {death_tick} in round {round_num}")
    if not 1 <= n <= len(case["examples"]):
        raise not_found(f"example {n} of the reference case at tick {death_tick}")
    ex = case["examples"][n - 1]
    if ex["map"] != doc["map"]:
        raise HTTPException(status_code=409, detail=f"example {n} is from another map ({ex['map']})")
    return ex, int(case["decision_tick"])


@router.get("/maps/{map_name}/radar.png", response_class=FileResponse,
            responses={200: {"content": {"image/png": {}}}})
def radar(map_name: str, lower: bool = False):
    path = replay.radar_file(map_name, lower)  # only maps awpy knows; no free-form paths
    if path is None:
        raise not_found(f"radar for {map_name!r}{' (lower)' if lower else ''}")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

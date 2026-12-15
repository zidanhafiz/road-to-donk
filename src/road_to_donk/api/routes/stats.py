"""Progress over matches, the vs-donk benchmark, and FACEIT (Elo, matches without a demo)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from road_to_donk import faceit, views
from road_to_donk.api.deps import DEFAULT_PLAYER, PlayerParam
from road_to_donk.api.schemas import Benchmark, Faceit, Progress

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/progress", response_model=Progress)
def progress(player: PlayerParam = DEFAULT_PLAYER):
    if not views.has_data():
        return {"player": player, "matches": [], "donk": None}
    return {"player": player, **views.progress(player)}


@router.get("/benchmark", response_model=Benchmark)
def benchmark(map: str | None = Query(None, description="e.g. mirage; see `maps` in the response"),
              weapon: Literal["rifle", "sniper", "pistol", "smg", "heavy"] | None = None,
              appear: Literal["crosshair", "edge"] | None = Query(None, description="how the enemy appeared")):
    """Weapon and appear filters apply to the mechanics only, not to the death causes."""
    if not views.has_data():
        return {"maps": [], "mechanics": [], "death_rates": []}
    return views.benchmark(map, weapon, appear)


@router.get("/faceit", response_model=Faceit)
def faceit_state():
    return {"configured": bool(faceit.api_key()), "elo": faceit.elo_history(),
            "missing_demos": views.missing_demos() if views.has_data() else []}

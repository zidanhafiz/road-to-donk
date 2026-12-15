"""References (Phase 7 G5): what donk and other pros did in situations similar to each death."""

from __future__ import annotations

from fastapi import APIRouter

from road_to_donk import death_cost, references_match
from road_to_donk.api.deps import DEFAULT_PLAYER, PlayerParam, match_row
from road_to_donk.api.schemas import MatchReferences
from road_to_donk.config import REF_PLAYER, REFERENCES_VERSION

router = APIRouter(prefix="/api", tags=["references"])


@router.get("/references/{demo_id}", response_model=MatchReferences)
def match_references(demo_id: str, player: PlayerParam = DEFAULT_PLAYER):
    """Every death of the player with its reference result. Built on the first request (seconds),
    then cached until an input changes. The reference player (donk) has no cases."""
    row = match_row(demo_id, player)
    if player == REF_PLAYER:
        return {"demo_id": demo_id, "player": player, "map": str(row.get("map", "")).removeprefix("de_"),
                "references_version": REFERENCES_VERSION, "n_ref_demos": 0, "seconds": 0.0, "cases": []}
    doc = references_match.load_references(demo_id, player)
    cases = [c | {"short": death_cost.death_reference(c, doc["map"])} for c in doc["cases"]]
    return {**{k: doc[k] for k in ("demo_id", "player", "map", "references_version", "seconds")},
            "cases": cases, "n_ref_demos": len(doc["ref_demos"])}

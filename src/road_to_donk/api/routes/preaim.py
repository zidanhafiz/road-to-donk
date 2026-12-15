"""Pre-aim map, "donk's eyes" (Phase 7 G6): donk's common angles per cell of one map and side.

The response models live here (not in schemas.py) so the G6 layer stays one self-contained module.
"""

from __future__ import annotations

from typing import Literal

import awpy.data
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from road_to_donk import preaim
from road_to_donk.api.deps import not_found
from road_to_donk.config import (
    PREAIM_CELL_UNITS, PREAIM_DRAW_MIN_SHARE, PREAIM_MATCH_DEG, PREAIM_MIN_DEMOS, PREAIM_MIN_SAMPLES,
    PREAIM_SAMPLE_HZ, PREAIM_VERSION,
)
from road_to_donk.replay import _map

router = APIRouter(prefix="/api", tags=["preaim"])

PreaimSource = Literal["all", "pro", "faceit"]


class PreaimCell(BaseModel):
    """One cell with enough donk data. World square: [cx, cx + 1) x [cy, cy + 1) times cell_units."""

    layer: int = Field(description="0 upper radar, 1 lower radar (two-level maps)")
    cx: int
    cy: int
    n: int = Field(description="donk's view samples in the cell (1 / sample_hz seconds each)")
    demos: int
    angles: list[list[float]] = Field(
        description="common angles, best first: [centre_deg, share]; centre in the yaw convention "
                    "(0 = +x, 90 = +y), share of donk's time in the cell within +-window_deg/2 of it")


class PreaimMap(BaseModel):
    map: str
    side: Literal["CT", "T"]
    source: PreaimSource
    version: int
    cell_units: float
    window_deg: float = Field(description="full width of an angle (wedge)")
    min_share: float = Field(description="angles below this share are left out")
    min_samples: int
    min_demos: int
    sample_hz: float
    pos_x: float = Field(description="radar transform: px = (x - pos_x) / scale")
    pos_y: float = Field(description="radar transform: py = (pos_y - y) / scale")
    scale: float
    lower_max: float | None = Field(description="z below this is on the lower radar; null for one-level maps")
    cells: list[PreaimCell]


@router.get("/preaim/{map_name}", response_model=PreaimMap)
def preaim_map(map_name: str, side: Literal["CT", "T"] = Query(description="the viewed player's side"),
               source: PreaimSource = Query("all", description="donk's demos: both sources, pro or FACEIT")):
    full = map_name if map_name.startswith("de_") else f"de_{map_name}"
    if full not in awpy.data.map_data():  # only maps awpy knows
        raise not_found(f"map {map_name!r}")
    m = _map(full)
    cells = preaim.map_cells(full, side, source)
    return PreaimMap(
        map=full.removeprefix("de_"), side=side, source=source, version=PREAIM_VERSION,
        cell_units=PREAIM_CELL_UNITS, window_deg=2 * PREAIM_MATCH_DEG, min_share=PREAIM_DRAW_MIN_SHARE,
        min_samples=PREAIM_MIN_SAMPLES, min_demos=PREAIM_MIN_DEMOS, sample_hz=PREAIM_SAMPLE_HZ,
        pos_x=m["pos_x"], pos_y=m["pos_y"], scale=m["scale"], lower_max=m["lower_max"],
        cells=[
            PreaimCell(layer=r["layer"], cx=r["cx"], cy=r["cy"], n=r["n"], demos=r["demos"],
                       angles=[[float(a), round(float(s), 3)] for a, s in zip(r["angle_deg"], r["angle_share"])])
            for r in (cells.iter_rows(named=True) if cells.height else [])
        ],
    )

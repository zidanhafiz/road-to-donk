"""Per tick: apakah pemain target T bisa melihat tiap musuh E.

Untuk tiap tick live dan tiap pasangan (T, E) yang sama-sama hidup:
  los      ray-cast awpy dari mata T ke kepala ATAU dada E tidak terhalang mesh map,
           dan tidak menembus bola smoke yang sedang aktif
  in_fov   kepala atau dada E ada di dalam frustum pandangan T (FOV 4:3)
  ray_vis  titik yang sama lolos LOS dan FOV  -> "musuh terlihat" (metode utama)
  spotted  bit slot T menyala di m_bSpottedByMask milik E (flag server; hanya pembanding,
           telat ~170-300 ms, lihat log keputusan)

Bot (steamid 0) tidak dihitung sebagai musuh: identitasnya tidak unik di data tick.
"""

from __future__ import annotations

import numpy as np
import polars as pl
from awpy import VisibilityChecker

from road_to_donk.config import CHEST_FRAC, SMOKE_RADIUS, SMOKE_Z_OFFSET, VIEW_Z_FALLBACK
from road_to_donk.geometry import forward_vectors, in_frustum


def smoke_blocked(tick, a, b, smokes: pl.DataFrame) -> np.ndarray:
    """True kalau segmen a->b lewat dalam SMOKE_RADIUS dari pusat smoke aktif."""
    blocked = np.zeros(len(tick), dtype=bool)
    for s, e, x, y, z in smokes.select("start_tick", "end_tick", "x", "y", "z").iter_rows():
        m = (tick >= s) & (tick <= e)
        if not m.any():
            continue
        c = np.array([x, y, z + SMOKE_Z_OFFSET])
        aa, bb = a[m], b[m]
        ab = bb - aa
        t = np.clip(np.einsum("ij,ij->i", c - aa, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-9), 0, 1)
        closest = aa + ab * t[:, None]
        blocked[m] |= np.linalg.norm(closest - c, axis=1) < SMOKE_RADIUS
    return blocked


def _view(col: str) -> pl.Expr:
    # view_z kadang ~14 di frame transisi; jatuhkan ke tinggi berdiri
    return pl.when(pl.col(col) < 20).then(VIEW_Z_FALLBACK).otherwise(pl.col(col)).alias(col)


def build_pairs(
    ticks: pl.DataFrame,
    target_steamid: int,
    target_slot: int,
    checker: VisibilityChecker,
    smokes: pl.DataFrame,
) -> pl.DataFrame:
    """Satu baris per (tick, musuh hidup) selama T hidup."""
    alive = ticks.filter((pl.col("health") > 0) & pl.col("team_num").is_in([2, 3]))
    T = alive.filter(pl.col("steamid") == target_steamid).select(
        "tick", "round_num", pl.col("team_num").alias("t_team"),
        pl.col("x").alias("tx"), pl.col("y").alias("ty"), pl.col("z").alias("tz"),
        pl.col("view_z").alias("t_view"), "pitch", "yaw",
        pl.col("vx").alias("t_vx"), pl.col("vy").alias("t_vy"), pl.col("vz").alias("t_vz"),
        pl.col("scoped").alias("t_scoped"), pl.col("flash_duration").alias("t_flash"),
    )
    E = alive.filter((pl.col("steamid") != target_steamid) & (pl.col("steamid") > 0)).select(
        "tick", pl.col("steamid").alias("enemy"), pl.col("team_num").alias("e_team"),
        pl.col("x").alias("ex"), pl.col("y").alias("ey"), pl.col("z").alias("ez"),
        pl.col("view_z").alias("e_view"), "spotted_mask",
    )
    pairs = T.join(E, on="tick").filter(pl.col("t_team") != pl.col("e_team"))
    pairs = pairs.with_columns(
        ((pl.col("spotted_mask") // (1 << target_slot)) % 2 == 1).alias("spotted"),
        _view("t_view"),
        _view("e_view"),
    )

    eye = pairs.select("tx", "ty", pl.col("tz") + pl.col("t_view")).to_numpy().astype(np.float64)
    head = pairs.select("ex", "ey", pl.col("ez") + pl.col("e_view")).to_numpy().astype(np.float64)
    chest = pairs.select("ex", "ey", pl.col("ez") + pl.col("e_view") * CHEST_FRAC).to_numpy().astype(np.float64)
    tick = pairs["tick"].to_numpy()

    los_head = checker.is_visible_many(eye, head).to_numpy() & ~smoke_blocked(tick, eye, head, smokes)
    los_chest = checker.is_visible_many(eye, chest).to_numpy() & ~smoke_blocked(tick, eye, chest, smokes)

    f, r, u = forward_vectors(pairs["pitch"].to_numpy(), pairs["yaw"].to_numpy())
    fov_head = in_frustum(head - eye, f, r, u)
    fov_chest = in_frustum(chest - eye, f, r, u)

    return pairs.with_columns(
        pl.Series("los", los_head | los_chest),
        pl.Series("in_fov", fov_head | fov_chest),
        pl.Series("ray_vis", (los_head & fov_head) | (los_chest & fov_chest)),
        pl.Series("dist", np.linalg.norm(head - eye, axis=1)),
    ).drop("spotted_mask")

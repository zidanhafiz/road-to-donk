"""Per tick: apakah pemain target T bisa melihat tiap musuh E.

Untuk tiap tick live dan tiap pasangan (T, E) yang sama-sama hidup:
  los      ray-cast awpy dari mata T ke kepala ATAU dada E tidak terhalang mesh map,
           dan tidak menembus bola smoke yang sedang aktif
  in_fov   kepala atau dada E ada di dalam frustum pandangan T (FOV 4:3)
  ray_vis  titik yang sama lolos LOS dan FOV  -> "musuh terlihat" (metode utama)
  spotted  bit slot T menyala di m_bSpottedByMask milik E (flag server; hanya pembanding,
           telat ~170-300 ms, lihat log keputusan)

build_seen_by menghitung arah sebaliknya (E melihat T) untuk death review.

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


def ray_visibility(viewer_eye, target_foot_z_view, pitch, yaw, tick, checker, smokes):
    """LOS (map + smoke) dan FOV dari mata viewer ke kepala/dada target.

    viewer_eye: (n, 3); target_foot_z_view: (n, 4) = x, y, z kaki, view offset target.
    Mengembalikan (los, in_fov, ray_vis, dist) sebagai array numpy.
    """
    tx, ty, tz, tv = (target_foot_z_view[:, i] for i in range(4))
    head = np.stack([tx, ty, tz + tv], axis=1)
    chest = np.stack([tx, ty, tz + tv * CHEST_FRAC], axis=1)
    if len(tick) == 0:
        e = np.zeros(0, dtype=bool)
        return e, e, e, np.zeros(0)
    los_head = checker.is_visible_many(viewer_eye, head).to_numpy() & ~smoke_blocked(tick, viewer_eye, head, smokes)
    los_chest = checker.is_visible_many(viewer_eye, chest).to_numpy() & ~smoke_blocked(tick, viewer_eye, chest, smokes)
    f, r, u = forward_vectors(pitch, yaw)
    fov_head = in_frustum(head - viewer_eye, f, r, u)
    fov_chest = in_frustum(chest - viewer_eye, f, r, u)
    return (
        los_head | los_chest,
        fov_head | fov_chest,
        (los_head & fov_head) | (los_chest & fov_chest),
        np.linalg.norm(head - viewer_eye, axis=1),
    )


def _alive(ticks: pl.DataFrame) -> pl.DataFrame:
    return ticks.filter((pl.col("health") > 0) & pl.col("team_num").is_in([2, 3]))


def build_pairs(
    ticks: pl.DataFrame,
    target_steamid: int,
    target_slot: int,
    checker: VisibilityChecker,
    smokes: pl.DataFrame,
) -> pl.DataFrame:
    """Satu baris per (tick, musuh hidup) selama T hidup: apakah T melihat musuh itu."""
    alive = _alive(ticks)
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
        pl.col("vx").alias("e_vx"), pl.col("vy").alias("e_vy"),  # enemy velocity for peek_type
    )
    pairs = T.join(E, on="tick").filter(pl.col("t_team") != pl.col("e_team"))
    pairs = pairs.with_columns(
        ((pl.col("spotted_mask") // (1 << target_slot)) % 2 == 1).alias("spotted"),
        _view("t_view"),
        _view("e_view"),
    )
    eye = pairs.select("tx", "ty", pl.col("tz") + pl.col("t_view")).to_numpy().astype(np.float64)
    tgt = pairs.select("ex", "ey", "ez", "e_view").to_numpy().astype(np.float64)
    los, in_fov, ray_vis, dist = ray_visibility(
        eye, tgt, pairs["pitch"].to_numpy(), pairs["yaw"].to_numpy(), pairs["tick"].to_numpy(), checker, smokes
    )
    return pairs.with_columns(
        pl.Series("los", los), pl.Series("in_fov", in_fov), pl.Series("ray_vis", ray_vis), pl.Series("dist", dist),
    ).drop("spotted_mask")


def build_seen_by(
    ticks: pl.DataFrame,
    target_steamid: int,
    checker: VisibilityChecker,
    smokes: pl.DataFrame,
) -> pl.DataFrame:
    """Arah sebaliknya: tick di mana musuh E melihat T (ray-cast + FOV milik E).

    Hanya baris ray_vis = True yang disimpan: tick, round_num, viewer (steamid E).
    """
    alive = _alive(ticks)
    T = alive.filter(pl.col("steamid") == target_steamid).select(
        "tick", "round_num", pl.col("team_num").alias("t_team"),
        pl.col("x").alias("tx"), pl.col("y").alias("ty"), pl.col("z").alias("tz"), pl.col("view_z").alias("t_view"),
    )
    V = alive.filter((pl.col("steamid") != target_steamid) & (pl.col("steamid") > 0)).select(
        "tick", pl.col("steamid").alias("viewer"), pl.col("team_num").alias("v_team"),
        pl.col("x").alias("vx_"), pl.col("y").alias("vy_"), pl.col("z").alias("vz_"),
        pl.col("view_z").alias("v_view"), "pitch", "yaw",
    )
    p = T.join(V, on="tick").filter(pl.col("t_team") != pl.col("v_team")).with_columns(_view("t_view"), _view("v_view"))
    eye = p.select("vx_", "vy_", pl.col("vz_") + pl.col("v_view")).to_numpy().astype(np.float64)
    tgt = p.select("tx", "ty", "tz", "t_view").to_numpy().astype(np.float64)
    _, _, ray_vis, _ = ray_visibility(
        eye, tgt, p["pitch"].to_numpy(), p["yaw"].to_numpy(), p["tick"].to_numpy(), checker, smokes
    )
    return p.with_columns(pl.Series("ray_vis", ray_vis)).filter("ray_vis").select("tick", "round_num", "viewer")

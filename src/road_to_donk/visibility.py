"""Langkah 4 spike: kapan target pertama kali melihat musuh, dengan dua metode.

Untuk tiap tick live dan tiap pasangan (target T, musuh E) yang sama-sama hidup:
  spotted  : bit slot T menyala di m_bSpottedByMask milik E (flag dari server)
  los      : ray-cast awpy dari mata T ke kepala ATAU dada E tidak terhalang mesh map,
             dan tidak menembus bola smoke yang sedang aktif
  in_fov   : kepala atau dada E ada di dalam frustum pandangan T
  ray_vis  : los & in_fov  (metode b)

Engagement = rangkaian tick kontak (ray_vis | spotted) antara T dan satu musuh dalam satu
ronde; jeda > GAP_TICKS memutus engagement ("kontak putus").
"""

from __future__ import annotations

import math

import numpy as np
import polars as pl
from awpy import VisibilityChecker

# FOV: CS2 fov 90 pada 4:3 -> horizontal +-45 deg, vertikal +-36.87 deg (tan = 0.75).
# Di 16:9 horizontal melebar ke +-53.13 deg (Hor+). Default di sini 4:3 (lebih konservatif).
HFOV_HALF_DEG = 45.0
VFOV_HALF_DEG = math.degrees(math.atan(0.75))
SMOKE_RADIUS = 144.0  # kira-kira jari-jari volume smoke CS2, Hammer units
SMOKE_Z_OFFSET = 64.0  # pusat bola di atas titik ledak
GAP_TICKS = 64  # 1 detik di 64 tick
UTILITY_WEAPONS = ("hegrenade", "inferno", "molotov", "incgrenade", "flashbang", "smokegrenade", "decoy", "world")


def forward_vectors(pitch_deg: np.ndarray, yaw_deg: np.ndarray):
    """Basis pandangan. Konvensi Source: yaw 0 = +X, 90 = +Y; pitch positif = menunduk."""
    p, y = np.radians(pitch_deg), np.radians(yaw_deg)
    f = np.stack([np.cos(p) * np.cos(y), np.cos(p) * np.sin(y), -np.sin(p)], axis=1)
    r = np.stack([np.sin(y), -np.cos(y), np.zeros_like(y)], axis=1)
    u = np.cross(r, f)
    return f, r, u


def in_frustum(d: np.ndarray, f, r, u, hfov=HFOV_HALF_DEG, vfov=VFOV_HALF_DEG) -> np.ndarray:
    xf = np.einsum("ij,ij->i", d, f)
    xr = np.einsum("ij,ij->i", d, r)
    xu = np.einsum("ij,ij->i", d, u)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (xf > 0) & (np.abs(xr / xf) <= math.tan(math.radians(hfov))) & (
            np.abs(xu / xf) <= math.tan(math.radians(vfov))
        )


def _smoke_blocked(tick, a, b, smokes: pl.DataFrame) -> np.ndarray:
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


def build_pairs(p: dict, checker: VisibilityChecker, smokes: pl.DataFrame) -> pl.DataFrame:
    sid, slot = p["target_steamid"], p["slots"][p["target_steamid"]]
    ticks = p["ticks"].filter(pl.col("health") > 0)
    T = ticks.filter(pl.col("steamid") == sid).select(
        "tick", "round_num", pl.col("team_num").alias("t_team"),
        pl.col("x").alias("tx"), pl.col("y").alias("ty"), pl.col("z").alias("tz"),
        pl.col("view_z").alias("t_view"), "pitch", "yaw",
        pl.col("vx").alias("t_vx"), pl.col("vy").alias("t_vy"), pl.col("vz").alias("t_vz"),
        pl.col("scoped").alias("t_scoped"),
    )
    E = ticks.filter(pl.col("steamid") != sid).select(
        "tick", pl.col("steamid").alias("enemy"), pl.col("team_num").alias("e_team"),
        pl.col("x").alias("ex"), pl.col("y").alias("ey"), pl.col("z").alias("ez"),
        pl.col("view_z").alias("e_view"), "spotted_mask",
    )
    pairs = T.join(E, on="tick").filter(pl.col("t_team") != pl.col("e_team"))
    pairs = pairs.with_columns(
        ((pl.col("spotted_mask") // (1 << slot)) % 2 == 1).alias("spotted"),
        # view_z kadang ~14 di frame transisi; jatuhkan ke 64 (berdiri)
        pl.when(pl.col("t_view") < 20).then(64.0).otherwise(pl.col("t_view")).alias("t_view"),
        pl.when(pl.col("e_view") < 20).then(64.0).otherwise(pl.col("e_view")).alias("e_view"),
    )

    eye = pairs.select("tx", "ty", pl.col("tz") + pl.col("t_view")).to_numpy().astype(np.float64)
    head = pairs.select("ex", "ey", pl.col("ez") + pl.col("e_view")).to_numpy().astype(np.float64)
    chest = pairs.select("ex", "ey", pl.col("ez") + pl.col("e_view") * 0.65).to_numpy().astype(np.float64)
    tick = pairs["tick"].to_numpy()

    los_head = checker.is_visible_many(eye, head).to_numpy() & ~_smoke_blocked(tick, eye, head, smokes)
    los_chest = checker.is_visible_many(eye, chest).to_numpy() & ~_smoke_blocked(tick, eye, chest, smokes)

    f, r, u = forward_vectors(pairs["pitch"].to_numpy(), pairs["yaw"].to_numpy())
    fov_head = in_frustum(head - eye, f, r, u)
    fov_chest = in_frustum(chest - eye, f, r, u)

    los = los_head | los_chest
    in_fov = fov_head | fov_chest
    ray_vis = (los_head & fov_head) | (los_chest & fov_chest)
    return pairs.with_columns(
        pl.Series("los", los), pl.Series("in_fov", in_fov), pl.Series("ray_vis", ray_vis),
        pl.Series("dist", np.linalg.norm(head - eye, axis=1)),
    ).drop("spotted_mask")


def _first(col: str, name: str) -> pl.Expr:
    return pl.col("tick").filter(pl.col(col)).min().alias(name)


def engagements(pairs: pl.DataFrame, p: dict) -> pl.DataFrame:
    sid = p["target_steamid"]
    c = pairs.filter(pl.col("ray_vis") | pl.col("spotted")).sort("round_num", "enemy", "tick")
    c = c.with_columns(
        (pl.col("tick").diff().over("round_num", "enemy").fill_null(GAP_TICKS + 1) > GAP_TICKS)
        .cum_sum().over("round_num", "enemy").alias("seg")
    )
    eng = c.group_by("round_num", "enemy", "seg").agg(
        pl.col("tick").min().alias("start_tick"),
        pl.col("tick").max().alias("end_tick"),
        _first("ray_vis", "first_ray"),
        _first("spotted", "first_spot"),
        _first("los", "first_los"),
        pl.len().alias("contact_ticks"),
    )

    dmg = p["damages"].filter(~pl.col("weapon").is_in(UTILITY_WEAPONS))
    given = dmg.filter(pl.col("attacker_steamid") == sid).select("tick", pl.col("victim_steamid").alias("enemy"))
    taken = dmg.filter(pl.col("victim_steamid") == sid).select("tick", pl.col("attacker_steamid").alias("enemy"))

    def _window_first(events: pl.DataFrame, name: str) -> pl.DataFrame:
        j = eng.select("round_num", "enemy", "seg", "start_tick", "end_tick").join(events, on="enemy")
        j = j.filter((pl.col("tick") >= pl.col("start_tick")) & (pl.col("tick") <= pl.col("end_tick") + GAP_TICKS))
        return j.group_by("round_num", "enemy", "seg").agg(pl.col("tick").min().alias(name))

    eng = eng.join(_window_first(given, "first_dmg_given"), on=["round_num", "enemy", "seg"], how="left")
    eng = eng.join(_window_first(taken, "first_dmg_taken"), on=["round_num", "enemy", "seg"], how="left")
    tr = p["tick_rate"]
    return eng.with_columns(
        ((pl.col("first_spot") - pl.col("first_ray")) * 1000 / tr).alias("spot_minus_ray_ms"),
        ((pl.col("first_spot") - pl.col("first_los")) * 1000 / tr).alias("spot_minus_los_ms"),
        (pl.col("first_dmg_given").is_not_null() | pl.col("first_dmg_taken").is_not_null()).alias("duel"),
    ).sort("round_num", "start_tick")

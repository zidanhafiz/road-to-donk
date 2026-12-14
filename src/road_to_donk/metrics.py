"""Langkah 5 spike: metrik mekanik per engagement (titik nol = first_ray dari langkah 4).

Crosshair error (derajat) di tick first_ray, terhadap titik kepala musuh:
  d      = kepala_musuh - mata_target
  f      = (cos p cos y, cos p sin y, -sin p)       # arah pandang, konvensi Source
  theta  = arccos( f . d / |d| )                     # sudut total antara crosshair & kepala
  d_yaw  = wrap180( atan2(d_y, d_x) - yaw )          # komponen horizontal
  d_pitch= ( -atan2(d_z, hypot(d_x, d_y)) ) - pitch  # komponen vertikal (+ = crosshair di atas kepala)

time_to_damage   = first_dmg_given - first_ray  (ms)
time_to_shot     = tembakan pertama ke musuh ini - first_ray (ms)
speed_first_shot = |(vx, vy)| pemain di tick tembakan pertama (u/s)
"""

from __future__ import annotations

import numpy as np
import polars as pl

from road_to_donk.visibility import GAP_TICKS

NON_GUN = "knife|bayonet|grenade|flashbang|smoke|molotov|incgrenade|decoy|c4|taser|healthshot"
# Kecepatan maksimum (u/s) senjata umum CS2; "akurat" ~ <= 34% dari max (aproksimasi).
MAX_SPEED = {
    "ak47": 215, "m4a1": 225, "m4a1_silencer": 225, "galilar": 215, "famas": 220, "aug": 220,
    "sg556": 210, "awp": 200, "ssg08": 230, "deagle": 230, "glock": 240, "hkp2000": 240,
    "usp_silencer": 240, "p250": 240, "fiveseven": 240, "tec9": 240, "cz75a": 240,
    "elite": 240, "revolver": 220, "mp9": 240, "mac10": 240, "mp7": 220, "mp5sd": 235,
    "ump45": 230, "p90": 230, "bizon": 240, "nova": 220, "xm1014": 215, "mag7": 225,
    "sawedoff": 210, "m249": 195, "negev": 150, "g3sg1": 215, "scar20": 215,
}


def angular_error(pitch, yaw, eye, target):
    """Kembalikan (theta, d_yaw, d_pitch) dalam derajat, vektorisasi numpy."""
    d = target - eye
    p, y = np.radians(pitch), np.radians(yaw)
    f = np.stack([np.cos(p) * np.cos(y), np.cos(p) * np.sin(y), -np.sin(p)], axis=1)
    cos_t = np.einsum("ij,ij->i", f, d) / np.linalg.norm(d, axis=1)
    theta = np.degrees(np.arccos(np.clip(cos_t, -1, 1)))
    yaw_to = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    pitch_to = -np.degrees(np.arctan2(d[:, 2], np.hypot(d[:, 0], d[:, 1])))
    d_yaw = (yaw_to - yaw + 180) % 360 - 180
    # pitch Source: positif = menunduk. Crosshair di atas kepala => pitch < pitch_to.
    d_pitch = pitch_to - pitch  # + = crosshair di atas titik kepala
    return theta, d_yaw, d_pitch


def _with_angles(pairs: pl.DataFrame) -> pl.DataFrame:
    eye = pairs.select("tx", "ty", pl.col("tz") + pl.col("t_view")).to_numpy().astype(np.float64)
    head = pairs.select("ex", "ey", pl.col("ez") + pl.col("e_view")).to_numpy().astype(np.float64)
    theta, d_yaw, d_pitch = angular_error(pairs["pitch"].to_numpy(), pairs["yaw"].to_numpy(), eye, head)
    return pairs.with_columns(
        pl.Series("xh_err", theta), pl.Series("xh_dyaw", d_yaw), pl.Series("xh_dpitch", d_pitch),
        (pl.col("t_vx") ** 2 + pl.col("t_vy") ** 2).sqrt().alias("speed"),
    )


def engagement_metrics(pairs: pl.DataFrame, eng: pl.DataFrame, shots: pl.DataFrame, tick_rate: float) -> pl.DataFrame:
    pa = _with_angles(pairs)

    # 1) Crosshair error di tick first_ray (musuh baru terlihat)
    at_seen = eng.filter(pl.col("first_ray").is_not_null()).join(
        pa.select(pl.col("tick").alias("first_ray"), "enemy", "xh_err", "xh_dyaw", "xh_dpitch", "dist", "t_scoped"),
        on=["first_ray", "enemy"], how="left",
    )

    # 2) Atribusi tembakan: tiap tembakan senjata ke musuh ray_vis yang paling dekat ke crosshair
    gun = shots.filter(~pl.col("weapon").str.contains(NON_GUN)).select(
        "tick", pl.col("weapon").str.replace("weapon_", "").alias("weapon")
    )
    # Pakai keadaan 1 tick SEBELUM tembakan: pada one-tap, musuh sudah health 0 di tick tembakan
    # sehingga baris pasangannya hilang (bias terhadap pemain yang sering one-tap).
    pre = pa.filter("ray_vis").select((pl.col("tick") + 1).alias("tick"), "enemy", "xh_err", "speed")
    cand = gun.join(pre, on="tick")
    assigned = cand.sort("xh_err").group_by("tick", maintain_order=True).first()

    j = at_seen.select("round_num", "enemy", "seg", "first_ray", "end_tick").join(assigned, on="enemy")
    j = j.filter((pl.col("tick") >= pl.col("first_ray")) & (pl.col("tick") <= pl.col("end_tick") + GAP_TICKS))
    first_shot = j.sort("tick").group_by("round_num", "enemy", "seg").agg(
        pl.col("tick").first().alias("first_shot"),
        pl.col("weapon").first().alias("weapon"),
        pl.col("speed").first().alias("speed_first_shot"),
        pl.col("xh_err").first().alias("xh_err_at_shot"),
        pl.len().alias("shots_in_eng"),
    )
    out = at_seen.join(first_shot, on=["round_num", "enemy", "seg"], how="left")
    ms = 1000.0 / tick_rate
    return out.with_columns(
        ((pl.col("first_dmg_given") - pl.col("first_ray")) * ms).alias("ttd_ms"),
        ((pl.col("first_shot") - pl.col("first_ray")) * ms).alias("tts_ms"),
        (pl.col("speed_first_shot")
         <= 0.34 * pl.col("weapon").replace_strict(MAX_SPEED, default=None, return_dtype=pl.Float64)
         ).alias("accurate_speed"),
    )

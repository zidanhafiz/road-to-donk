"""Metrik mekanik per engagement. Satu baris per engagement (n sama dengan engagements).

Titik nol semua metrik waktu = first_seen_tick (ray-cast + FOV). Angka milidetik adalah
perkiraan sudut pandang server, bukan reaction time.

  crosshair_err_deg  sudut crosshair -> kepala musuh saat first-seen. HANYA untuk
                     appear_type "crosshair"; null untuk "edge" (ekornya menyesatkan).
  xh_err_deg         sudut yang sama untuk semua engagement (termasuk edge)
  ttd_ms             first_dmg_given - first_seen   (time-to-damage)
  tts_ms             first_shot - first_seen        (time-to-first-shot)
  speed_first_shot   kecepatan horizontal T di tembakan pertama (u/s)
  accurate_speed     speed_first_shot <= ACCURATE_SPEED_FRAC * kecepatan maks senjata
  spot_minus_seen_ms first_spot - first_seen (positif = flag spotted lebih telat)
"""

from __future__ import annotations

import polars as pl

from road_to_donk.config import ACCURATE_SPEED_FRAC, MAX_SPEED


def engagement_metrics(eng: pl.DataFrame, tick_rate: float) -> pl.DataFrame:
    ms = 1000.0 / tick_rate
    max_speed = pl.col("weapon").replace_strict(MAX_SPEED, default=None, return_dtype=pl.Float64)
    return eng.select(
        "engagement_id",
        pl.when(pl.col("appear_type") == "crosshair").then(pl.col("xh_err")).alias("crosshair_err_deg"),
        pl.col("xh_err").alias("xh_err_deg"),
        pl.col("xh_dyaw").alias("xh_dyaw_deg"),
        pl.col("xh_dpitch").alias("xh_dpitch_deg"),
        ((pl.col("first_dmg_given_tick") - pl.col("first_seen_tick")) * ms).alias("ttd_ms"),
        ((pl.col("first_shot_tick") - pl.col("first_seen_tick")) * ms).alias("tts_ms"),
        "speed_first_shot",
        (pl.col("speed_first_shot") <= ACCURATE_SPEED_FRAC * max_speed).alias("accurate_speed"),
        ((pl.col("first_spot_tick") - pl.col("first_seen_tick")) * ms).alias("spot_minus_seen_ms"),
    )

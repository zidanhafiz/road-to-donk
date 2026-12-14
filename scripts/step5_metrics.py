"""Langkah 5: crosshair error, time-to-damage, kecepatan tembakan pertama, jkowi vs donk."""
from pathlib import Path
import numpy as np
import polars as pl
from road_to_donk.parse import load
from road_to_donk.metrics import angular_error, engagement_metrics

# Uji rumus: mata di origin, menatap +X (yaw 0, pitch 0)
eye = np.zeros((4, 3)); P = np.zeros(4); Y = np.zeros(4)
tgt = np.array([[100, 0, 0], [100, 100, 0], [100, 0, 100], [0, -100, 0]], float)
th, dy, dp = angular_error(P, Y, eye, tgt)
print("uji rumus theta:", th.round(2), "d_yaw:", dy.round(2), "d_pitch:", dp.round(2))

frames = []
for d in sorted(Path("data/parsed").iterdir()):
    p = load(d)
    pairs = pl.read_parquet(d / "pairs.parquet"); eng = pl.read_parquet(d / "engagements.parquet")
    m = engagement_metrics(pairs, eng, p["shots"], p["tick_rate"])
    frames.append(m.with_columns(pl.lit(p["target_name"]).alias("player"), pl.lit(p["map_name"][3:]).alias("map")))
M = pl.concat(frames, how="diagonal_relaxed")
M.write_parquet("data/metrics_all.parquet")

# Set analisis: engagement di mana target ikut duel (menembak atau memberi damage)
A = M.filter(pl.col("first_shot").is_not_null() | pl.col("first_dmg_given").is_not_null())
def q(c, x): return pl.col(c).quantile(x).round(1)
summary = lambda df, by: df.group_by(by).agg(
    pl.len().alias("n_eng"),
    q("xh_err", .25).alias("xh_p25"), q("xh_err", .5).alias("xh_med"), q("xh_err", .75).alias("xh_p75"),
    (pl.col("xh_err") < 5).mean().mul(100).round(1).alias("xh<5deg_%"),
    pl.col("xh_dyaw").abs().median().round(1).alias("|dyaw|_med"),
    pl.col("xh_dpitch").abs().median().round(1).alias("|dpitch|_med"),
    pl.col("xh_dpitch").median().round(1).alias("dpitch_med"),
    pl.col("ttd_ms").drop_nulls().len().alias("n_ttd"),
    q("ttd_ms", .5).alias("ttd_med"), q("tts_ms", .5).alias("tts_med"),
    q("speed_first_shot", .5).alias("spd_med"),
    pl.col("accurate_speed").mean().mul(100).round(1).alias("acc_speed_%"),
    pl.col("dist").median().round(0).alias("dist_med"),
).sort(by)
pl.Config.set_tbl_cols(30); pl.Config.set_tbl_width_chars(260)
print("\n== Per pemain =="); print(summary(A, ["player"]))
print("\n== Per pemain x map (Ancient & Mirage dimainkan keduanya) =="); print(summary(A, ["player", "map"]))
print("\nweapon first shot:"); print(A.group_by("player", "weapon").len().sort("player", "len", descending=[False, True]).group_by("player", maintain_order=True).head(4))

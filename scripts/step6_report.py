"""Langkah 6: tabel ringkas (CSV + Markdown) dan histogram perbandingan (PNG) di output/."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import polars as pl

OUT = Path("output")
OUT.mkdir(exist_ok=True)

# Palet referensi dataviz (slot kategori tetap): 1 = jkowi, 2 = donk
COLORS = {"jkowi": "#257de0", "donk666": "#f47230"}
LABEL = {"jkowi": "jkowi (saya)", "donk666": "donk"}
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2,
    "ytick.color": INK2, "axes.titlecolor": INK, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "legend.labelcolor": INK2, "figure.facecolor": "white",
})

M = pl.read_parquet("data/metrics_all.parquet")
A = M.filter(pl.col("first_shot").is_not_null() | pl.col("first_dmg_given").is_not_null())
E = pl.read_parquet("data/engagements_all.parquet")
PLAYERS = ["jkowi", "donk666"]

# ---------- Tabel ----------
def agg(df: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    return df.group_by(by).agg(
        pl.len().alias("engagement"),
        pl.col("xh_err").median().round(1).alias("crosshair_err_med_deg"),
        pl.col("xh_err").quantile(0.75).round(1).alias("crosshair_err_p75_deg"),
        (pl.col("xh_err") < 5).mean().mul(100).round(0).alias("pct_err_under_5deg"),
        pl.col("xh_dyaw").abs().median().round(1).alias("abs_dyaw_med_deg"),
        pl.col("xh_dpitch").abs().median().round(1).alias("abs_dpitch_med_deg"),
        pl.col("ttd_ms").median().round(0).alias("ttd_med_ms"),
        pl.col("tts_ms").median().round(0).alias("time_to_shot_med_ms"),
        pl.col("speed_first_shot").median().round(0).alias("speed_first_shot_med_ups"),
        pl.col("accurate_speed").mean().mul(100).round(0).alias("pct_first_shot_accurate_speed"),
    ).sort(by)

per_player = agg(A, ["player"])
per_map = agg(A, ["player", "map"])
both = E.filter(pl.col("first_ray").is_not_null() & pl.col("first_spot").is_not_null())
spot = both.group_by("player").agg(
    pl.len().alias("engagement_both_methods"),
    pl.col("spot_minus_ray_ms").quantile(0.25).alias("p25_ms"),
    pl.col("spot_minus_ray_ms").median().alias("median_ms"),
    pl.col("spot_minus_ray_ms").quantile(0.75).alias("p75_ms"),
    (pl.col("spot_minus_ray_ms") > 0).mean().mul(100).round(0).alias("pct_spotted_later"),
).sort("player")
dmg = E.filter(pl.col("first_dmg_given").is_not_null()).group_by("player").agg(
    (pl.col("first_spot").is_null() | (pl.col("first_dmg_given") < pl.col("first_spot")))
    .mean().mul(100).round(0).alias("pct_dmg_before_spotted"),
    (pl.col("first_ray").is_null() | (pl.col("first_dmg_given") < pl.col("first_ray")))
    .mean().mul(100).round(0).alias("pct_dmg_before_raycast"),
).sort("player")
spot = spot.join(dmg, on="player")

for name, df in [("summary_per_player", per_player), ("summary_per_map", per_map), ("spotted_vs_raycast", spot)]:
    df.write_csv(OUT / f"{name}.csv")

def md(df: pl.DataFrame) -> str:
    cols = df.columns
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join("" if v is None else str(v) for v in row) + " |" for row in df.iter_rows()]
    return "\n".join(lines)

(OUT / "summary.md").write_text(
    "# Spike: jkowi vs donk (FACEIT, 3 demo masing-masing)\n\n"
    "First-seen = ray-cast awpy + FOV 4:3. Engagement = target menembak atau memberi damage.\n\n"
    "## Per pemain\n\n" + md(per_player) + "\n\n## Per pemain x map\n\n" + md(per_map) +
    "\n\n## Flag spotted vs ray-cast (spotted - ray, ms; positif = spotted lebih telat)\n\n" + md(spot) + "\n",
    encoding="utf-8",
)

# ---------- Histogram ----------
def hist_panel(ax, col_by_player, bins, title, xlabel, clip_hi=None, ref=None):
    for p in PLAYERS:
        x = col_by_player[p]
        if clip_hi is not None:
            x = np.minimum(x, clip_hi)  # ekor dijatuhkan ke bin terakhir (overflow)
        w = np.full(len(x), 100.0 / len(x))
        ax.hist(x, bins=bins, weights=w, histtype="step", linewidth=2, color=COLORS[p],
                label=f"{LABEL[p]} (n={len(x)})")
        med = float(np.median(col_by_player[p]))
        ax.axvline(med, color=COLORS[p], linewidth=1.2, linestyle=(0, (4, 3)))
    ymax = ax.get_ylim()[1]
    for i, p in enumerate(PLAYERS):
        med = float(np.median(col_by_player[p]))
        ax.text(med, ymax * (0.95 - 0.09 * i), f" median {LABEL[p].split()[0]} {med:.0f}" if med >= 10
                else f" median {LABEL[p].split()[0]} {med:.1f}", color=INK, fontsize=8.5, va="top")
    if ref is not None:
        ax.axvline(ref[0], color=INK2, linewidth=1, linestyle=":")
        ax.text(ref[0], ymax * 0.70, f" {ref[1]}", color=INK2, fontsize=8, va="top")
    if clip_hi is not None:
        ax.text(1.0, -0.13, f"bin terakhir = >= {clip_hi:g}", transform=ax.transAxes, ha="right",
                fontsize=8, color=INK2)
    ax.set_title(title, loc="left")
    ax.set_xlabel(xlabel)
    ax.set_ylabel("% engagement")
    ax.legend(loc="upper right", fontsize=8.5, bbox_to_anchor=(1.0, 0.62))

def by_player(df, col):
    return {p: df.filter(pl.col("player") == p)[col].drop_nulls().to_numpy() for p in PLAYERS}

panels = [
    ("crosshair_error", by_player(A, "xh_err"), np.arange(0, 31, 1.5),
     "Crosshair error saat musuh pertama terlihat", "derajat (kepala musuh)", 30, None),
    ("time_to_damage", by_player(A, "ttd_ms"), np.arange(0, 1501, 75),
     "Time-to-damage", "ms sejak musuh terlihat (ray-cast)", 1500, None),
    ("speed_first_shot", by_player(A, "speed_first_shot"), np.arange(0, 261, 13),
     "Kecepatan saat tembakan pertama", "unit/detik (horizontal)", 260, (73, "AK akurat <= ~73")),
    ("spotted_minus_raycast", by_player(both, "spot_minus_ray_ms"), np.arange(-150, 1001, 50),
     "Jeda flag spotted vs ray-cast", "ms (positif = flag spotted lebih telat)", 1000, None),
]

fig, axes = plt.subplots(2, 2, figsize=(13, 8.5))
for ax, (name, data, bins, title, xl, hi, ref) in zip(axes.flat, panels):
    hist_panel(ax, data, bins, title, xl, hi, ref)
    f1, a1 = plt.subplots(figsize=(7, 4.3))
    hist_panel(a1, data, bins, title, xl, hi, ref)
    f1.tight_layout(); f1.savefig(OUT / f"hist_{name}.png", dpi=150); plt.close(f1)
fig.suptitle("jkowi vs donk: 3 demo FACEIT masing-masing", x=0.01, ha="left", fontsize=13,
             fontweight="bold", color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.96))
fig.savefig(OUT / "comparison_overview.png", dpi=150)

pl.Config.set_tbl_cols(20); pl.Config.set_tbl_width_chars(250)
print(per_player); print(spot)
print(sorted(p.name for p in OUT.iterdir()))

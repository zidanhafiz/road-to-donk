"""Grafik siap konten (16:9, 1920x1080, label Bahasa Indonesia) di output/konten/.

  jarak_ke_donk.png   median metrik kunci: jkowi vs donk FACEIT vs donk pro (satu panel per metrik)
  tren_per_match.png  metrik jkowi per match vs median donk FACEIT
  penyebab_mati.png   % kematian dengan tiap tag: jkowi vs donk FACEIT vs donk pro
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from road_to_donk.deaths import TAGS  # noqa: E402

# Slot kategori dataviz tetap (1-3 lolos validasi all-pairs).
COLORS = {"jkowi": "#257de0", "donk FACEIT": "#f47230", "donk pro": "#00b894"}
LABELS = {"jkowi": "jkowi (saya)", "donk FACEIT": "donk (FACEIT)", "donk pro": "donk (turnamen)"}
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
TAG_ID = {
    "lost_first_sight": "Lihat duluan, kalah duel",
    "moving_shot": "Menembak sambil bergerak",
    "seen_from_edge": "Musuh dari samping / tak terlihat",
    "crossfire": "Kena crossfire (2+ musuh)",
    "flashed": "Sedang kena flash",
    "not_traded": "Tidak di-trade rekan",
}
SIZE, DPI = (16, 9), 120


def _style() -> None:
    plt.rcParams.update({
        "font.size": 15, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2,
        "ytick.color": INK2, "axes.titlecolor": INK, "axes.titlesize": 17, "axes.titleweight": "bold",
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
        "legend.labelcolor": INK, "figure.facecolor": "white",
    })


def _header(fig, title: str, subtitle: str) -> None:
    fig.text(0.03, 0.955, title, fontsize=26, fontweight="bold", color=INK, va="top")
    fig.text(0.03, 0.895, subtitle, fontsize=15, color=INK2, va="top")


def _footer(fig, text: str) -> None:
    fig.text(0.03, 0.025, text, fontsize=12, color=INK2)


def gap_chart(A: pl.DataFrame, out: Path) -> Path:
    E = A.filter("engaged")
    groups = [g for g in COLORS if g in E["group"].unique().to_list()]
    panels = [
        ("Crosshair error saat musuh terlihat", "derajat · lebih kecil lebih baik",
         lambda d: d["crosshair_err_deg"].drop_nulls(), np.median, "{:.1f}°"),
        ("Time-to-damage", "ms sejak musuh terlihat · lebih kecil lebih baik",
         lambda d: d["ttd_ms"].drop_nulls(), np.median, "{:.0f} ms"),
        ("Tembakan pertama di kecepatan akurat", "% engagement · lebih besar lebih baik",
         lambda d: d["accurate_speed"].drop_nulls().cast(pl.Float64), lambda x: 100 * np.mean(x), "{:.0f}%"),
        ("Menang duel", "% engagement · lebih besar lebih baik",
         lambda d: (d["outcome"] == "win").cast(pl.Float64), lambda x: 100 * np.mean(x), "{:.0f}%"),
    ]
    _style()
    fig, axes = plt.subplots(2, 2, figsize=SIZE)
    for ax, (title, sub, col, agg, fmt) in zip(axes.flat, panels):
        vals, ns = [], []
        for g in groups:
            x = col(E.filter(pl.col("group") == g)).to_numpy()
            vals.append(float(agg(x)) if len(x) else np.nan)
            ns.append(len(x))
        y = np.arange(len(groups))[::-1]
        ax.barh(y, vals, height=0.62, color=[COLORS[g] for g in groups], edgecolor="white", linewidth=2)
        for yi, v, n in zip(y, vals, ns):
            ax.text(v, yi, f"  {fmt.format(v)}  (n={n})", va="center", ha="left", fontsize=14, color=INK)
        ax.set_yticks(y, [LABELS[g] for g in groups])
        ax.set_xlim(0, np.nanmax(vals) * 1.45)
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", length=0, labelsize=14, labelcolor=INK)
        ax.set_title(title, loc="left", pad=26)
        ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=12.5, color=INK2, va="bottom")
    n_demo = A.group_by("group").agg(pl.col("demo_id").n_unique()).sort("group")
    demos = ", ".join(f"{LABELS[g]} {n}" for g, n in n_demo.iter_rows() if g in LABELS)
    _header(fig, "Seberapa jauh saya dari donk?", "Median per engagement di mana pemain menembak atau memberi damage")
    _footer(fig, f"Demo: {demos}. Musuh terlihat = ray-cast + FOV. Milidetik = perkiraan dari demo server, bukan reaction time.")
    fig.tight_layout(rect=(0.02, 0.05, 0.98, 0.86), h_pad=3.5, w_pad=4)
    path = out / "jarak_ke_donk.png"
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def trend_chart(A: pl.DataFrame, X: pl.DataFrame, out: Path, player: str = "jkowi") -> Path:
    E = A.filter("engaged")
    m = X.filter(pl.col("player") == player).select("match_no", "demo_id", "map").sort("match_no")
    per = E.filter(pl.col("player") == player).group_by("demo_id").agg(
        pl.col("ttd_ms").median().alias("ttd"),
        pl.col("accurate_speed").mean().mul(100).alias("acc"),
    )
    t = m.join(per, on="demo_id", how="left").sort("match_no")
    donk = E.filter(pl.col("group") == "donk FACEIT")
    ref = {"ttd": donk["ttd_ms"].median(), "acc": donk["accurate_speed"].mean() * 100}
    panels = [
        ("ttd", "Time-to-damage (median per match)", "ms · lebih kecil lebih baik", "{:.0f} ms"),
        ("acc", "Tembakan pertama di kecepatan akurat", "% engagement · lebih besar lebih baik", "{:.0f}%"),
    ]
    _style()
    fig, axes = plt.subplots(1, 2, figsize=SIZE)
    x = t["match_no"].to_numpy()
    ticks = [f"{n}\n{mp}" for n, mp in zip(t["match_no"], t["map"])]
    for ax, (col, title, sub, fmt) in zip(axes, panels):
        y = t[col].to_numpy().astype(float)
        ax.plot(x, y, color=COLORS["jkowi"], linewidth=2.5, marker="o", markersize=9,
                markeredgecolor="white", markeredgewidth=2, label=LABELS["jkowi"])
        ax.axhline(ref[col], color=COLORS["donk FACEIT"], linewidth=2, linestyle=(0, (5, 4)),
                   label=f"{LABELS['donk FACEIT']}: {fmt.format(ref[col])}")
        ax.text(x[-1] + 0.3, y[-1], fmt.format(y[-1]), va="center", fontsize=14, color=INK)
        ax.set_xticks(x, ticks, fontsize=11.5)
        ax.set_xlim(x[0] - 0.5, x[-1] + 1.3)
        lo, hi = np.nanmin(np.append(y, ref[col])), np.nanmax(np.append(y, ref[col]))
        ax.set_ylim(lo - (hi - lo) * 0.25, hi + (hi - lo) * 0.35)
        ax.set_title(title, loc="left", pad=26)
        ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=12.5, color=INK2, va="bottom")
        ax.set_xlabel("match ke- (urutan perkiraan) dan map")
        ax.legend(loc="upper left", fontsize=13)
    _header(fig, "Progres saya per match", "Garis putus-putus = median donk di FACEIT")
    _footer(fig, "Urutan match diperkirakan dari versi game dan waktu unduh demo. Satu match ~30 engagement, jadi naik-turun per match wajar.")
    fig.tight_layout(rect=(0.02, 0.05, 0.98, 0.86), w_pad=4)
    path = out / "tren_per_match.png"
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def death_chart(D: pl.DataFrame, out: Path) -> Path:
    E = D.filter(pl.col("kill_type") == "enemy")
    groups = [g for g in COLORS if g in E["group"].unique().to_list()]
    rates = {g: [100 * (E.filter(pl.col("group") == g)[t].mean() or 0) for t in TAGS] for g in groups}
    n = {g: E.filter(pl.col("group") == g).height for g in groups}
    _style()
    fig, ax = plt.subplots(figsize=SIZE)
    y = np.arange(len(TAGS))[::-1]
    h = 0.8 / len(groups)
    for i, g in enumerate(groups):
        yy = y + 0.4 - h * (i + 0.5)
        ax.barh(yy, rates[g], height=h, color=COLORS[g], edgecolor="white", linewidth=2,
                label=f"{LABELS[g]} (n={n[g]} kematian)")
        for yi, v in zip(yy, rates[g]):
            ax.text(v, yi, f" {v:.0f}%", va="center", fontsize=12.5, color=INK)
    ax.set_yticks(y, [TAG_ID[t] for t in TAGS])
    ax.tick_params(axis="y", length=0, labelsize=15, labelcolor=INK)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("% kematian oleh musuh (satu kematian bisa punya beberapa tag)")
    ax.set_xlim(0, max(max(v) for v in rates.values()) * 1.15)
    ax.legend(loc="upper right", fontsize=14)
    _header(fig, "Kenapa saya mati?", "Tag otomatis dari demo, dibandingkan dengan donk")
    _footer(fig, "Definisi tag: src/road_to_donk/deaths.py. Tidak di-trade hanya dihitung bila masih ada rekan hidup.")
    fig.tight_layout(rect=(0.02, 0.05, 0.98, 0.86))
    path = out / "penyebab_mati.png"
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def content_charts(A: pl.DataFrame, D: pl.DataFrame, X: pl.DataFrame, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    return [gap_chart(A, out), trend_chart(A, X, out), death_chart(D, out)]

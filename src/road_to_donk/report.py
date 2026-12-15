"""Report gabungan: tabel (Markdown + CSV) dan histogram perbandingan (PNG) di output/.

Kelompok perbandingan = pemain x sumber: jkowi, donk FACEIT, donk pro. FACEIT dan pro
tidak dicampur. Setiap angka menyebut subset dan n-nya.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from road_to_donk import store  # noqa: E402
from road_to_donk.config import APPEAR_EDGE_DEG, OUTPUT_DIR  # noqa: E402

# Palet dataviz, slot kategori tetap (validasi all-pairs untuk 3 slot pertama).
GROUPS = {
    "jkowi": ("jkowi (saya)", "#257de0"),
    "donk FACEIT": ("donk FACEIT", "#f47230"),
    "donk pro": ("donk pro", "#00b894"),
}
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

DEFINITIONS = f"""## Definisi

- **Engagement**: satu rentang kontak visual (ray-cast + FOV 4:3) antara pemain dan satu musuh
  dalam satu ronde; jeda > 1 detik memulai engagement baru. Definisi lengkap di
  `src/road_to_donk/engagement.py`.
- **Engaged**: pemain menembak ke musuh itu atau memberi damage. Ini set analisis untuk metrik mekanik.
- **appear_type**: `crosshair` bila musuh muncul <= {APPEAR_EDGE_DEG:g} deg horizontal dari crosshair,
  selain itu `edge`. Crosshair error resmi hanya dihitung dari `crosshair`.
- Angka milidetik adalah perkiraan sudut pandang server, bukan reaction time.
"""


def _group(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(
        pl.when(pl.col("player") == "donk")
        .then(pl.concat_str(pl.lit("donk "), pl.when(pl.col("source") == "pro").then(pl.lit("pro")).otherwise(pl.lit("FACEIT"))))
        .otherwise(pl.col("player"))
        .alias("group")
    )


def _order(df: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    rank = {g: i for i, g in enumerate(GROUPS)}
    return df.with_columns(pl.col("group").replace_strict(rank, default=99).alias("_o")).sort(["_o", *by[1:]]).drop("_o")


def overview(A: pl.DataFrame) -> pl.DataFrame:
    return _order(A.group_by("group").agg(
        pl.col("demo_id").n_unique().alias("demo"),
        pl.len().alias("engagement"),
        pl.col("engaged").sum().alias("engaged"),
        (pl.col("appear_type") == "edge").mean().mul(100).round(0).alias("pct_edge_semua"),
        (pl.col("appear_type") == "edge").filter("engaged").mean().mul(100).round(0).alias("pct_edge_engaged"),
        (pl.col("outcome") == "win").filter("engaged").mean().mul(100).round(0).alias("pct_menang_engaged"),
    ), ["group"])


def mechanics(A: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    E = A.filter("engaged")
    xh = pl.col("crosshair_err_deg")
    return _order(E.group_by(by).agg(
        pl.len().alias("engaged"),
        xh.drop_nulls().len().alias("n_xh"),
        xh.median().round(1).alias("xh_med_deg"),
        xh.quantile(0.75).round(1).alias("xh_p75_deg"),
        (xh.drop_nulls() < 5).mean().mul(100).round(0).alias("pct_xh_lt5"),
        pl.col("ttd_ms").drop_nulls().len().alias("n_ttd"),
        pl.col("ttd_ms").median().round(0).alias("ttd_med_ms"),
        pl.col("tts_ms").drop_nulls().len().alias("n_tts"),
        pl.col("tts_ms").median().round(0).alias("tts_med_ms"),
        pl.col("speed_first_shot").median().round(0).alias("speed_shot_med"),
        pl.col("accurate_speed").drop_nulls().len().alias("n_acc"),
        pl.col("accurate_speed").mean().mul(100).round(0).alias("pct_acc_speed"),
    ), by)


def spotted(A: pl.DataFrame) -> pl.DataFrame:
    x = pl.col("spot_minus_seen_ms")
    return _order(A.filter(x.is_not_null()).group_by("group").agg(
        pl.len().alias("n_ada_spotted"),
        x.quantile(0.25).alias("p25_ms"), x.median().alias("med_ms"), x.quantile(0.75).alias("p75_ms"),
        (x > 0).mean().mul(100).round(0).alias("pct_spotted_lebih_telat"),
    ), ["group"])


def md(df: pl.DataFrame) -> str:
    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join("" if v is None else str(v) for v in row) + " |" for row in df.iter_rows()]
    return "\n".join(lines)


def _style() -> None:
    plt.rcParams.update({
        "font.size": 10, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2,
        "ytick.color": INK2, "axes.titlecolor": INK, "axes.titlesize": 11, "axes.titleweight": "bold",
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
        "legend.labelcolor": INK2, "figure.facecolor": "white",
    })


def _hist(ax, data: dict[str, np.ndarray], bins, title, xlabel, clip_hi, ref=None, legend="upper right"):
    for g, x in data.items():
        if len(x) == 0:
            continue
        name, color = GROUPS[g]
        xc = np.clip(x, bins[0], clip_hi)  # ekor dijatuhkan ke bin pertama/terakhir (overflow)
        ax.hist(xc, bins=bins, weights=np.full(len(x), 100.0 / len(x)), histtype="step", linewidth=2,
                color=color, label=f"{name}: median {np.median(x):.1f} (n={len(x)})")
        ax.axvline(float(np.median(x)), color=color, linewidth=1.2, linestyle=(0, (4, 3)))
    if ref is not None:
        ax.axvline(ref[0], color=INK2, linewidth=1, linestyle=":")
        ax.text(ref[0], ax.get_ylim()[1] * 0.97, f" {ref[1]}", color=INK2, fontsize=8, va="top")
    note = (f"ekor: <= {bins[0]:g} | >= {clip_hi:g}" if bins[0] < 0 else f"bin terakhir = >= {clip_hi:g}")
    ax.text(1.0, -0.13, note, transform=ax.transAxes, ha="right", fontsize=8, color=INK2)
    ax.set_title(title, loc="left")
    ax.set_xlabel(xlabel)
    ax.set_ylabel("% engagement")
    ax.set_ylim(top=ax.get_ylim()[1] * 1.3)  # ruang untuk legenda di atas data
    ax.legend(loc=legend, fontsize=8.5)


def charts(A: pl.DataFrame, out: Path) -> list[str]:
    _style()
    E = A.filter("engaged")

    def by(df, col):
        return {g: df.filter(pl.col("group") == g)[col].drop_nulls().to_numpy() for g in GROUPS}

    panels = [
        ("crosshair_error", by(E, "crosshair_err_deg"), np.arange(0, 31, 1.5),
         "Crosshair error saat musuh pertama terlihat (appear crosshair)", "derajat (kepala musuh)", 30, None,
         "upper right"),
        ("time_to_damage", by(E, "ttd_ms"), np.arange(0, 1501, 75),
         "Time-to-damage", "ms sejak musuh terlihat (ray-cast)", 1500, None, "upper right"),
        ("speed_first_shot", by(E, "speed_first_shot"), np.arange(0, 261, 13),
         "Kecepatan saat tembakan pertama", "unit/detik (horizontal)", 260, (73, "AK akurat <= ~73"), "upper right"),
        ("spotted_minus_raycast", by(A, "spot_minus_seen_ms"), np.arange(-300, 1001, 50),
         "Jeda flag spotted vs ray-cast", "ms (positif = flag spotted lebih telat)", 1000, None, "upper right"),
    ]
    files = []
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5))
    for ax, (name, data, bins, title, xl, hi, ref, leg) in zip(axes.flat, panels):
        _hist(ax, data, bins, title, xl, hi, ref, leg)
        f1, a1 = plt.subplots(figsize=(7, 4.3))
        _hist(a1, data, bins, title, xl, hi, ref, leg)
        f1.tight_layout()
        f1.savefig(out / f"hist_{name}.png", dpi=150)
        plt.close(f1)
        files.append(f"hist_{name}.png")
    fig.suptitle("jkowi vs donk (engagement di mana pemain menembak/memberi damage)", x=0.01, ha="left",
                 fontsize=13, fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(out / "comparison_overview.png", dpi=150)
    plt.close(fig)
    return files + ["comparison_overview.png"]


def build_report(out: Path = OUTPUT_DIR) -> dict[str, pl.DataFrame]:
    out.mkdir(exist_ok=True)
    A = _group(store.load_combined())
    tabs = {
        "overview": overview(A),
        "mechanics_per_group": mechanics(A, ["group"]),
        "mechanics_per_map": mechanics(A, ["group", "map"]),
        "mechanics_per_appear": mechanics(A, ["group", "appear_type"]),
        "spotted_vs_raycast": spotted(A),
    }
    for name, df in tabs.items():
        df.write_csv(out / f"{name}.csv")
    (out / "summary.md").write_text(
        "# jkowi vs donk\n\n" + DEFINITIONS +
        "\n## Ringkasan (semua engagement)\n\n" + md(tabs["overview"]) +
        "\n\n## Mekanik (set engaged)\n\nKolom `n_*` = jumlah engagement yang punya nilai metrik itu.\n\n"
        + md(tabs["mechanics_per_group"]) +
        "\n\n## Mekanik per appear_type (set engaged)\n\n" + md(tabs["mechanics_per_appear"]) +
        "\n\n## Mekanik per map (set engaged)\n\n" + md(tabs["mechanics_per_map"]) +
        "\n\n## Flag spotted vs ray-cast (semua engagement yang punya flag spotted)\n\n"
        "spotted - first_seen (ms); positif = flag spotted lebih telat.\n\n" + md(tabs["spotted_vs_raycast"]) + "\n",
        encoding="utf-8",
    )
    charts(A, out)
    return tabs

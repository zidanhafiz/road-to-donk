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

from road_to_donk import benchmark as bm  # noqa: E402
from road_to_donk import labels, store  # noqa: E402
from road_to_donk.benchmark import Filters  # noqa: E402
from road_to_donk.config import (  # noqa: E402
    APPEAR_EDGE_DEG,
    HOLD_MAX_SPEED,
    OUTPUT_DIR,
    PEEK_WINDOW_SECONDS,
    PREFIRE_MAX_DEG,
    PREFIRE_SECONDS,
)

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
- **weapon_class**: kelas senjata tembakan pertama (atau damage pertama): rifle, sniper, pistol, smg, heavy.
- Angka milidetik adalah perkiraan sudut pandang server, bukan reaction time.
- **peek_type**: dari kecepatan rata-rata pemain dan musuh dalam {PEEK_WINDOW_SECONDS:g} detik sampai
  first_seen; bergerak = > {HOLD_MAX_SPEED:g} u/s. `peek` = pemain bergerak, musuh diam; `hold` = pemain diam,
  musuh bergerak; `both_moving` / `both_still`.
- **saw_first**: pemain melihat musuh (ray-cast + FOV pemain) sebelum musuh melihat pemain (ray-cast + FOV
  musuh) di kontak yang sama; musuh yang tidak pernah melihat pemain dihitung `saw_first`.
- **prefire**: tembakan dalam {PREFIRE_SECONDS:g} detik sebelum first_seen yang arahnya <= {PREFIRE_MAX_DEG:g} deg
  dari dada musuh. **wallbang_before_seen**: damage senjata ke musuh dalam 1 detik sebelum first_seen.
"""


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


def build_report(out: Path = OUTPUT_DIR, filters: Filters = Filters()) -> dict[str, pl.DataFrame]:
    out.mkdir(exist_ok=True)
    A = filters.apply(bm.with_group(store.load_combined()))
    D = bm.with_group(store.load_deaths())
    if filters.map:
        D = D.filter(pl.col("map") == filters.map.removeprefix("de_"))
    X = store.load_matches()
    tabs = {
        "overview": bm.overview(A, D),
        "mechanics_per_group": bm.mechanics(A, ["group"]),
        "mechanics_per_weapon": bm.mechanics(A, ["group", "weapon_class"]),
        "mechanics_per_appear": bm.mechanics(A, ["group", "appear_type"]),
        "mechanics_per_map": bm.mechanics(A, ["group", "map"]),
        "death_tags": bm.death_rates(D, ["group"]),
        "trend_jkowi": bm.trend(A, D, X),
        "spotted_vs_raycast": bm.spotted(A),
        "duel_per_peek_type": bm.peek_types(A),
        "duel_facts": bm.duel_facts(A),
    }
    filtered = filters != Filters()
    if not filtered:
        for name, df in tabs.items():
            df.write_csv(out / f"{name}.csv")
    target = out / ("summary_filter.md" if filtered else "summary.md")
    # Hand-label check of the death tags (G0): all labels, so only in the unfiltered summary
    label_md = None if filtered else labels.precision_md(labels.read(), D)
    target.write_text(
        f"# jkowi vs donk ({filters.describe()})\n\n" + DEFINITIONS +
        "\n## Ringkasan\n\n" + bm.md(tabs["overview"]) +
        "\n\n## Mekanik (set engaged)\n\nKolom `n_*` = jumlah engagement yang punya nilai metrik itu.\n\n"
        + bm.md(tabs["mechanics_per_group"]) +
        "\n\n## Penyebab kematian (% kematian oleh musuh dengan tag)\n\n"
        "Definisi tag di `src/road_to_donk/deaths.py`. Satu kematian bisa punya beberapa tag.\n\n"
        + bm.md(tabs["death_tags"]) +
        "\n\n## Duel: peek vs hold (set engaged)\n\n`pct_of_engaged` = bagian duel kelompok itu dengan "
        "peek_type tersebut.\n\n" + bm.md(tabs["duel_per_peek_type"]) +
        "\n\n## Fakta duel (set engaged)\n\nPenglihatan pertama dibagi tiga: pemain lebih dulu "
        "(`saw_first`), tick yang sama, atau musuh lebih dulu. LOS simetris, jadi sebagian besar duel mulai di tick "
        "yang sama. `pct_win_*` = win rate di subset itu.\n\n" + bm.md(tabs["duel_facts"]) +
        "\n\n## Tren jkowi per match\n\n`match_no` = urutan perkiraan (build game, lalu waktu unduh demo). "
        "Kolom tag = jumlah kematian dengan tag itu.\n\n" + bm.md(tabs["trend_jkowi"]) +
        "\n\n## Mekanik per kelas senjata (set engaged)\n\n" + bm.md(tabs["mechanics_per_weapon"]) +
        "\n\n## Mekanik per appear_type (set engaged)\n\n" + bm.md(tabs["mechanics_per_appear"]) +
        "\n\n## Mekanik per map (set engaged)\n\n" + bm.md(tabs["mechanics_per_map"]) +
        "\n\n## Flag spotted vs ray-cast (semua engagement yang punya flag spotted)\n\n"
        "spotted - first_seen (ms); positif = flag spotted lebih telat.\n\n" + bm.md(tabs["spotted_vs_raycast"]) + "\n"
        + ("\n" + label_md if label_md else ""),
        encoding="utf-8",
    )
    if not filtered:
        charts(A, out)
        from road_to_donk.charts import content_charts

        content_charts(A, D, X, out / "konten")
    tabs["_path"] = target
    return tabs

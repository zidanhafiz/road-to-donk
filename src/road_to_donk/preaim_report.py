"""Pre-aim benchmark and report (Phase 7 G6): output/preaim.md and one example figure.

Benchmark per group (jkowi, donk FACEIT, donk pro), on the `engaged` set (the mechanics analysis set)
of preaim_<player>.parquet. donk's own engagements are scored with leave-own-demo-out tables (see
preaim.py), so he is never compared with his own samples.

  covered          engagements whose cell has enough donk data (donk_cover not null)
  common           share of covered engagements where the enemy came from a donk-common angle
  missed           share of common-angle engagements where the crosshair was off (missed_common_angle)
  win ...          duel win rate (outcome "win") for: missed common angle / common angle held /
                   enemy from another angle
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import polars as pl

from road_to_donk import preaim
from road_to_donk.benchmark import with_group
from road_to_donk.config import (
    OUTPUT_DIR, PREAIM_BIN_DEG, PREAIM_CELL_UNITS, PREAIM_COMMON_FRAC, PREAIM_DRAW_MIN_SHARE, PREAIM_MATCH_DEG,
    PREAIM_MIN_DEMOS, PREAIM_MIN_SAMPLES, PREAIM_MISS_DEG, PREAIM_NO_CONTACT_SECONDS, PREAIM_PATH,
    PREAIM_CELLS_PATH, PREAIM_SAMPLE_HZ, PREAIM_VERSION,
)

GROUPS = ("jkowi", "donk FACEIT", "donk pro")
FIGURE_MAP, FIGURE_SIDE = "mirage", "CT"


def benchmark(E: pl.DataFrame) -> pl.DataFrame:
    """One row per group (module docstring). E: preaim rows of every demo and player."""
    E = with_group(E).filter("engaged")
    win = pl.col("outcome") == "win"
    cov = pl.col("donk_cover").is_not_null()
    common = pl.col("common_angle").fill_null(False)
    missed = pl.col("missed_common_angle").fill_null(False)
    held = common & ~missed
    other = cov & ~common
    out = E.group_by("group").agg(
        pl.len().alias("engaged"),
        cov.sum().alias("covered"),
        common.sum().alias("common"),
        missed.sum().alias("missed"),
        win.filter(missed).mean().alias("win_missed"),
        win.filter(held).mean().alias("win_held"),
        win.filter(other).mean().alias("win_other"),
        held.sum().alias("n_held"),
        other.sum().alias("n_other"),
    )
    rank = {g: i for i, g in enumerate(GROUPS)}
    return out.with_columns(pl.col("group").replace_strict(rank, default=99).alias("_o")).sort("_o").drop("_o")


def _pct(x: float | None) -> str:
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.0f}%"


def benchmark_markdown(B: pl.DataFrame) -> list[str]:
    lines = [
        "| Group | Engaged | Covered | Enemy from a donk-common angle | Missed it | Win: missed | Win: held | "
        "Win: other angle |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in B.iter_rows(named=True):
        lines.append(
            f"| {r['group']} | {r['engaged']} | {_pct(r['covered'] / r['engaged'])} | "
            f"{_pct(r['common'] / r['covered'] if r['covered'] else None)} ({r['common']}) | "
            f"{_pct(r['missed'] / r['common'] if r['common'] else None)} ({r['missed']}) | "
            f"{_pct(r['win_missed'])} (n={r['missed']}) | {_pct(r['win_held'])} (n={r['n_held']}) | "
            f"{_pct(r['win_other'])} (n={r['n_other']}) |"
        )
    return lines


# --- Figure ---------------------------------------------------------------------------------------

def figure(cells: pl.DataFrame, map_name: str, side: str, out: Path) -> Path | None:
    """donk's common angles drawn from every cell with enough data on the radar image (16:9 PNG)."""
    import awpy.data
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Wedge

    from road_to_donk.charts import INK, INK2, SIZE, DPI, _footer, _header
    from road_to_donk.replay import _map, radar_file

    full = f"de_{map_name}"
    radar = radar_file(full)
    if radar is None:
        return None
    m = _map(full)
    c = preaim.map_cells(map_name, side, cells=cells).filter(pl.col("layer") == 0)
    fig = plt.figure(figsize=SIZE, dpi=DPI)
    ax = fig.add_axes((0.03, 0.06, 0.5, 0.8))
    ax.imshow(plt.imread(radar), extent=(0, 1024, 1024, 0))
    ax.set_xlim(0, 1024)
    ax.set_ylim(1024, 0)
    ax.axis("off")
    r_px = 0.95 * PREAIM_CELL_UNITS / m["scale"]
    color = "#b46cf5"  # the ghost donk colour of the replay
    for row in c.iter_rows(named=True):
        x = ((row["cx"] + 0.5) * PREAIM_CELL_UNITS - m["pos_x"]) / m["scale"]
        y = (m["pos_y"] - (row["cy"] + 0.5) * PREAIM_CELL_UNITS) / m["scale"]
        for deg, share in zip(row["angle_deg"], row["angle_share"]):
            # y grows downward on the radar: a world yaw a is drawn at -a
            ax.add_patch(Wedge((x, y), r_px, -deg - PREAIM_MATCH_DEG, -deg + PREAIM_MATCH_DEG,
                               facecolor=color, edgecolor="none", alpha=float(min(0.9, 0.15 + share))))
    _header(fig, f"donk's eyes: {map_name.capitalize()} {side}",
            "Where donk aims from each spot while not in a fight (no contact in the last "
            f"{PREAIM_NO_CONTACT_SECONDS:g} s)")
    tx = 0.57
    notes = [
        ("How to read", True),
        (f"Each {PREAIM_CELL_UNITS:.0f}-unit cell shows up to {preaim.PREAIM_TOP_ANGLES} wedges", False),
        (f"({2 * PREAIM_MATCH_DEG:.0f}° wide): the directions donk looks in most", False),
        ("from there. Darker = a larger share of his time.", False),
        ("", False),
        ("Data", True),
        (f"{c.height} cells with >= {PREAIM_MIN_SAMPLES} samples from >= {PREAIM_MIN_DEMOS} demos", False),
        (f"{int(c['n'].sum()) / PREAIM_SAMPLE_HZ / 60:.0f} minutes of donk's view (pro + FACEIT)"
         + (", upper level" if m["lower_max"] is not None else ""), False),
        (f"Angles under {100 * PREAIM_DRAW_MIN_SHARE:.0f}% of the cell's time are not drawn", False),
    ]
    y = 0.80
    for text, bold in notes:
        fig.text(tx, y, text, fontsize=17 if bold else 15, color=INK if bold else INK2,
                 fontweight="bold" if bold else "normal", va="top")
        y -= 0.05
    _footer(fig, f"road-to-donk · preaim.py (PREAIM_VERSION {PREAIM_VERSION}) · radar: awpy {awpy.__version__}")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


# --- Report ---------------------------------------------------------------------------------------

def write_report(out_dir: Path = OUTPUT_DIR, log=print) -> Path:
    """Rebuild the table and every per-engagement file, then write output/preaim.md and the figure."""
    t0 = time.perf_counter()
    counts = preaim.build_table(log=log)
    t_table = time.perf_counter() - t0
    t1 = time.perf_counter()
    stats = preaim.build_all(force=False, log=log)
    t_eng = time.perf_counter() - t1
    E = preaim.load_all()
    cells = pl.read_parquet(PREAIM_CELLS_PATH)
    B = benchmark(E)

    demos = counts.group_by("source").agg(pl.col("demo_id").n_unique().alias("demos"), pl.col("count").sum().alias("n"))
    per_map = [preaim.map_cells(m, s, cells=cells) for m in sorted(counts["map"].unique()) for s in ("CT", "T")]
    map_rows = [(c["map"][0], c["side"][0], c.height, int(c["n"].sum())) for c in per_map if c.height]
    fig = figure(cells, FIGURE_MAP, FIGURE_SIDE, out_dir / f"preaim_{FIGURE_MAP}_{FIGURE_SIDE.lower()}.png")

    L = [
        "# Pre-aim map, \"donk's eyes\" (G6)",
        "",
        f"_Generated by `road-to-donk preaim`, PREAIM_VERSION {PREAIM_VERSION}. Definitions: `preaim.py`, "
        "constants: `config.py` (`PREAIM_*`)._",
        "",
        "## Definitions",
        "",
        f"- donk's view samples: {PREAIM_SAMPLE_HZ} Hz while alive, not blind, and without contact (ray-cast "
        f"either way) in the last {PREAIM_NO_CONTACT_SECONDS:g} s; pro and FACEIT demos (counts keep `source`).",
        f"- Cell: {PREAIM_CELL_UNITS:.0f} x {PREAIM_CELL_UNITS:.0f} units per (map, side), lower radar level "
        f"separate; yaw in {PREAIM_BIN_DEG:g}° bins.",
        f"- `donk_cover`: share of donk's time in the player's cell looking within ±{PREAIM_MATCH_DEG:g}° "
        f"of the direction to the enemy at first sight. Null below {PREAIM_MIN_SAMPLES} samples "
        f"({PREAIM_MIN_SAMPLES / PREAIM_SAMPLE_HZ:g} s) or {PREAIM_MIN_DEMOS} demos. Leave-own-demo-out.",
        f"- Common angle: `donk_cover` >= {PREAIM_COMMON_FRAC:.0%}. `missed_common_angle`: common angle and "
        f"crosshair error at first sight (`xh_err_deg`) > {PREAIM_MISS_DEG:g}°.",
        "",
        "## Data and cost",
        "",
        "| Source | Demos | donk samples | Minutes |",
        "|---|---|---|---|",
        *(f"| {r['source']} | {r['demos']} | {r['n']} | {r['n'] / PREAIM_SAMPLE_HZ / 60:.0f} |"
          for r in demos.sort("source").iter_rows(named=True)),
        "",
        f"Count table built in {t_table:.1f} s ({PREAIM_PATH.stat().st_size / 1e6:.2f} MB, {counts.height} rows; "
        f"cell summary {PREAIM_CELLS_PATH.stat().st_size / 1e6:.2f} MB); per-engagement tables for "
        f"{len(stats)} (demo, player) pairs in {t_eng:.1f} s.",
        "",
        "Cells with enough donk data (all sources):",
        "",
        "| Map | Side | Cells | Samples |",
        "|---|---|---|---|",
        *(f"| {m} | {s} | {n} | {k} |" for m, s, n, k in map_rows),
        "",
        "## Benchmark (engaged duels)",
        "",
        "donk's engagements are scored against tables without their own demo. Win = duel outcome `win`.",
        "",
        *benchmark_markdown(B),
        "",
    ]
    if fig:
        L += [f"![donk's eyes, {FIGURE_MAP} {FIGURE_SIDE}]({fig.name})", ""]
    check = (E.filter(pl.col("missed_common_angle").fill_null(False) & (pl.col("player") == "jkowi") & pl.col("engaged"))
             .sort("donk_cover", descending=True).head(12))
    if check.height:
        L += ["## To check in the replay (jkowi, missed common angle, highest donk_cover first)", "",
              "Open with `?preaim=1` to see donk's cones at the player's position.", "",
              "| Demo | Round | Tick | Map | Side | Bearing | donk_cover | Crosshair error | Outcome |",
              "|---|---|---|---|---|---|---|---|---|"]
        L += [f"| {r['demo_id']} | {r['round_num']} | {r['first_seen_tick']} | {r['map']} | {r['side']} | "
              f"{r['bearing_deg']:.0f}° | {r['donk_cover']:.0%} | {r['xh_err_deg']:.0f}° | {r['outcome']} |"
              for r in check.iter_rows(named=True)]
        L.append("")
    out = out_dir / "preaim.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")
    return out

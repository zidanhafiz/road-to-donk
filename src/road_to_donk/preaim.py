"""Pre-aim map, "donk's eyes" (Phase 7 G6).

Where donk points his crosshair from each spot of a map while he is not in a fight, and, per
engagement of a target player, whether the enemy came from an angle donk commonly holds from there.
Built from stored tables only (ticks, pairs_donk, seen_by_donk, engagements, metrics, meta.json):
a derived cache with its own PREAIM_VERSION, no ANALYSIS_VERSION change. Constants in config.py.

DONK SAMPLES (every demo with donk, FACEIT and pro; `source` is kept on every count)
  donk's ticks with tick % step == 0, step = round(tick_rate / PREAIM_SAMPLE_HZ), kept when donk
    - is alive (health > 0, team CT or T);
    - is not blind: no flash whose duration is still running (flash_duration > 0 and fewer than
      flash_duration seconds since that value was set; the stored value can outlive the flash);
    - had no contact on any tick in [sample - PREAIM_NO_CONTACT_SECONDS, sample]: contact = donk
      sees an enemy (pairs_donk.ray_vis: ray-cast + FOV) or an enemy sees donk (seen_by_donk).
  Every kept sample weighs 1 / PREAIM_SAMPLE_HZ seconds, so counts are shares of time.
  Running, walking and holding all count: a moving player's crosshair is his pre-aim too.

CELL of a position, per (map, side)
  cx = floor(x / PREAIM_CELL_UNITS), cy = floor(y / PREAIM_CELL_UNITS) (world units);
  layer = 1 when the map has a lower-level radar (Nuke, Vertigo) and z is below its boundary, else
  0: the same split as the replay radar.

VIEW DIRECTION
  bin = floor((yaw mod 360) / PREAIM_BIN_DEG), yaw in the Source convention (0 = +x, 90 = +y).
  Pitch is not binned: the layer is drawn on the 2D radar; the crosshair error below keeps pitch.

ANGLE WINDOW, DONK_COVER
  window(b) = PREAIM_WINDOW_BINS consecutive bins (2 * PREAIM_MATCH_DEG wide), the first one
  round((b - PREAIM_MATCH_DEG) / PREAIM_BIN_DEG): centred on direction b as closely as the bin grid
  allows (within half a bin).
  donk_cover(cell, b) = donk samples in the cell with yaw in window(b) / donk samples in the cell.
  Null when the cell holds fewer than PREAIM_MIN_SAMPLES samples or samples of fewer than
  PREAIM_MIN_DEMOS demos ("not enough donk data here").

COMMON ANGLES of a cell (API layer, figure)
  Greedy over windows: the window with the most samples, then the best window that shares no bin
  with one already taken, ... up to PREAIM_TOP_ANGLES; angles under PREAIM_DRAW_MIN_SHARE of the
  cell's time are dropped. An angle's share equals donk_cover at its centre.

PER ENGAGEMENT (preaim_<player>.parquet per demo, target players, all engagements)
  bearing_deg   horizontal direction from the player to the enemy at first_seen_tick (ticks
                positions), same convention as yaw
  layer/cx/cy   the player's cell at first_seen_tick (map and side of the engagement)
  cell_n, cell_demos   donk samples and demos in that cell, WITHOUT the engagement's own demo
  donk_cover    as above, from the table without the engagement's own demo (leave-own-demo-out:
                donk is never judged against his own samples; a no-op for jkowi's demos)
  common_angle  donk_cover >= PREAIM_COMMON_FRAC
  missed_common_angle  common_angle and xh_err_deg > PREAIM_MISS_DEG, where xh_err_deg is the
                metrics crosshair error at first sight (crosshair -> enemy head, every appear type)
  Null cover (too little donk data) makes common_angle and missed_common_angle null.
"""

from __future__ import annotations

import math
import time
from functools import cache
from pathlib import Path

import numpy as np
import polars as pl

from road_to_donk import store
from road_to_donk.config import (
    PLAYERS, PREAIM_BIN_DEG, PREAIM_CELL_UNITS, PREAIM_CELLS_PATH, PREAIM_COMMON_FRAC, PREAIM_DRAW_MIN_SHARE,
    PREAIM_MATCH_DEG, PREAIM_MIN_DEMOS, PREAIM_MIN_SAMPLES, PREAIM_MISS_DEG, PREAIM_NO_CONTACT_SECONDS,
    PREAIM_PATH, PREAIM_PLAYER, PREAIM_SAMPLE_HZ, PREAIM_TOP_ANGLES, PREAIM_VERSION,
)

N_BINS = int(round(360 / PREAIM_BIN_DEG))
WINDOW_BINS = int(round(2 * PREAIM_MATCH_DEG / PREAIM_BIN_DEG))
CELL = ["map", "side", "layer", "cx", "cy"]
CELL_SCHEMA = {"map": pl.String, "side": pl.String, "layer": pl.Int8, "cx": pl.Int16, "cy": pl.Int16}
TICK_COLS = ["tick", "round_num", "steamid", "x", "y", "z", "yaw", "health", "team_num", "flash_duration"]
SOURCES_ALL = "all"


# --- Geometry -------------------------------------------------------------------------------

def lower_max(map_name: str) -> float | None:
    """z boundary of the map's lower-level radar (None for one-level maps), as the replay uses it."""
    from road_to_donk.replay import _map

    try:
        return _map(map_name if map_name.startswith("de_") else f"de_{map_name}")["lower_max"]
    except KeyError:
        return None


def cell_exprs(lower: float | None, x="x", y="y", z="z", cell: float = PREAIM_CELL_UNITS) -> list[pl.Expr]:
    """layer, cx, cy of a position (see CELL in the module docstring)."""
    layer = (pl.col(z) < lower).cast(pl.Int8) if lower is not None else pl.lit(0, pl.Int8)
    return [
        layer.alias("layer"),
        (pl.col(x) / cell).floor().cast(pl.Int16).alias("cx"),
        (pl.col(y) / cell).floor().cast(pl.Int16).alias("cy"),
    ]


def bearing_deg(dx: float, dy: float) -> float:
    """Horizontal direction of a vector in the yaw convention (0 = +x, 90 = +y), 0-360."""
    return math.degrees(math.atan2(dy, dx)) % 360.0


def yaw_bin(yaw: pl.Expr, bin_deg: float = PREAIM_BIN_DEG) -> pl.Expr:
    n = int(round(360 / bin_deg))
    return ((yaw % 360.0) / bin_deg).floor().cast(pl.Int16).clip(0, n - 1)


def window_start(bearing_deg, bin_deg: float = PREAIM_BIN_DEG, match_deg: float = PREAIM_MATCH_DEG):
    """First bin of the angle window around a direction (numbers or arrays)."""
    n = int(round(360 / bin_deg))
    return np.mod(np.round((np.asarray(bearing_deg, dtype=float) - match_deg) / bin_deg).astype(int), n)


def window_bins(bearing_deg: float, bin_deg: float = PREAIM_BIN_DEG, match_deg: float = PREAIM_MATCH_DEG) -> list[int]:
    n, w = int(round(360 / bin_deg)), int(round(2 * match_deg / bin_deg))
    s = int(window_start(bearing_deg, bin_deg, match_deg))
    return [(s + k) % n for k in range(w)]


def window_sums(counts: np.ndarray, w: int = WINDOW_BINS) -> np.ndarray:
    """Circular sums of w consecutive bins: out[:, s] = counts[:, s] + ... + counts[:, s + w - 1]."""
    c = np.asarray(counts, dtype=np.float64)
    ext = np.concatenate([c, c[:, : w - 1]], axis=1)
    cs = np.concatenate([np.zeros((c.shape[0], 1)), np.cumsum(ext, axis=1)], axis=1)
    return cs[:, w:w + c.shape[1]] - cs[:, : c.shape[1]]


def common_angles(counts: np.ndarray, top: int = PREAIM_TOP_ANGLES, min_share: float = PREAIM_DRAW_MIN_SHARE,
                  w: int = WINDOW_BINS, bin_deg: float = PREAIM_BIN_DEG) -> list[list[tuple[float, float]]]:
    """Per row of bin counts: [(centre_deg, share), ...], greedy non-overlapping windows, best first.

    Ties between windows with the same count go to the one whose inner bins (one, then two bins in
    from each edge) hold more: the window is centred on the mass, not pushed against one edge of it.
    """
    c = np.asarray(counts, dtype=np.float64)
    if c.ndim == 1:
        c = c[None, :]
    n_rows, n = c.shape
    total = c.sum(axis=1)
    sums = window_sums(c, w)
    # integer counts: a tie-break below 1 never reorders windows with different sums
    norm = (total + 1.0)[:, None]
    score = sums.copy()
    for k, weight in ((1, 0.5), (2, 0.25)):
        if w - 2 * k > 0:
            score += weight * np.roll(window_sums(c, w - 2 * k), -k, axis=1) / norm ** k
    taken = np.zeros_like(c, dtype=bool)
    out: list[list[tuple[float, float]]] = [[] for _ in range(n_rows)]
    rows = np.arange(n_rows)
    for _ in range(top):
        blocked = window_sums(taken.astype(np.float64), w) > 0
        best = np.where(blocked, -1.0, score).argmax(axis=1)
        val = np.where(blocked, -1.0, sums)[rows, best]
        for r in np.flatnonzero((val > 0) & (total > 0)):
            share = val[r] / total[r]
            if share >= min_share:
                out[r].append((round(float((best[r] * bin_deg + w * bin_deg / 2) % 360), 1), float(share)))
            taken[r, [(best[r] + k) % n for k in range(w)]] = True
    return out


# --- donk samples ---------------------------------------------------------------------------

def _blind(df: pl.DataFrame, tick_rate: float) -> pl.Expr:
    """True while a flash is running: flash_duration > 0 and fewer than that many seconds since it was set."""
    return (pl.col("flash_duration").fill_null(0) > 0) & (
        (pl.col("tick") - pl.col("_flash_set")) < pl.col("flash_duration") * tick_rate)


def contact_ticks(pairs: pl.DataFrame, seen_by: pl.DataFrame) -> pl.DataFrame:
    """Ticks (round_num, tick) with contact: the player sees an enemy or an enemy sees the player."""
    seen = pairs.filter("ray_vis").select("round_num", "tick")
    by = seen_by.select("round_num", "tick")
    out = pl.concat([seen.cast({"round_num": pl.Int64, "tick": pl.Int64}),
                     by.cast({"round_num": pl.Int64, "tick": pl.Int64})])
    return out.unique().sort("round_num", "tick")


def donk_samples(ticks: pl.DataFrame, contacts: pl.DataFrame, steamid: int, tick_rate: float,
                 lower: float | None, *, hz: float = PREAIM_SAMPLE_HZ, no_contact_s: float = PREAIM_NO_CONTACT_SECONDS,
                 cell: float = PREAIM_CELL_UNITS, bin_deg: float = PREAIM_BIN_DEG) -> pl.DataFrame:
    """Kept view samples of one player in one demo (definitions in the module docstring).

    ticks: TICK_COLS of the demo (other players are ignored); contacts: contact_ticks output.
    Returns round_num, tick, side, layer, cx, cy, bin.
    """
    step = max(1, int(round(tick_rate / hz)))
    p = ticks.filter(pl.col("steamid") == steamid).select(TICK_COLS).sort("tick").with_columns(
        pl.col("tick").cast(pl.Int64), pl.col("round_num").cast(pl.Int64))
    # tick at which the current flash value was set (a new value = a new flash)
    p = p.with_columns(
        pl.when((pl.col("flash_duration").fill_null(0) > 0)
                & (pl.col("flash_duration") != pl.col("flash_duration").shift(1).fill_null(0)))
        .then(pl.col("tick")).forward_fill().alias("_flash_set")
    )
    s = p.filter(
        (pl.col("tick") % step == 0) & (pl.col("health") > 0) & pl.col("team_num").is_in([2, 3])
        & pl.col("yaw").is_not_null() & pl.col("x").is_not_null()
    ).filter(~_blind(p, tick_rate).fill_null(False))
    window = int(round(no_contact_s * tick_rate))
    if contacts.height:
        c = contacts.select(pl.col("round_num").cast(pl.Int64), pl.col("tick").cast(pl.Int64).alias("_last"))
        s = s.join_asof(c.sort("_last"), left_on="tick", right_on="_last", by="round_num", strategy="backward",
                        check_sortedness=False)  # both sorted by tick
        s = s.filter(pl.col("_last").is_null() | (pl.col("tick") - pl.col("_last") > window))
    return s.select(
        "round_num", "tick",
        pl.when(pl.col("team_num") == 3).then(pl.lit("CT")).otherwise(pl.lit("T")).alias("side"),
        *cell_exprs(lower, cell=cell),
        yaw_bin(pl.col("yaw"), bin_deg).alias("bin"),
    )


def demo_counts(demo_id: str, meta: dict | None = None, **kw) -> pl.DataFrame:
    """Bin counts of donk's kept samples in one demo: map, side, layer, cx, cy, demo_id, source, bin, count."""
    meta = meta or store.read_meta(demo_id)
    d = store.demo_dir(demo_id)
    sid = PLAYERS[PREAIM_PLAYER].steamid
    ticks = pl.scan_parquet(d / "ticks.parquet").filter(pl.col("steamid") == sid).select(TICK_COLS).collect()
    pairs = pl.read_parquet(d / f"pairs_{PREAIM_PLAYER}.parquet", columns=["round_num", "tick", "ray_vis"])
    seen_by = pl.read_parquet(d / f"seen_by_{PREAIM_PLAYER}.parquet", columns=["round_num", "tick"])
    s = donk_samples(ticks, contact_ticks(pairs, seen_by), sid, float(meta["tick_rate"]), lower_max(meta["map_name"]),
                     **kw)
    return s.group_by("side", "layer", "cx", "cy", "bin").agg(pl.len().cast(pl.Int32).alias("count")).with_columns(
        pl.lit(meta["map_name"].removeprefix("de_")).alias("map"),
        pl.lit(demo_id).alias("demo_id"),
        pl.lit(meta["source"]).alias("source"),
    ).select(*CELL, "demo_id", "source", "bin", "count").sort(CELL + ["bin"])


# --- Count table and cell summary -------------------------------------------------------------

def _donk_demos() -> list[dict]:
    """Metas of demos where donk's visibility tables exist (any pipeline version that has them)."""
    out = []
    for m in store.all_metas():
        d = store.demo_dir(m["demo_id"])
        if PREAIM_PLAYER in m.get("players_done", []) and (d / f"pairs_{PREAIM_PLAYER}.parquet").exists() \
                and (d / f"seen_by_{PREAIM_PLAYER}.parquet").exists():
            out.append(m)
    return out


def cell_summary(counts: pl.DataFrame) -> pl.DataFrame:
    """Per (source, map, side, cell): n samples, demos, bin shares and common angles.

    `source` is "all" (both sources) plus each source on its own.
    """
    parts = []
    for src in (SOURCES_ALL, "pro", "faceit"):
        c = counts if src == SOURCES_ALL else counts.filter(pl.col("source") == src)
        if c.is_empty():
            continue
        cells = c.group_by(CELL).agg(pl.col("count").sum().cast(pl.Int32).alias("n"),
                                     pl.col("demo_id").n_unique().cast(pl.Int16).alias("demos")).sort(CELL)
        idx = cells.with_row_index("_r").select("_r", *CELL)
        b = c.group_by(*CELL, "bin").agg(pl.col("count").sum()).join(idx, on=CELL)
        mat = np.zeros((cells.height, N_BINS), dtype=np.float64)
        np.add.at(mat, (b["_r"].to_numpy(), b["bin"].to_numpy().astype(int)), b["count"].to_numpy())
        angles = common_angles(mat)
        shares = mat / np.maximum(mat.sum(axis=1, keepdims=True), 1)
        parts.append(cells.with_columns(
            pl.lit(src).alias("source"),
            pl.Series("shares", shares.astype(np.float32).tolist(), dtype=pl.List(pl.Float32)),
            pl.Series("angle_deg", [[a for a, _ in r] for r in angles], dtype=pl.List(pl.Float32)),
            pl.Series("angle_share", [[s for _, s in r] for r in angles], dtype=pl.List(pl.Float32)),
        ))
    if not parts:
        return pl.DataFrame(schema={"source": pl.String, **CELL_SCHEMA, "n": pl.Int32, "demos": pl.Int16,
                                    "shares": pl.List(pl.Float32), "angle_deg": pl.List(pl.Float32),
                                    "angle_share": pl.List(pl.Float32), "preaim_version": pl.Int16})
    return pl.concat(parts).select("source", *CELL, "n", "demos", "shares", "angle_deg", "angle_share").with_columns(
        pl.lit(PREAIM_VERSION, pl.Int16).alias("preaim_version"))


def build_table(path: Path = PREAIM_PATH, cells_path: Path = PREAIM_CELLS_PATH, log=None) -> pl.DataFrame:
    """Count donk's samples in every demo with donk; save the count table and the cell summary."""
    t0 = time.perf_counter()
    parts = [demo_counts(m["demo_id"], m) for m in _donk_demos()]
    counts = pl.concat(parts) if parts else pl.DataFrame(schema={
        **CELL_SCHEMA, "demo_id": pl.String, "source": pl.String, "bin": pl.Int16, "count": pl.Int32})
    counts = counts.with_columns(pl.lit(PREAIM_VERSION, pl.Int16).alias("preaim_version"))
    path.parent.mkdir(parents=True, exist_ok=True)
    counts.write_parquet(path)
    cell_summary(counts).write_parquet(cells_path)
    _read.cache_clear()
    if log:
        log(f"preaim table: {len(parts)} demos, {counts.height} rows, {counts['count'].sum()} samples, "
            f"{time.perf_counter() - t0:.1f}s, {path.stat().st_size / 1e6:.2f} MB + "
            f"{cells_path.stat().st_size / 1e6:.2f} MB cells")
    return counts


@cache
def _read(path: str, mtime: float) -> pl.DataFrame:
    return pl.read_parquet(path)


def _fresh(t: pl.DataFrame) -> bool:
    return "preaim_version" in t.columns and (t.is_empty() or int(t["preaim_version"][0]) == PREAIM_VERSION)


def load_table(path: Path = PREAIM_PATH, rebuild: bool = True) -> pl.DataFrame:
    """The count table; rebuilt (when `rebuild`) if missing, of another PREAIM_VERSION, or when the set
    of demos with donk changed (a new ingest)."""
    if path.exists():
        t = _read(str(path), path.stat().st_mtime)
        if _fresh(t) and (not rebuild or set(t["demo_id"].unique()) == {m["demo_id"] for m in _donk_demos()}):
            return t
    if not rebuild:
        raise FileNotFoundError(f"{path} missing or stale; run `road-to-donk preaim`")
    return build_table(path)


def load_cells(path: Path = PREAIM_CELLS_PATH) -> pl.DataFrame:
    """The cell summary (built with the count table when missing or stale)."""
    load_table()  # rebuilds both files when the counts are stale
    if not path.exists() or not _fresh(_read(str(path), path.stat().st_mtime)):
        build_table()
    return _read(str(path), path.stat().st_mtime)


def map_cells(map_name: str, side: str, source: str = SOURCES_ALL, cells: pl.DataFrame | None = None) -> pl.DataFrame:
    """Cells of one map and side with enough donk data (PREAIM_MIN_SAMPLES, PREAIM_MIN_DEMOS)."""
    c = load_cells() if cells is None else cells
    if c.is_empty():
        return c
    return c.filter(
        (pl.col("source") == source) & (pl.col("map") == map_name.removeprefix("de_")) & (pl.col("side") == side)
        & (pl.col("n") >= PREAIM_MIN_SAMPLES) & (pl.col("demos") >= PREAIM_MIN_DEMOS)
    )


# --- Per engagement ---------------------------------------------------------------------------

ENG_COLS = ["engagement_id", "demo_id", "source", "map", "player", "round_num", "side", "first_seen_tick",
            "opponent_steamid", "player_steamid", "engaged", "outcome", "appear_type"]


def engagement_positions(eng: pl.DataFrame, ticks: pl.DataFrame) -> pl.DataFrame:
    """eng + px, py, pz (player) and ex, ey (enemy) at first_seen_tick."""
    pos = ticks.select(pl.col("tick").cast(pl.Int64), pl.col("steamid").cast(pl.UInt64), "x", "y", "z")
    e = eng.with_columns(pl.col("first_seen_tick").cast(pl.Int64).alias("_t"))
    e = e.join(pos.rename({"tick": "_t", "steamid": "player_steamid", "x": "px", "y": "py", "z": "pz"}),
               on=["_t", "player_steamid"], how="left")
    e = e.join(pos.rename({"tick": "_t", "steamid": "opponent_steamid", "x": "ex", "y": "ey", "z": "_ez"}),
               on=["_t", "opponent_steamid"], how="left")
    return e.drop("_t", "_ez")


def cover(eng: pl.DataFrame, counts: pl.DataFrame) -> pl.DataFrame:
    """donk_cover per engagement, leave-own-demo-out.

    eng: engagement_id, demo_id, map, side, layer, cx, cy, bearing_deg. counts: the count table
    (any source mix). Returns engagement_id, cell_n, cell_demos, donk_cover.
    """
    key = eng.select("engagement_id", "demo_id", *CELL, "bearing_deg").filter(pl.col("bearing_deg").is_not_null())
    if key.is_empty() or counts.is_empty():
        return eng.select("engagement_id").with_columns(
            pl.lit(None, pl.Int32).alias("cell_n"), pl.lit(None, pl.Int16).alias("cell_demos"),
            pl.lit(None, pl.Float64).alias("donk_cover"))
    starts = window_start(key["bearing_deg"].to_numpy())
    key = key.with_columns(pl.Series("bin", [[(int(s) + k) % N_BINS for k in range(WINDOW_BINS)] for s in starts],
                                     dtype=pl.List(pl.Int16)))
    # counts of the engagement's cell from every demo, then the own demo taken out
    cells = key.select("engagement_id", "demo_id", *CELL).join(
        counts.select(*CELL, pl.col("demo_id").alias("_d"), "bin", "count"), on=CELL, how="inner"
    ).filter(pl.col("_d") != pl.col("demo_id"))
    per_cell = cells.group_by("engagement_id").agg(
        pl.col("count").sum().cast(pl.Int32).alias("cell_n"), pl.col("_d").n_unique().cast(pl.Int16).alias("cell_demos"))
    win = key.select("engagement_id", "bin").explode("bin")
    in_win = cells.join(win, on=["engagement_id", "bin"]).group_by("engagement_id").agg(
        pl.col("count").sum().alias("_w"))
    out = eng.select("engagement_id").join(per_cell, on="engagement_id", how="left").join(
        in_win, on="engagement_id", how="left")
    enough = (pl.col("cell_n").fill_null(0) >= PREAIM_MIN_SAMPLES) & (pl.col("cell_demos").fill_null(0) >= PREAIM_MIN_DEMOS)
    return out.with_columns(
        pl.when(enough).then(pl.col("_w").fill_null(0) / pl.col("cell_n")).alias("donk_cover"),
        pl.col("cell_n").fill_null(0), pl.col("cell_demos").fill_null(0),
    ).drop("_w")


def evaluate(eng: pl.DataFrame, xh: pl.DataFrame, ticks: pl.DataFrame, counts: pl.DataFrame,
             lower: float | None) -> pl.DataFrame:
    """The per-engagement table (module docstring) for one demo and player.

    eng: engagements (ENG_COLS); xh: engagement_id, xh_err_deg (metrics); ticks: tick, steamid, x, y, z.
    """
    e = engagement_positions(eng.select(ENG_COLS), ticks)
    e = e.with_columns(
        pl.when(pl.col("ex").is_not_null() & pl.col("px").is_not_null()).then(
            pl.arctan2(pl.col("ey") - pl.col("py"), pl.col("ex") - pl.col("px")).degrees() % 360.0
        ).alias("bearing_deg"),
        *cell_exprs(lower, "px", "py", "pz"),
    )
    e = e.join(cover(e, counts), on="engagement_id", how="left").join(xh, on="engagement_id", how="left")
    common = pl.col("donk_cover") >= PREAIM_COMMON_FRAC
    return e.with_columns(
        common.alias("common_angle"),
        pl.when(pl.col("donk_cover").is_not_null()).then(common & (pl.col("xh_err_deg") > PREAIM_MISS_DEG))
        .alias("missed_common_angle"),
        pl.lit(PREAIM_VERSION, pl.Int16).alias("preaim_version"),
    ).select(
        "engagement_id", "demo_id", "source", "map", "player", "round_num", "side", "first_seen_tick",
        "engaged", "outcome", "appear_type", "layer", "cx", "cy", pl.col("bearing_deg").round(1),
        "cell_n", "cell_demos", "donk_cover", "xh_err_deg", "common_angle", "missed_common_angle", "preaim_version",
    )


# --- Per-demo cache ---------------------------------------------------------------------------

def _path(demo_id: str, player: str) -> Path:
    return store.demo_dir(demo_id) / f"preaim_{player}.parquet"


def build_for_demo(demo_id: str, player: str, counts: pl.DataFrame | None = None) -> pl.DataFrame:
    """Build and write data/parsed/<demo_id>/preaim_<player>.parquet."""
    meta = store.read_meta(demo_id)
    d = store.demo_dir(demo_id)
    counts = load_table() if counts is None else counts
    eng = pl.read_parquet(d / f"engagements_{player}.parquet")
    xh = pl.read_parquet(d / f"metrics_{player}.parquet", columns=["engagement_id", "xh_err_deg"])
    ticks_needed = eng["first_seen_tick"].unique()
    ticks = pl.scan_parquet(d / "ticks.parquet").filter(pl.col("tick").is_in(ticks_needed.implode())).select(
        "tick", "steamid", "x", "y", "z").collect()
    m = meta["map_name"].removeprefix("de_")
    out = evaluate(eng, xh, ticks, counts.filter(pl.col("map") == m), lower_max(meta["map_name"]))
    out.write_parquet(_path(demo_id, player))
    return out


def is_fresh(demo_id: str, player: str, table: Path = PREAIM_PATH) -> bool:
    """Valid: exists, PREAIM_VERSION, newer than the count table and than the engagements (re-ingest)."""
    f = _path(demo_id, player)
    if not f.exists():
        return False
    mt = f.stat().st_mtime
    for dep in (table, store.demo_dir(demo_id) / f"engagements_{player}.parquet"):
        if dep.exists() and dep.stat().st_mtime > mt:
            return False
    v = pl.read_parquet(f, columns=["preaim_version"], n_rows=1)
    return v.is_empty() or int(v["preaim_version"][0]) == PREAIM_VERSION


def load_preaim(demo_id: str, player: str) -> pl.DataFrame:
    """Per-engagement pre-aim facts of one demo and player; built on first read or when stale."""
    load_table()  # a new donk demo rebuilds the table first, which makes the per-demo file stale
    return pl.read_parquet(_path(demo_id, player)) if is_fresh(demo_id, player) else build_for_demo(demo_id, player)


MOMENT_KEYS = ("donk_cover", "xh_err_deg", "common_angle", "missed_common_angle")


def by_engagement(demo_id: str, player: str) -> dict[str, dict]:
    """engagement_id -> the pre-aim facts the review texts use (MOMENT_KEYS), for engagements with
    enough donk data (donk_cover not null). Empty when the table cannot be read or built (no donk
    data at all): a moment then simply has no pre-aim line."""
    try:
        df = load_preaim(demo_id, player)
    except Exception:  # noqa: BLE001  (missing tables, no donk demo: the review must not break)
        return {}
    df = df.filter(pl.col("donk_cover").is_not_null() & pl.col("donk_cover").is_not_nan())
    return {r["engagement_id"]: {k: r[k] for k in MOMENT_KEYS}
            for r in df.select("engagement_id", *MOMENT_KEYS).iter_rows(named=True)}


def build_all(force: bool = False, log=print) -> list[dict]:
    """Count table, then the per-engagement table of every demo and target player."""
    counts = build_table(log=log) if force else load_table()
    stats = []
    for m in store.all_metas():
        for player in m.get("players_done", []):
            if not force and is_fresh(m["demo_id"], player):
                continue
            t0 = time.perf_counter()
            df = build_for_demo(m["demo_id"], player, counts)
            stats.append({"demo_id": m["demo_id"], "player": player, "rows": df.height,
                          "seconds": round(time.perf_counter() - t0, 2)})
    return stats


def load_all() -> pl.DataFrame:
    out = [load_preaim(m["demo_id"], p) for m in store.all_metas() for p in m.get("players_done", [])]
    return pl.concat(out, how="diagonal_relaxed") if out else pl.DataFrame()

"""Read-side data for the dashboard and the API: combined tables, per-match tables, references.

No UI code here. Results of `@cached` functions are kept in memory and recomputed when
`data_version()` changes, i.e. after an ingest or FACEIT sync rewrites the combined files.
Callers must treat returned DataFrames as read-only (polars operations return new frames).
"""

from __future__ import annotations

import functools
import inspect
from datetime import datetime, timedelta, timezone

import polars as pl

from road_to_donk import benchmark as bm
from road_to_donk import faceit, ghost, match_report, store
from road_to_donk.config import DATA_DIR, PLAYERS
from road_to_donk.deaths import TAGS, assign_round

PLAYER = "jkowi"
# Rewritten by every ingest (rebuild_combined) and FACEIT sync; their mtimes form the cache key
VERSION_FILES = ("engagements.parquet", "deaths.parquet", "matches.parquet", "faceit/matches.json", "faceit/elo.json")
MISSING_DEMO_DAYS = 30  # FACEIT deletes demos after ±30 days


def data_version() -> tuple:
    """Cache key: changes whenever ingest or sync rewrites the combined data."""
    return tuple((DATA_DIR / f).stat().st_mtime if (DATA_DIR / f).exists() else 0 for f in VERSION_FILES)


def has_data() -> bool:
    return (DATA_DIR / "engagements.parquet").exists() and (DATA_DIR / "matches.parquet").exists()


def cached(fn):
    """Memoize per argument set; an entry is recomputed when data_version() has changed since."""
    sig = inspect.signature(fn)
    entries: dict[tuple, tuple[tuple, object]] = {}

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        bound = sig.bind(*args, **kwargs)
        bound.apply_defaults()
        key = tuple(bound.arguments.items())
        v = data_version()
        hit = entries.get(key)
        if hit is not None and hit[0] == v:
            return hit[1]
        out = fn(*args, **kwargs)
        entries[key] = (v, out)
        return out

    wrapper.cache_clear = entries.clear
    return wrapper


@cached
def engagements() -> pl.DataFrame:
    return bm.with_group(store.load_combined())


@cached
def deaths() -> pl.DataFrame:
    return bm.with_group(store.load_deaths())


@cached
def kills_per_match() -> pl.DataFrame:
    """Kills of enemies in live rounds, per (demo, player), from kill events."""
    rows = []
    for m in store.load_matches().iter_rows(named=True):
        sid = PLAYERS[m["player"]].steamid
        t = store.read_demo_tables(m["demo_id"], ["kills", "rounds"])
        k = assign_round(t["kills"], t["rounds"])
        rows.append({"demo_id": m["demo_id"], "player": m["player"], "kills": k.filter(
            (pl.col("attacker_steamid") == sid) & (pl.col("victim_side") != pl.col("attacker_side"))).height})
    return pl.DataFrame(rows)


@cached
def match_table(player: str = PLAYER) -> pl.DataFrame:
    """One row per match of the player: result, K/D, key metrics, dominant death tag."""
    X = store.load_matches().filter(pl.col("player") == player)
    A = engagements().filter(pl.col("player") == player)
    D = deaths().filter(pl.col("player") == player)
    kills = kills_per_match().filter(pl.col("player") == player).drop("player")
    mech = A.filter("engaged").group_by("demo_id").agg(
        pl.len().alias("engaged"),
        pl.col("crosshair_err_deg").median().round(1).alias("xh_deg"),
        pl.col("ttd_ms").median().round(0).alias("ttd_ms"),
        pl.col("accurate_speed").mean().mul(100).round(0).alias("acc_pct"),
        (pl.col("outcome") == "win").mean().mul(100).round(0).alias("duel_win_pct"),
    )
    E = D.filter(pl.col("kill_type") == "enemy")
    tagsum = E.group_by("demo_id").agg(*[pl.col(t).fill_null(False).sum().alias(t) for t in TAGS])
    dom = tagsum.unpivot(index="demo_id", variable_name="tag", value_name="n").filter(
        (pl.col("n") > 0) & (pl.col("tag") != "not_traded")
    ).sort("n", descending=True).group_by("demo_id", maintain_order=True).first()
    d = D.group_by("demo_id").agg(pl.len().alias("deaths"))
    return (
        X.join(kills, on="demo_id", how="left")
        .join(d, on="demo_id", how="left")
        .join(mech, on="demo_id", how="left")
        .join(dom.select("demo_id", pl.col("tag").alias("top_tag"), pl.col("n").alias("top_tag_n")), on="demo_id", how="left")
        .with_columns(
            pl.when(pl.col("rounds_won") > pl.col("rounds_lost")).then(pl.lit("win"))
            .when(pl.col("rounds_won") < pl.col("rounds_lost")).then(pl.lit("loss"))
            .otherwise(pl.lit("draw")).alias("result"),
            # FACEIT start date when synced (date_known), otherwise the demo file date (an estimate)
            pl.coalesce(pl.col("started_at").str.slice(0, 10), pl.col("file_time").str.slice(0, 10)).alias("date"),
        )
        .sort("match_no", descending=True)
    )


@cached
def round_table(demo_id: str, player: str = PLAYER) -> pl.DataFrame:
    """One row per round from the player's side: side, result (win/loss), kills, death (tags, ticks), duels."""
    sid = PLAYERS[player].steamid
    t = store.read_demo_tables(demo_id, ["rounds", "kills"])
    rounds = t["rounds"].filter(~pl.col("is_knife_round"))
    ticks = pl.read_parquet(store.demo_dir(demo_id) / "ticks.parquet", columns=["steamid", "team_num", "round_num"])
    team = ticks.filter(pl.col("steamid") == sid).group_by("round_num").agg(pl.col("team_num").mode().first().alias("team"))
    k = assign_round(t["kills"], t["rounds"])
    kills = k.filter((pl.col("attacker_steamid") == sid) & (pl.col("victim_side") != pl.col("attacker_side"))) \
        .group_by("round_num").agg(pl.len().alias("kills"))
    D = deaths().filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player))
    dth = D.select("round_num", pl.lit(True).alias("died"), "tags", "death_tick", "goto_tick")
    A = engagements().filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player) & pl.col("engaged"))
    duel = A.group_by("round_num").agg(pl.len().alias("duels"), (pl.col("outcome") == "win").sum().alias("duels_won"))
    return (
        rounds.select("round_num", "winner", "freeze_end_tick", "end_tick")
        .join(team, on="round_num", how="left")
        .join(kills, on="round_num", how="left")
        .join(dth, on="round_num", how="left")
        .join(duel, on="round_num", how="left")
        .with_columns(
            pl.when(pl.col("team") == 3).then(pl.lit("CT")).otherwise(pl.lit("T")).alias("side"),
            pl.when(pl.col("winner") == pl.col("team")).then(pl.lit("win")).otherwise(pl.lit("loss")).alias("result"),
            pl.col("kills").fill_null(0),
            pl.col("died").fill_null(False),
            pl.col("duels").fill_null(0),
            pl.col("duels_won").fill_null(0),
        )
        .sort("round_num")
    )


@cached
def donk_reference() -> dict[str, float | None]:
    """donk's FACEIT level on the per-match progress metrics (the dashed line on the Progress page)."""
    A, D, K = engagements(), deaths(), kills_per_match()
    e = A.filter((pl.col("group") == "donk FACEIT") & pl.col("engaged"))
    faceit_demos = e["demo_id"].unique().to_list()
    kd = D.filter(pl.col("group") == "donk FACEIT")
    kills = K.filter((pl.col("player") == "donk") & pl.col("demo_id").is_in(faceit_demos))["kills"].sum()
    return {
        "ttd_ms": e["ttd_ms"].median(), "acc_pct": e["accurate_speed"].mean() * 100,
        "xh_deg": e["crosshair_err_deg"].median(), "duel_win_pct": (e["outcome"] == "win").mean() * 100,
        "kd": kills / kd.height if kd.height else None,
    }


def missing_demos(player: str = PLAYER) -> list[dict]:
    """Matches in the FACEIT history (last sync) whose demo is not in the data yet, newer than 30 days.

    Not cached: the 30-day cutoff moves with the clock.
    """
    M = match_table(player)
    have = set(M["faceit_match_id"].drop_nulls().to_list()) if "faceit_match_id" in M.columns else set()
    cutoff = datetime.now(timezone.utc) - timedelta(days=MISSING_DEMO_DAYS)
    out = []
    for h in faceit.history():
        if h["match_id"] in have or not h.get("started_at"):
            continue
        if datetime.fromisoformat(h["started_at"]) >= cutoff:
            out.append(h)
    return out


@cached
def ghost_rows(demo_id: str, player: str = PLAYER) -> list[dict]:
    """Nearest donk engagements for every engagement of the player in one match (ghost_table rows)."""
    g = ghost.ghost_table(player, demo_id=demo_id)
    return g.sort("round_num", "first_seen_tick", "rank").to_dicts() if g.height else []


def players() -> list[dict]:
    """Players with processed matches, the default player first."""
    if not has_data():
        return []
    counts = dict(store.load_matches().group_by("player").len().rows())
    return [{"key": p, "matches": counts[p], "default": p == PLAYER}
            for p in sorted(counts, key=lambda p: (p != PLAYER, p))]


@cached
def match_summary(demo_id: str, player: str = PLAYER, review: bool = False, references: str = "build") -> dict:
    """Memoized match_report.match_summary. The references cache is not part of data_version, so a
    page that must not wait reads the summary with references="skip" and adds them with
    match_report.with_references (fresh cache only) on every request."""
    return match_report.match_summary(demo_id, player, review=review, references=references)


@cached
def recent_form(player: str = PLAYER, n: int = 5) -> dict:
    """Time-to-damage and first-shot accuracy over the player's last n matches, next to donk FACEIT."""
    M = match_table(player)
    A = engagements()
    mine = A.filter(pl.col("demo_id").is_in(M.head(n)["demo_id"].to_list()) & (pl.col("player") == player)
                    & pl.col("engaged"))
    donk = A.filter((pl.col("group") == "donk FACEIT") & pl.col("engaged"))

    def pct(s: pl.Series) -> float | None:
        m = s.mean()
        return None if m is None else m * 100

    return {"matches": min(n, M.height), "ttd_ms": mine["ttd_ms"].median(), "acc_pct": pct(mine["accurate_speed"]),
            "donk_ttd_ms": donk["ttd_ms"].median(), "donk_acc_pct": pct(donk["accurate_speed"])}


@cached
def progress(player: str = PLAYER) -> dict:
    """Per-match metrics in match order, and donk FACEIT's level on the same metrics (Progress page)."""
    D = deaths()
    E = D.filter((pl.col("player") == player) & (pl.col("kill_type") == "enemy"))
    per = E.group_by("demo_id").agg(*[(pl.col(t).fill_null(False).mean() * 100).alias(t) for t in TAGS])
    M = match_table(player).sort("match_no").with_columns(
        pl.when(pl.col("deaths") > 0).then((pl.col("kills") / pl.col("deaths")).round(2)).alias("kd"),
    ).join(per, on="demo_id", how="left")
    rows = [r | {"death_tag_pct": {t: r.pop(t) for t in TAGS}} for r in M.to_dicts()]
    donk_e = D.filter((pl.col("group") == "donk FACEIT") & (pl.col("kill_type") == "enemy"))
    donk_tags = {}
    for t in TAGS:
        m = donk_e[t].mean() if donk_e.height else None
        donk_tags[t] = None if m is None else m * 100
    return {"matches": rows, "donk": donk_reference() | {"death_tag_pct": donk_tags}}


@cached
def benchmark(map: str | None = None, weapon: str | None = None, appear: str | None = None) -> dict:
    """Mechanics per group (jkowi, donk FACEIT, donk pro) under the filters; death causes use the map filter only."""
    A, D = engagements(), deaths()
    T = bm.mechanics(bm.Filters(map=map, weapon=weapon, appear=appear).apply(A), ["group"])
    R = bm.death_rates(D.filter(pl.col("map") == map) if map else D, ["group"])
    return {
        "maps": sorted(A["map"].unique().to_list()),
        "mechanics": T.to_dicts(),
        "death_rates": [{"group": r["group"], "deaths": r["kematian"], "priority_mean": r["priority_rata2"],
                         "pct": {t: r[f"pct_{t}"] for t in TAGS}} for r in R.to_dicts()],
    }

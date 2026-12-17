"""Match dates entered by hand: the real start time of a match, which a demo file does not hold.

Without a FACEIT sync the only date of a match is an estimate: the demo file's time, which is the
download time (demos downloaded together share it). Demos are ingested in bulk with that default,
and the user enters the real start time later, per match, on the Matches page.

FILE  labels/match_dates.csv, one row per dated match:
  demo_id     the demo (data/parsed/<demo_id>)
  played_at   start time of the match, ISO 8601 in UTC (seconds)
  updated_at  UTC time of the last change

The file sits outside data/ because it cannot be rebuilt (the demo files are deleted after
ingest), and holds no player names, so it is committed as a backup, like labels/death_tags.csv.

DATE OF A MATCH (with_dates): the date entered here, else the FACEIT start time (sync), else the
demo file time (an estimate). The match order (match_no) follows that date.
"""

from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl

from road_to_donk.config import LABELS_DIR

DATES_FILE = LABELS_DIR / "match_dates.csv"
SCHEMA = {"demo_id": pl.String, "played_at": pl.String, "updated_at": pl.String}
EARLIEST = datetime(2023, 9, 27, tzinfo=timezone.utc)  # CS2 release: no CS2 demo is older
FUTURE_SLACK = timedelta(minutes=5)  # clock differences; a match cannot start later than now
SOURCES = ("manual", "faceit", "estimate")
_lock = threading.Lock()  # one read-modify-write at a time (API requests run in a thread pool)


class MatchDateError(ValueError):
    """A start time that cannot be right: no time zone, before CS2 existed, or in the future."""


def _file(path: Path | None) -> Path:
    return DATES_FILE if path is None else path


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="seconds")


def read(path: Path | None = None) -> dict[str, str]:
    """demo_id -> played_at (ISO, UTC); empty while the file does not exist."""
    f = _file(path)
    if not f.exists():
        return {}
    df = pl.read_csv(f, schema=SCHEMA)
    return dict(zip(df["demo_id"], df["played_at"]))


def parse_played_at(value: str, now: datetime | None = None) -> str:
    """Check a start time and return it as ISO 8601 in UTC. The time zone is required: a time
    without one would be read in the server's zone, not the one the user meant."""
    try:
        t = datetime.fromisoformat(value.strip())
    except ValueError as e:
        raise MatchDateError(f"not an ISO 8601 date and time: {value!r}") from e
    if t.tzinfo is None:
        raise MatchDateError(f"the time needs a time zone (e.g. Z or +07:00): {value!r}")
    if t < EARLIEST:
        raise MatchDateError(f"{value} is before CS2 was released ({EARLIEST.date()})")
    if t > (now or datetime.now(timezone.utc)) + FUTURE_SLACK:
        raise MatchDateError(f"{value} is in the future")
    return _iso(t)


def set_date(demo_id: str, played_at: str | None, path: Path | None = None, now: datetime | None = None) -> str | None:
    """Enter (or with None, remove) the start time of one match. Returns the stored value."""
    f = _file(path)
    now = now or datetime.now(timezone.utc)
    value = None if played_at is None else parse_played_at(played_at, now)
    with _lock:
        df = pl.read_csv(f, schema=SCHEMA) if f.exists() else pl.DataFrame(schema=SCHEMA)
        df = df.filter(pl.col("demo_id") != demo_id)
        if value is not None:
            df = pl.concat([df, pl.DataFrame([{"demo_id": demo_id, "played_at": value, "updated_at": _iso(now)}],
                                             schema=SCHEMA)])
        if df.height or f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f.name + ".tmp")
            df.sort("demo_id").write_csv(tmp, line_terminator="\n")  # sorted: a new date is a one-line diff
            os.replace(tmp, f)  # never leave a half-written file behind
    return value


def _ts(col: str) -> pl.Expr:
    return pl.col(col).str.to_datetime("%Y-%m-%dT%H:%M:%S%z", time_zone="UTC", strict=False)


def with_dates(X: pl.DataFrame, dates: dict[str, str] | None = None) -> pl.DataFrame:
    """The matches table (store.load_matches) with each match's date and the match order from it.

    Adds played_at (ISO, UTC: entered date, else FACEIT start, else demo file time) and
    date_source (manual | faceit | estimate); sets date_known (not an estimate) and match_no
    (1 = oldest, per player, by played_at, then game build and file time for equal times).
    """
    if X.is_empty():
        return X
    d = read() if dates is None else dates
    D = pl.DataFrame({"demo_id": list(d), "manual_at": list(d.values())}, schema={"demo_id": pl.String, "manual_at": pl.String})
    X = X.drop("played_at", "date_source", strict=False).join(D, on="demo_id", how="left")
    return (
        X.with_columns(
            pl.coalesce(_ts("manual_at"), _ts("started_at"), _ts("file_time")).alias("_at"),
            pl.when(pl.col("manual_at").is_not_null()).then(pl.lit("manual"))
            .when(pl.col("started_at").is_not_null()).then(pl.lit("faceit"))
            .otherwise(pl.lit("estimate")).alias("date_source"),
        )
        .with_columns(
            pl.col("_at").dt.strftime("%Y-%m-%dT%H:%M:%S+00:00").alias("played_at"),
            (pl.col("date_source") != "estimate").alias("date_known"),
        )
        .sort("player", "_at", "build_num", "file_time", nulls_last=True)
        .with_columns(pl.int_range(1, pl.len() + 1).over("player").alias("match_no"))
        .drop("_at", "manual_at")
    )

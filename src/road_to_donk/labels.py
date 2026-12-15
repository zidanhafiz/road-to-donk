"""Hand labels of the death tags (Phase 7 G0): does each tag describe what happened?

The death tags come from rules (deaths.py). Later steps build on them (moment labels, death
summary), so the user checks them by hand while rewatching deaths, and the precision per tag
shows which rules need fixing.

FILE  labels/death_tags.csv, one row per (death, tag):
  demo_id     the demo (data/parsed/<demo_id>)
  round_num   round of the death
  death_tick  tick of the death; with demo_id it names the death
  tag         one of the tags the pipeline gave that death (deaths.TAGS)
  verdict     correct | wrong. Unsure cases are left unlabelled.
  note        optional short free text (one line, at most NOTE_MAX characters)
  labeled_at  UTC time of the last change (ISO 8601, seconds)

The file sits outside data/ because it cannot be rebuilt from the demos, and holds no player
names, so it is committed as a backup. Rows stay sorted by the key, so a new label is a one-line
diff. It is created by the first label.

PRECISION of a tag = correct / labelled, over labels whose tag the death still carries (a rule
change can drop a tag; such labels are counted as stale, not as evidence). It only measures how
often a tag is right when given: deaths a rule missed are not labelled here.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from pathlib import Path

import polars as pl

from road_to_donk.benchmark import md
from road_to_donk.config import DEATH_TAG_WEIGHTS, LABELS_DIR, TAG_PRECISION_MIN

DEATH_TAGS_FILE = LABELS_DIR / "death_tags.csv"
VERDICTS = ("correct", "wrong")
KEY = ["demo_id", "round_num", "death_tick", "tag"]
SCHEMA = {
    "demo_id": pl.String, "round_num": pl.Int64, "death_tick": pl.Int64, "tag": pl.String,
    "verdict": pl.String, "note": pl.String, "labeled_at": pl.String,
}
NOTE_MAX = 200
_lock = threading.Lock()  # one read-modify-write at a time (API requests run in a thread pool)


class LabelError(ValueError):
    """A label that does not fit the match: unknown death, a tag the death does not carry, bad verdict."""


def _file(path: Path | None) -> Path:
    return DEATH_TAGS_FILE if path is None else path


def read(path: Path | None = None) -> pl.DataFrame:
    """All death tag labels; empty (with the columns) while the file does not exist."""
    f = _file(path)
    if not f.exists():
        return pl.DataFrame(schema=SCHEMA)
    return pl.read_csv(f, schema=SCHEMA)


def _write(df: pl.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    df.select(list(SCHEMA)).sort(KEY).write_csv(tmp, line_terminator="\n")
    os.replace(tmp, path)  # never leave a half-written file behind


def clean_note(note: str | None) -> str | None:
    """One line, trimmed, at most NOTE_MAX characters; empty means no note."""
    if note is None:
        return None
    return " ".join(note.split())[:NOTE_MAX] or None


def for_demo(demo_id: str, path: Path | None = None) -> list[dict]:
    """Labels of one demo, as dicts without demo_id, in file order."""
    return read(path).filter(pl.col("demo_id") == demo_id).drop("demo_id").to_dicts()


def check(rows: Iterable[Mapping], deaths: pl.DataFrame) -> None:
    """Raise LabelError unless every row to set names a death of the match and a tag it carries.

    `deaths`: the match's deaths with round_num, death_tick and tags (list). Rows that clear a
    label (verdict None) are not checked, so labels left behind by a rule change can be removed.
    """
    known = {(r["round_num"], r["death_tick"]): set(r["tags"] or []) for r in deaths.iter_rows(named=True)}
    for r in rows:
        if r.get("verdict") is None:
            continue
        if r["verdict"] not in VERDICTS:
            raise LabelError(f"verdict must be one of {', '.join(VERDICTS)}, not {r['verdict']!r}")
        tags = known.get((r["round_num"], r["death_tick"]))
        if tags is None:
            raise LabelError(f"no death in round {r['round_num']} at tick {r['death_tick']} in this match")
        if r["tag"] not in tags:
            raise LabelError(f"the death in round {r['round_num']} at tick {r['death_tick']} "
                             f"does not carry the tag {r['tag']!r}")


def upsert(demo_id: str, rows: Iterable[Mapping], *, path: Path | None = None,
           now: datetime | None = None) -> pl.DataFrame:
    """Set labels of one demo, keyed by (demo_id, round_num, death_tick, tag); verdict None removes one.

    rows: round_num, death_tick, tag, verdict, note (optional). The last row wins for a repeated
    key. Call check() first. Returns the whole file after the change.
    """
    f = _file(path)
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    latest: dict[tuple, dict] = {}
    for r in rows:
        if r.get("verdict") is not None and r["verdict"] not in VERDICTS:
            raise LabelError(f"verdict must be one of {', '.join(VERDICTS)}, not {r['verdict']!r}")
        k = (demo_id, int(r["round_num"]), int(r["death_tick"]), str(r["tag"]))
        latest[k] = {
            "demo_id": k[0], "round_num": k[1], "death_tick": k[2], "tag": k[3], "verdict": r.get("verdict"),
            "note": clean_note(r.get("note")), "labeled_at": stamp,
        }
    with _lock:
        df = read(f)
        if latest:
            changed = pl.DataFrame([list(k) for k in latest], schema=KEY, orient="row")
            keep = df.join(changed, on=KEY, how="anti")
            new = pl.DataFrame([v for v in latest.values() if v["verdict"] is not None], schema=SCHEMA)
            df = pl.concat([keep, new])
            if df.height or f.exists():
                _write(df, f)
    return df.sort(KEY)


def precision(labels: pl.DataFrame, deaths: pl.DataFrame | None = None) -> pl.DataFrame:
    """Per tag (DEATH_TAG_WEIGHTS order, labelled tags only): n_labeled, n_correct, precision (0-1),
    below_min (precision < TAG_PRECISION_MIN).

    With `deaths` (demo_id, round_num, death_tick, tags), labels whose tag the death no longer
    carries are left out; stale_labels() counts them.
    """
    if deaths is not None:
        labels = _current(labels, deaths)
    order = {t: i for i, t in enumerate(DEATH_TAG_WEIGHTS)}
    return (
        labels.group_by("tag")
        .agg(pl.len().alias("n_labeled"), (pl.col("verdict") == "correct").sum().alias("n_correct"))
        .with_columns(pl.col("n_labeled").cast(pl.Int64), pl.col("n_correct").cast(pl.Int64))
        .with_columns((pl.col("n_correct") / pl.col("n_labeled")).alias("precision"))
        .with_columns((pl.col("precision") < TAG_PRECISION_MIN).alias("below_min"))
        .sort(pl.col("tag").replace_strict(order, default=len(order), return_dtype=pl.Int64), "tag")
    )


def _current(labels: pl.DataFrame, deaths: pl.DataFrame) -> pl.DataFrame:
    tags = deaths.select("demo_id", "round_num", "death_tick", pl.col("tags").alias("tag")).explode("tag").cast(
        {"round_num": pl.Int64, "death_tick": pl.Int64}
    )
    return labels.join(tags.drop_nulls("tag").unique(), on=KEY, how="semi")


def stale_labels(labels: pl.DataFrame, deaths: pl.DataFrame) -> int:
    """Labels whose death or tag is no longer in the data (rule change, demo removed)."""
    return labels.height - _current(labels, deaths).height


def precision_md(labels: pl.DataFrame, deaths: pl.DataFrame | None = None) -> str | None:
    """Markdown section for summary.md (Indonesian, like the rest of the report); None without labels."""
    if labels.is_empty():
        return None
    p = precision(labels, deaths)
    rows = p.select(
        "tag", "n_labeled", "n_correct",
        (pl.col("precision") * 100).round(1).alias("presisi_pct"),
        pl.when(pl.col("below_min")).then(pl.lit("perbaiki")).otherwise(pl.lit("")).alias("status"),
    )
    n_deaths = labels.select("demo_id", "death_tick").unique().height
    stale = stale_labels(labels, deaths) if deaths is not None else 0
    return (
        "## Validasi tag kematian (label manual)\n\n"
        f"Dari `labels/death_tags.csv`: {labels.height} label di {n_deaths} kematian. "
        "Presisi = label `correct` / semua label tag itu (hanya mengukur tag yang diberikan, bukan tag "
        f"yang terlewat). Tag dengan presisi < {TAG_PRECISION_MIN * 100:g}% ditandai `perbaiki`."
        + (f" {stale} label tidak dihitung karena tag itu sudah tidak ada di kematiannya." if stale else "")
        + "\n\n" + md(rows) + "\n"
    )

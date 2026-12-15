"""Death summary (Phase 7 G9a): what each death of the target player cost in win probability.

PER DEATH
  wp_before   win probability of the player's team just before the death
  wp_after    the same just after it
  wp_lost     wp_before - wp_after. Usually > 0; can be slightly negative, since the table is
              empirical (smoothed cells, the time bucket can change between two state points).
  wp_n        state points in the table cell of the state after the death; null when that state is
              terminal (the player was the last one alive on the team: the round is lost, wp_after 0)
  All from winprob.player_events (G2: lookup table with hierarchical smoothing, open states clipped
  to [WP_CLIP, 1 - WP_CLIP], the demo's own rounds left out of the table).

MATCHING
  A death (deaths table: round_num, death_tick) takes the player_events death row with the same
  round and tick. A death without one keeps null values: the table ignores kills after the round
  was decided (end_tick) and rounds without a CT/T winner.

ORDER
  Costliest first: wp_lost descending; deaths without a cost last; ties by round, then tick.
  `cost_rank` 1 = costliest. Tag weights (config.DEATH_TAG_WEIGHTS, `priority`) do not order deaths
  here any more. `rank` (the priority order) stays on each death only because the AI coach input,
  and the cached paid reviews, refer to deaths by it.

MATCH SUMMARY
  wp_lost_total   sum of wp_lost over deaths with a cost. Sums win probability over rounds, so it
                  reads as "rounds lost through deaths" in expectation (1.0 = one whole round).
  deaths_with_wp  deaths that have a cost
  costliest       the DEATH_SUMMARY_TOP deaths with the highest wp_lost

LABELS AND REFERENCES (G9b, add_review; match_report.match_summary(review=True))
  label, moment_idx  the G3 death moment of the same round and tick (moments_<player>); null without one
                     (e.g. a death after the round was decided has no evaluated moment row)
  reference          the death's G5 case (references_match) in short, null without a case (not killed
                     by an enemy, after the round end, no snapshot before the contact, the reference
                     player): status (suggest | no_clear | not_enough), level, n, n_donk, own_choice,
                     best, against, diff (mean wp_delta of best minus the comparison group),
                     decision_tick (where the replay link and the ghost examples sync), map, examples
                     (references_match RefExample rows) and text (review_text.short_items: one line)
  Match summary adds:
  labels             label -> deaths with that label (deaths without a label are not counted)
  deaths_avoidable   deaths labelled AVOIDABLE_LABELS (mistake, blunder)
  wp_lost_avoidable  sum of wp_lost over those with a cost: the part of wp_lost_total that came from
                     avoidable deaths; null when no death has a cost (like wp_lost_total)
"""

from __future__ import annotations

import math

import polars as pl

from road_to_donk import winprob
from road_to_donk.config import AVOIDABLE_LABELS, DEATH_SUMMARY_TOP, WP_DISPLAY_STEP
from road_to_donk.moments import LABELS

WP_KEYS = ("wp_before", "wp_after", "wp_lost", "wp_n")
COST_KEYS = ("cost_rank", *WP_KEYS)  # keys this module adds to a death
REVIEW_KEYS = ("label", "moment_idx", "reference")  # keys add_review adds (G9b)


def death_wp(deaths: pl.DataFrame, events: pl.DataFrame) -> pl.DataFrame:
    """Deaths (round_num, death_tick, ...) with wp_before, wp_after, wp_lost, wp_n from player_events
    rows (event == "death"). Every death is kept; one without a matching event gets nulls."""
    ev = (
        events.filter(pl.col("event") == "death")
        .select(pl.col("round_num").cast(pl.Int64), pl.col("tick").cast(pl.Int64).alias("death_tick"),
                "wp_before", "wp_after", "wp_lost", pl.col("wp_n_after").cast(pl.Int64).alias("wp_n"))
        .unique(["round_num", "death_tick"], keep="first")
    )
    keyed = deaths.with_columns(pl.col("round_num").cast(pl.Int64).alias("_r"),
                                pl.col("death_tick").cast(pl.Int64).alias("_t"))
    return (keyed.join(ev, left_on=["_r", "_t"], right_on=["round_num", "death_tick"], how="left")
            .drop("_r", "_t"))


def player_death_wp(demo_id: str, steamid: int, deaths: pl.DataFrame,
                    table: pl.DataFrame | None = None) -> pl.DataFrame:
    """death_wp for one player's deaths in a stored demo (`table`: the win probability table,
    default the saved one)."""
    return death_wp(deaths, winprob.player_events(demo_id, steamid, table))


def order_by_cost(deaths: list[dict]) -> list[dict]:
    """Deaths (dicts with round, death_tick and the WP_KEYS) costliest first, with `cost_rank`."""
    def key(d: dict):
        lost = d.get("wp_lost")
        return (lost is None, -(lost or 0.0), d["round"], d.get("death_tick") or 0)
    return [d | {"cost_rank": i} for i, d in enumerate(sorted(deaths, key=key), 1)]


def summarize(deaths: list[dict], top: int = DEATH_SUMMARY_TOP) -> dict:
    """Match summary of deaths already ordered by order_by_cost (see the module docstring). The label
    keys count only deaths that went through add_review (others have no label)."""
    costed = [d for d in deaths if d.get("wp_lost") is not None]
    labels = [d.get("label") for d in deaths]
    return {
        "wp_lost_total": sum(d["wp_lost"] for d in costed) if costed else None,
        "deaths_with_wp": len(costed),
        "costliest": [{k: d[k] for k in ("cost_rank", "round", "time", "wp_before", "wp_after", "wp_lost")}
                      for d in costed[:top]],
        "labels": {lb: labels.count(lb) for lb in LABELS if lb in labels},
        "deaths_avoidable": sum(1 for lb in labels if lb in AVOIDABLE_LABELS),
        "wp_lost_avoidable": sum(d["wp_lost"] for d in costed if d.get("label") in AVOIDABLE_LABELS) if costed else None,
    }


def death_reference(case: dict, map_name: str) -> dict:
    """A references_match case in short, for the death summary (module docstring, G9b)."""
    from road_to_donk.review_text import short_items  # review_text imports this module

    sug = case["suggestion"]
    return {"status": sug["status"], "level": case["level"], "n": case["n"], "n_donk": case["n_donk"],
            "own_choice": case["own"]["choice"], "best": sug["best"], "against": sug["against"],
            "diff": sug["diff"], "decision_tick": case["decision_tick"], "map": map_name,
            "examples": list(case["examples"]), "text": short_items(case)}


def add_review(deaths: list[dict], moments: list[dict], cases: list[dict], map_name: str) -> list[dict]:
    """Deaths (dicts with round, death_tick) with label, moment_idx and reference (module docstring, G9b).

    moments: the player's death moments (round_num, tick, moment_idx, label); cases: the
    references_match cases of the match (round, death_tick, ...); map_name: without de_.
    """
    mom = {(int(m["round_num"]), int(m["tick"])): m for m in moments}
    by_death = {(int(c["round"]), int(c["death_tick"])): c for c in cases}
    out = []
    for d in deaths:
        key = (int(d["round"]), int(d["death_tick"]))
        m, c = mom.get(key), by_death.get(key)
        out.append(d | {"label": m["label"] if m else None,
                        "moment_idx": int(m["moment_idx"]) if m else None,
                        "reference": death_reference(c, map_name) if c else None})
    return out


def pct_step(p: float | None, step: int = WP_DISPLAY_STEP) -> int | None:
    """A probability (0-1) as whole percent rounded to `step` points, halves up (the same formula as
    wpPct in web/src/match/helpers.ts, so the report and the UI show the same numbers)."""
    return None if p is None else int(math.floor(p * 100 / step + 0.5) * step)


def before_after(d: dict) -> str:
    """'55% → 30%' (rounded to WP_DISPLAY_STEP), or '-' without a cost."""
    if d.get("wp_before") is None or d.get("wp_after") is None:
        return "-"
    return f"{pct_step(d['wp_before'])}% → {pct_step(d['wp_after'])}%"


def lost_text(d: dict) -> str:
    """Percentage points lost as shown: before minus after of the two rounded values ('25');
    '-' without a cost."""
    if d.get("wp_before") is None or d.get("wp_after") is None:
        return "-"
    return str(pct_step(d["wp_before"]) - pct_step(d["wp_after"]))


def death_summary_md(s: dict) -> str:
    """Markdown section 'Ringkasan kematian' (Indonesian, like the rest of the match report) from a
    match_summary: total win probability lost through deaths and the costliest deaths."""
    ds = s["death_summary"]
    if not s["death_list"]:
        return "## Ringkasan kematian\n\nTidak ada kematian.\n"
    lines = [
        "## Ringkasan kematian",
        "",
        "Peluang menang = peluang tim kamu memenangkan ronde, dari tabel empiris semua demo (G2), "
        f"dibulatkan ke {WP_DISPLAY_STEP}%. *hilang* = sebelum mati dikurangi sesudah mati.",
        "",
    ]
    if ds["wp_lost_total"] is None:
        lines.append("Tidak ada kematian yang punya nilai peluang menang (mis. semuanya setelah ronde selesai).")
    else:
        lines.append(
            f"Total peluang menang yang hilang dari {ds['deaths_with_wp']} kematian: "
            f"**{ds['wp_lost_total']:.2f} ronde** (jumlah penurunan peluang menang; 1 = satu ronde penuh).")
        if ds.get("labels"):
            lines += ["", f"Dari kematian bisa-dihindari ({' + '.join(AVOIDABLE_LABELS)}, "
                          f"{ds['deaths_avoidable']} kematian): **{ds['wp_lost_avoidable']:.2f} ronde**. "
                          "Label kematian (G3): " + ", ".join(f"{k} {v}" for k, v in ds["labels"].items()) + "."]
        lines += ["", f"{len(ds['costliest'])} kematian termahal:", "",
                  "| # | ronde | waktu | peluang menang | hilang (poin %) |", "|---|---|---|---|---|"]
        lines += [f"| {d['cost_rank']} | {d['round']} | {d['time']} | {before_after(d)} | {lost_text(d)} |"
                  for d in ds["costliest"]]
    return "\n".join(lines) + "\n"

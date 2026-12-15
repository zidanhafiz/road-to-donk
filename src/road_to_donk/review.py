"""Game Review data for the radar replay (Phase 7 G10, part 1): eval bar and moments per round.

Read-only view over winprob.eval_bar (G2) and the moments cache (G3); nothing is stored here.
Everything is from the perspective of the player's team in that round (views.round_table side).

EVAL BAR STEPS (one round)
  The step series of winprob.eval_bar turned into the player's team win probability:
  wp = wp_ct on CT, 1 - wp_ct on T. One step per state point (freeze_end, each kill, the plant) and
  a round_end step at end_tick with the result (1 won, 0 lost). A value holds until the next step.
  wp_n / wp_level: table cell size and backoff level of the step (round_end: null / -1, terminal).
  alive_own / alive_enemy: players alive on the player's team / the other team after the step.

MOMENTS (one round)
  The rows of moments_<player>.parquet for the round, with stable English keys (type, label,
  reasons, context; params as an object). `opponent` is the roster name of the other player of a
  kill / death / duel (text from the demo, passed through as is). wp_delta = wp_after - wp_before.
  Texts for the keys are in the frontend locales (section gameReview); G7 adds full sentences.

ROUND SUMMARY (match)
  Per round: side, result, moment and label counts (evaluated moments only, like moments.py), and the
  decisive moment = the player's evaluated moment with the largest |wp_delta| (ties: the earliest).
"""

from __future__ import annotations

import json

import polars as pl

from road_to_donk import moments, store, views, winprob
from road_to_donk.config import PLAYERS
from road_to_donk.moments import LABELS

# Keys moments.py can put in `reasons` and `context` (see its docstring); the locales test checks that
# the frontend has a text for each.
REASON_KEYS = ("moving_shot", "seen_from_edge", "slow_first_shot", "lost_first_sight", "crossfire", "team_kill",
               "no_clear_error", "high_impact")
CONTEXT_KEYS = ("saw_first", "seen_first", "prefire", "wallbang", "trade_gave", "trade_received", "flashed",
                "not_traded", "after_round_end", "grenade", "no_contact")


def _num(v, nd: int = 4):
    return None if v is None else round(float(v), nd)


def round_steps(bar: pl.DataFrame, round_num: int, side: str) -> list[dict]:
    """Eval bar steps of one round for a team on `side` ("CT" / "T"); see the module docstring."""
    r = bar.filter(pl.col("round_num") == round_num).sort("seq")
    own_ct = side == "CT"
    out = []
    for s in r.iter_rows(named=True):
        wp = s["wp_ct"] if own_ct else (None if s["wp_ct"] is None else 1.0 - s["wp_ct"])
        out.append({
            "tick": int(s["tick"]), "clock_s": _num(s["clock_s"], 2), "event": s["event"], "wp": _num(wp),
            "wp_n": None if s["wp_n"] is None else int(s["wp_n"]), "wp_level": int(s["wp_level"]),
            "alive_own": int(s["alive_ct"] if own_ct else s["alive_t"]),
            "alive_enemy": int(s["alive_t"] if own_ct else s["alive_ct"]),
            "bomb_planted": bool(s["bomb_planted"]),
        })
    return out


def moment_items(m: pl.DataFrame, roster: dict[int, str]) -> list[dict]:
    """Moments of one round (rows of the moments cache) as API items, in moment order."""
    out = []
    for r in m.sort("moment_idx").iter_rows(named=True):
        opp = r["opponent_steamid"]
        out.append({
            "idx": int(r["moment_idx"]), "type": r["type"], "tick": int(r["tick"]), "clock_s": _num(r["clock_s"], 2),
            "label": r["label"], "evaluated": bool(r["evaluated"]),
            "reasons": list(r["reasons"] or []), "context": list(r["context"] or []),
            "params": json.loads(r["params"]) if r["params"] else {},
            "wp_before": _num(r["wp_before"]), "wp_after": _num(r["wp_after"]), "wp_delta": _num(r["wp_delta"]),
            "wp_n": None if r["wp_n"] is None else int(r["wp_n"]),
            "first_seen_tick": None if r["first_seen_tick"] is None else int(r["first_seen_tick"]),
            "goto_tick": int(r["goto_tick"]),
            "opponent": roster.get(int(opp)) if opp is not None else None,
            "weapon": r["weapon"], "grenade": r["grenade"], "trade": r["trade"],
            "team_kill": bool(r["team_kill"]), "after_round_end": bool(r["after_round_end"]),
        })
    return out


def decisive(items: list[dict]) -> dict | None:
    """The evaluated moment with the largest |wp_delta| (the earliest on a tie), or None."""
    best = None
    for m in items:
        if not m["evaluated"] or m["wp_delta"] is None:
            continue
        if best is None or abs(m["wp_delta"]) > abs(best["wp_delta"]):
            best = m
    return best


def label_counts(items: list[dict]) -> dict[str, int]:
    """Count per label over evaluated moments (every label present, 0 when absent)."""
    out = dict.fromkeys(LABELS, 0)
    for m in items:
        if m["evaluated"]:
            out[m["label"]] += 1
    return out


def _roster(meta: dict) -> dict[int, str]:
    return {int(k): v for k, v in meta["roster"].items()}


def _rounds(demo_id: str, player: str) -> pl.DataFrame:
    return views.round_table(demo_id, player).select("round_num", "side", "result")


def round_review(demo_id: str, round_num: int, player: str) -> dict:
    """Eval bar and moments of one round for the replay (GET /api/review/{demo_id}/{round})."""
    meta = store.read_meta(demo_id)
    rr = _rounds(demo_id, player).filter(pl.col("round_num") == round_num)
    side, result = (rr["side"][0], rr["result"][0]) if rr.height else (None, None)
    roster = _roster(meta)
    bar = winprob.eval_bar(demo_id)
    m = moments.load_moments(demo_id, player).filter(pl.col("round_num") == round_num)
    items = moment_items(m, roster)
    top = decisive(items)
    return {
        "demo_id": demo_id, "round": round_num, "player": player,
        "player_name": roster.get(PLAYERS[player].steamid, player),
        "side": side, "result": result, "tick_rate": float(meta["tick_rate"]),
        "steps": round_steps(bar, round_num, side) if side else [],
        "moments": items, "decisive_idx": top["idx"] if top else None,
    }


def match_review(demo_id: str, player: str) -> dict:
    """Per-round summary of a match (GET /api/review/{demo_id})."""
    meta = store.read_meta(demo_id)
    roster = _roster(meta)
    allm = moments.load_moments(demo_id, player)
    rounds, total = [], dict.fromkeys(LABELS, 0)
    for rn, side, result in _rounds(demo_id, player).iter_rows():
        items = moment_items(allm.filter(pl.col("round_num") == rn), roster)
        counts = label_counts(items)
        for k, v in counts.items():
            total[k] += v
        top = decisive(items)
        rounds.append({
            "round": rn, "side": side, "result": result, "moments": len(items), "labels": counts,
            "decisive": None if top is None else {k: top[k] for k in ("idx", "type", "label", "tick", "clock_s",
                                                                       "wp_before", "wp_after", "wp_delta")},
        })
    return {"demo_id": demo_id, "player": player, "labels": total, "rounds": rounds}

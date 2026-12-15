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
  Short labels for the keys are in the frontend locales (section gameReview). `text` holds the G7
  sentences of the moment (review_text.moment_items: {key, params, hindsight}, words in the `review`
  locale namespace), built from the raw cache row so the numbers match the match report.

ROUND CARD (one round)
  `card` = review_text.round_items: header (round, side, buy class of the player's team, result), the
  decisive moment, and one line on how the round went. buy: winprob.team_buys class of the player's
  side at freeze end; "unknown" without economy data.

DECISIVE MOMENT
  review_text.decisive_moment: the evaluated moment (not after the round's end) with the largest
  change of the SHOWN win probability (levels rounded to 5 %); ties: the earliest; none when no
  moment changes the shown level. The same rule for the round card, the moments panel badge and the
  match summary, so they always name the same moment.

ROUND SUMMARY (match)
  Per round: side, result, moment and label counts (evaluated moments only, like moments.py), and the
  decisive moment (above).
"""

from __future__ import annotations

import json

import polars as pl

from road_to_donk import moments, preaim, review_text, store, views, winprob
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


def moment_items(m: pl.DataFrame, roster: dict[int, str], preaim: dict[str, dict] | None = None) -> list[dict]:
    """Moments of one round (rows of the moments cache) as API items, in moment order, each with its
    G7 text items (`text`; with `preaim` = preaim.by_engagement, the pre-aim line of each fight)."""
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
            "text": review_text.moment_items(r, preaim),
        })
    return out


def decisive(m: pl.DataFrame) -> int | None:
    """moment_idx of the decisive moment of one round's moments cache rows (module docstring), or None."""
    top = review_text.decisive_moment(m.sort("moment_idx").iter_rows(named=True))
    return None if top is None else int(top["moment_idx"])


def round_buys(demo_id: str) -> dict[int, dict[str, str | None]]:
    """Per round: buy class of each side at freeze end ({"CT": "full", "T": "eco"}); empty without economy."""
    path = store.demo_dir(demo_id) / "economy.parquet"
    eco = pl.read_parquet(path) if path.exists() else pl.DataFrame()
    return {int(r["round_num"]): {"CT": r["buy_ct"], "T": r["buy_t"]}
            for r in winprob.team_buys(eco).iter_rows(named=True)}


def round_card(round_num: int, side: str | None, result: str | None, buy: str | None, m: pl.DataFrame) -> list[dict]:
    """Round card text items (review_text.round_items) of one round; empty for a round without a side."""
    if side is None:
        return []
    won = None if result is None else result == "win"
    return review_text.round_items(round_num=round_num, side=side, buy=buy, won=won,
                                   moments=m.sort("moment_idx").to_dicts())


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
    buy = round_buys(demo_id).get(round_num, {}).get(side) if side else None
    return {
        "demo_id": demo_id, "round": round_num, "player": player,
        "player_name": roster.get(PLAYERS[player].steamid, player),
        "side": side, "result": result, "buy": buy, "tick_rate": float(meta["tick_rate"]),
        "steps": round_steps(bar, round_num, side) if side else [],
        "moments": moment_items(m, roster, preaim.by_engagement(demo_id, player)), "decisive_idx": decisive(m),
        "card": round_card(round_num, side, result, buy, m),
    }


def match_review(demo_id: str, player: str) -> dict:
    """Per-round summary of a match (GET /api/review/{demo_id})."""
    meta = store.read_meta(demo_id)
    roster = _roster(meta)
    allm = moments.load_moments(demo_id, player)
    rounds, total = [], dict.fromkeys(LABELS, 0)
    for rn, side, result in _rounds(demo_id, player).iter_rows():
        m = allm.filter(pl.col("round_num") == rn)
        items = moment_items(m, roster)
        counts = label_counts(items)
        for k, v in counts.items():
            total[k] += v
        idx = decisive(m)
        top = next((x for x in items if x["idx"] == idx), None)
        rounds.append({
            "round": rn, "side": side, "result": result, "moments": len(items), "labels": counts,
            "decisive": None if top is None else {k: top[k] for k in ("idx", "type", "label", "tick", "clock_s",
                                                                       "wp_before", "wp_after", "wp_delta")},
        })
    return {"demo_id": demo_id, "player": player, "labels": total, "rounds": rounds}

"""Optional AI on top of the Game Review (Phase 7 G8): the AI review of a match and "explain this round".

Phase 9: the AI review replaces both the AI coach (coach.py) and the G8 match summary. It is one short call
per match: a verdict, 3 points, 1-2 drills, 2-3 deaths to rewatch (config.AI_MAX_CHARS caps every text).

Off by default (settings.py, mode "off"): the Game Review texts come from templates (G7) at $0.
Every call here is a PAID Claude API call; the app makes one only after the user confirmed the
estimated cost in the UI, and the CLI only with --yes.

INPUT (match_input / round_input; JSON, AI_INPUT_VERSION)
  Built from the Game Review data and the match stats only, never from raw tables:
    match          map, source, result from the player's side, score, kills, deaths
    death_summary  G9a: win probability lost through deaths (in rounds) and the costliest deaths
    labels         count per label over the player's evaluated moments (G3)
    stats          (match) Phase 9 match_stats: this match, the player's other matches and donk FACEIT,
                   a few columns of each Mechanics view (STAT_KEYS)
    death_tags     (match) share of deaths per tag: this match, usually, donk FACEIT (the AI coach input)
    deaths         (match) every death of the player: round, time, tick (goto, 5 s before), label, tags,
                   win probability points lost; the rewatch picks must be one of these
    rounds         per round: side, result, team buy, the eval bar (G2; a summary path of win
                   probability levels for the match, every step for one round), the round card
                   lines and the labelled moments with their G7 text lines (headline, verdict,
                   reasons, context, the pre-aim line of a fight: G6, preaim.by_engagement).
                   The match input keeps only the rounds with a great, mistake or blunder moment,
                   only those moments, and no round card (KEY_LABELS; Phase 9, a short input)
    hindsight      SEPARATE: the G7 hindsight lines (enemies off the radar, crossfire angles not
                   seen yet, where the killer was). Facts the player did not have at that moment;
                   the model may use them only in its own `hindsight` field.
    references     G5: what pros and donk did in situations similar to each death (REFERENCES)
  Texts are the G7 template lines rendered in the review language (review_text.render), so every
  number in the input is a number as the UI shows it (win probability rounded to 5%, whole ms,
  signed percentage points). No nicknames: opponents are not named (moments carry no names here),
  only "you" and "donk".

REFERENCES (G5)
  `references`: a list of per-death results, each {"round": int, "tick": int (the death tick),
  "items": [G7 text items]}, the items as review_text.case_items makes them (reference block, then
  hindsight). By default (AUTO) they come from references_match.load_references (reference_input:
  every case of the match, built when the cache is stale). The match input keeps only the deaths
  labelled mistake or blunder (config.AVOIDABLE_LABELS). Non-hindsight items go to
  input["references"] (linked to the death moment's idx when the tick matches); hindsight items go to
  input["hindsight"] (source "reference"). None (the reference player, or no reference could be
  built) leaves the key None.

OUTPUT (structured output, Pydantic)
  MatchReview       verdict, 3 points (fix or keep), 1-2 drills, 2-3 deaths to rewatch, hindsight
  RoundExplanation  summary, a note per moment (by idx), one takeaway, hindsight
  Written in the review language (the UI language, "en" or "id").

NUMBER RULE (check_review / check_round, the check_review rules of coach.py extended)
  Every number in the output text must appear in the input JSON. Numbers in the non-hindsight
  fields must appear in the input outside `hindsight`; the `hindsight` field may also use numbers
  of the hindsight part. A number with thousands separators ("1,250", "1.250") counts as itself
  and as a decimal, so both spellings match. Rounds and moment idx must exist in the input; a rewatch
  pick must be a death of the input (round and tick); a drill is played in the game (never a demo to
  watch) and its `how` may hold new numbers (minutes, repetitions). Every text must fit
  config.AI_MAX_CHARS (15% more in Indonesian) and name no JSON key (snake_case such as seen_from_edge):
  plain words only.
  A failed check is retried once with the problems listed; a second failure is stored with
  passed=false (it was paid for), like coach.review.

CACHE (AI_DIR, one JSON per result)
  <demo_id>/summary.<model>.<lang>.v<AI_INPUT_VERSION>.json
  <demo_id>/round<NN>.<model>.<lang>.v<AI_INPUT_VERSION>.json
  A cached result is returned without a call unless force. `stale` = made with an older prompt
  version, or the input changed since (input_hash, e.g. after a new ingest).

PROMPT CACHING
  The system prompt is three blocks: the fixed definitions and rules (the same for both tasks and
  both languages, marked cache_control), then the task rules, then the language line. Calls in a
  row (a retry, several matches, a batch) read the definitions from the cache.

BATCH (CLI: road-to-donk ai summary --batch, then road-to-donk ai collect)
  Match summaries through the Message Batches API: half price, not instant (usually < 1 h). The
  requests are stored under AI_DIR/batches/<batch_id>.json with their inputs; collect checks each
  result like a direct call. Failures get one retry in a new batch with the problems listed.
  A batch request cannot use server-side fallbacks.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import polars as pl
from pydantic import BaseModel, Field

from road_to_donk import config, coach, moments, review, review_text as rt, store, views, winprob
from road_to_donk.config import (
    AI_BATCH_DISCOUNT, AI_CHARS_PER_TOKEN, AI_EFFORT, AI_EST_OUTPUT_TOKENS, AI_PRICES,
    AI_LANG_LENGTH, AI_MAX_CHARS, AVOIDABLE_LABELS, COACH_FALLBACK_MODELS, MOMENT_BLUNDER_WP_LOST, MOMENT_GREAT_WP_ADDED, MOMENT_MISTAKE_WP_LOST,
)
from road_to_donk.death_cost import pct_step

LANGS = ("en", "id")
Kind = Literal["match", "round"]

# Bump when the shape or content of the input changes: it is part of the cache key.
# 2: G5 references per death and the G6 pre-aim line of each fight.
# 3: Phase 9 merged review: stats, death tags and deaths; only key rounds and avoidable deaths' references.
AI_INPUT_VERSION = 3
# Bump when a prompt or an output schema changes: older results then show as stale.
AI_PROMPT_VERSION = 3  # 2: Phase 9 short review and shorter round explanations; 3: plain words, no keys
MAX_ATTEMPTS = 2
MAX_TOKENS = 16000

lock = threading.Lock()  # one paid call at a time (double clicks, two tabs)
AUTO = "auto"  # references argument: load them (reference_input)
KEY_LABELS = ("great", "mistake", "blunder")  # the match input keeps the rounds and moments with these labels
# Columns of the match stats in the input (a few of each Mechanics view).
STAT_KEYS = ("rounds", "kpr", "adr", "kast_pct", "hs_kill_pct", "open_won", "open_att", "xh_med_deg", "ttd_med_ms",
             "pct_acc_speed", "pct_duel_win", "acc_pct", "first_acc_pct", "head_acc_pct", "flashes_pr",
             "enemies_per_flash", "util_dmg_pr", "util_at_death", "trade_kills_pr", "traded_death_pct",
             "trade_chances", "trade_chances_won", "clutch_att", "clutch_won")


# --- Input -----------------------------------------------------------------------------------------

def clock(s: float | None) -> str:
    """Seconds since freeze end as m:ss."""
    mm, ss = divmod(int(max(s or 0, 0)), 60)
    return f"{mm}:{ss:02d}"


def _wp(p: float | None) -> int | None:
    return None if p is None else min(max(pct_step(p), 0), 100)


def _result(won: bool | None) -> str:
    return "unknown" if won is None else "won" if won else "lost"


def round_info(demo_id: str, player: str) -> dict[int, dict]:
    """Per live round of the player: side, won (None without a CT/T winner) and the team's buy."""
    rt_ = views.round_table(demo_id, player)
    d = store.demo_dir(demo_id)
    eco = pl.read_parquet(d / "economy.parquet") if (d / "economy.parquet").exists() else pl.DataFrame()
    buys = {int(r["round_num"]): r for r in winprob.team_buys(eco).iter_rows(named=True)}
    out = {}
    for r in rt_.iter_rows(named=True):
        rn, side = int(r["round_num"]), r["side"]
        won = None if r["winner"] not in (2, 3) else r["winner"] == r["team"]
        out[rn] = {"side": side, "won": won, "buy": buys.get(rn, {}).get(f"buy_{side.lower()}") or "unknown"}
    return out


def _render(items: list[dict], lang: str) -> list[str]:
    tree = rt.load_locale(lang)
    return [rt.render(i, lang, tree) for i in items]


def _moment(row: dict, lang: str, preaim: dict[str, dict]) -> tuple[dict, list[str]]:
    """One moment as input: (known part, hindsight lines)."""
    items = rt.moment_items(row, preaim)
    known = [i for i in items if not i["hindsight"]]
    hind = [i for i in items if i["hindsight"]]
    return ({
        "idx": int(row["moment_idx"]), "time": clock(row["clock_s"]), "type": row["type"],
        "label": row["label"] if row["evaluated"] else None,
        "text": _render(known, lang),
    }, _render(hind, lang))


def _steps(bar: pl.DataFrame, rn: int, side: str) -> list[dict]:
    return [{"time": clock(s["clock_s"]), "event": s["event"], "wp_pct": _wp(s["wp"]),
             "alive_own": s["alive_own"], "alive_enemy": s["alive_enemy"]}
            for s in review.round_steps(bar, rn, side)]


def _path(steps: list[dict]) -> list[int]:
    """The eval bar of a round as its levels in order, repeats of the same level dropped."""
    out: list[int] = []
    for s in steps:
        if s["wp_pct"] is not None and (not out or out[-1] != s["wp_pct"]):
            out.append(s["wp_pct"])
    return out


def _round(rn: int, info: dict, rows: list[dict], bar: pl.DataFrame, lang: str, preaim: dict[str, dict], *,
           full: bool, card: bool = True) -> tuple[dict, list[dict]]:
    """A round as input (full: every eval step and grenade moment; card: the round card lines) and its
    hindsight entries."""
    side = info["side"]
    card_items = rt.round_items(round_num=rn, side=side, buy=info["buy"], won=info["won"], moments=rows)
    card_items = [i for i in card_items if i["key"] != "round.header"]  # side, buy and result are fields below
    steps = _steps(bar, rn, side)
    out = {"round": rn, "side": side, "result": _result(info["won"]), "buy": info["buy"]}
    if full:
        out["eval_steps"] = steps
    else:
        out["wp_path"] = _path(steps)
    if card:
        out["card"] = _render(card_items, lang)
    ms, hind = [], []
    for row in sorted(rows, key=lambda r: r["moment_idx"]):
        if row["type"] == "grenade" and not full:
            continue
        m, h = _moment(row, lang, preaim)
        ms.append(m)
        if h:
            hind.append({"round": rn, "moment_idx": m["idx"], "text": h})
    out["moments"] = ms
    return out, hind


def reference_input(demo_id: str, player: str) -> list[dict] | None:
    """The G5 references of a match in the input's shape (module docstring, REFERENCES); None for the
    reference player or when they cannot be built (the input then says null, it never fails)."""
    from road_to_donk import references_match

    if player == config.REF_PLAYER:
        return None
    try:
        doc = references_match.load_references(demo_id, player)
    except Exception:  # noqa: BLE001  (no reference demos, a broken cache)
        return None
    return [{"round": int(c["round"]), "tick": int(c["death_tick"]), "items": c["items"]} for c in doc["cases"]]


def _preaim(demo_id: str, player: str) -> dict[str, dict]:
    from road_to_donk import preaim

    return preaim.by_engagement(demo_id, player)


def _references(refs: list[dict] | None, rows: list[dict], lang: str) -> tuple[list[dict] | None, list[dict]]:
    """The G5 part (module docstring, REFERENCES): (references part, hindsight entries)."""
    if refs is None:
        return None, []
    death_idx = {(int(r["round_num"]), int(r["tick"])): int(r["moment_idx"]) for r in rows if r["type"] == "death"}
    out, hind = [], []
    for ref in refs:
        rn, tick = int(ref["round"]), int(ref["tick"])
        idx = death_idx.get((rn, tick))
        known = [i for i in ref["items"] if not i["hindsight"]]
        h = [i for i in ref["items"] if i["hindsight"]]
        out.append({"round": rn, "moment_idx": idx, "text": _render(known, lang)})
        if h:
            hind.append({"round": rn, "moment_idx": idx, "source": "reference", "text": _render(h, lang)})
    return out, hind


def _death_summary(demo_id: str, player: str) -> dict:
    ds = views.match_summary(demo_id, player)["death_summary"]
    total = ds["wp_lost_total"]
    return {
        "rounds_lost_through_deaths": None if total is None else round(total, 2),
        "deaths_with_win_probability": ds["deaths_with_wp"],
        "costliest": [{"round": d["round"], "time": d["time"], "wp_before_pct": _wp(d["wp_before"]),
                       "wp_after_pct": _wp(d["wp_after"]), "lost_pp": _wp(d["wp_before"]) - _wp(d["wp_after"])}
                      for d in ds["costliest"]],
    }


def _stats(demo_id: str, player: str) -> dict:
    """Phase 9 match stats (STAT_KEYS) of this match, the player's other matches and the donk row the
    Mechanics tables compare with; {} when they cannot be built."""
    from road_to_donk import match_stats

    try:
        s = match_stats.match_stats(demo_id, player)
    except Exception:  # noqa: BLE001  (a missing table: the review goes without stats)
        return {}
    rows = {r["row"]: r for r in s["rows"]}
    out = {name: {k: rows[key][k] for k in STAT_KEYS}
           for key, name in (("this_match", "this_match"), ("other_matches", "you_usually"), (s["compare_row"], "donk"))
           if key in rows}
    if "donk" in out:
        out["donk_is"] = "donk FACEIT on this map" if s["compare_row"] == "donk_faceit_map" else "donk FACEIT, all maps"
    return out


def _death_part(demo_id: str, player: str) -> tuple[list[dict], list[dict]]:
    """(death tags: share this match / usually / donk FACEIT, the player's deaths for the rewatch picks)."""
    s = views.match_summary(demo_id, player, review=True, references="skip")
    tags = [{"tag": t["tag"], "this_match": f"{t['n_this']}/{t['deaths_this']}", "pct_this": t["pct_this"],
             "pct_usually": t["pct_other_matches"], "pct_donk": t["pct_donk_faceit"]} for t in s["death_tags"]]
    deaths = []
    for d in sorted(s["death_list"], key=lambda d: d["cost_rank"]):
        b, a = _wp(d.get("wp_before")), _wp(d.get("wp_after"))
        deaths.append({"round": d["round"], "time": d["time"], "tick": d["goto_tick"], "label": d.get("label"),
                       "tags": [t for t in d["tags"] if t != "not_traded"],
                       "lost_pp": None if b is None or a is None else b - a})
    return tags, deaths


def _match_header(demo_id: str, player: str) -> dict:
    m = views.match_table(player).filter(pl.col("demo_id") == demo_id).row(0, named=True)
    return {"map": m["map"], "source": m["source"], "result": m["result"], "rounds_won": m["rounds_won"],
            "rounds_lost": m["rounds_lost"], "kills": m["kills"], "deaths": m["deaths"]}


def _thresholds() -> dict:
    return {"blunder_lost_pp": rt.pp(MOMENT_BLUNDER_WP_LOST), "mistake_lost_pp": rt.pp(MOMENT_MISTAKE_WP_LOST),
            "great_added_pp": rt.pp(MOMENT_GREAT_WP_ADDED), "wp_step_pct": config.WP_DISPLAY_STEP}


def _labels(rows: list[dict]) -> dict[str, int]:
    out = dict.fromkeys(moments.LABELS, 0)
    for r in rows:
        if r["evaluated"]:
            out[r["label"]] += 1
    return out


def _load(demo_id: str, player: str) -> tuple[dict[int, dict], list[dict], pl.DataFrame]:
    info = round_info(demo_id, player)
    rows = moments.load_moments(demo_id, player).to_dicts()
    return info, rows, winprob.eval_bar(demo_id)


def match_input(demo_id: str, player: str = "jkowi", lang: str = "en", references: list[dict] | None | str = AUTO) -> dict:
    """Input of the match summary (module docstring, INPUT)."""
    info, rows, bar = _load(demo_id, player)
    pa = _preaim(demo_id, player)
    if references == AUTO:
        references = reference_input(demo_id, player)
    key = [x for x in rows if x["evaluated"] and x["label"] in KEY_LABELS and x["type"] != "grenade"]
    rounds, hind = [], []
    for rn in sorted({x["round_num"] for x in key} & set(info)):
        r, h = _round(rn, info[rn], [x for x in key if x["round_num"] == rn], bar, lang, pa, full=False, card=False)
        rounds.append(r)
        hind += h
    avoidable = {(int(x["round_num"]), int(x["tick"])) for x in rows
                 if x["type"] == "death" and x["evaluated"] and x["label"] in AVOIDABLE_LABELS}
    if references is not None:
        references = [x for x in references if (int(x["round"]), int(x["tick"])) in avoidable]
    refs, ref_hind = _references(references, rows, lang)
    tags, deaths = _death_part(demo_id, player)
    return {
        "version": AI_INPUT_VERSION, "kind": "match", "lang": lang,
        "match": _match_header(demo_id, player),
        "thresholds": _thresholds(),
        "death_summary": _death_summary(demo_id, player),
        "labels": _labels(rows),
        "stats": _stats(demo_id, player),
        "death_tags": tags,
        "deaths": deaths,
        "rounds": rounds,
        "hindsight": hind + ref_hind,
        "references": refs,
    }


def round_input(demo_id: str, round_num: int, player: str = "jkowi", lang: str = "en",
                references: list[dict] | None | str = AUTO) -> dict:
    """Input of "explain this round" (module docstring, INPUT); every eval step and moment of the round."""
    info, rows, bar = _load(demo_id, player)
    if round_num not in info:
        raise ValueError(f"round {round_num} is not a round of {demo_id}")
    if references == AUTO:
        references = reference_input(demo_id, player)
    mine = [x for x in rows if x["round_num"] == round_num]
    r, hind = _round(round_num, info[round_num], mine, bar, lang, _preaim(demo_id, player), full=True)
    refs, ref_hind = _references([x for x in references if int(x["round"]) == round_num] if references else references,
                                 mine, lang)
    return {
        "version": AI_INPUT_VERSION, "kind": "round", "lang": lang,
        "match": _match_header(demo_id, player) | {"rounds_total": len(info)},
        "thresholds": _thresholds(),
        "round": r,
        "hindsight": hind + ref_hind,
        "references": refs,
    }


def input_json(inp: dict) -> str:
    # compact; allow_nan=False: NaN is not valid JSON and must never reach the model
    return json.dumps(inp, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def input_hash(inp: dict) -> str:
    return hashlib.sha256(input_json(inp).encode("utf-8")).hexdigest()[:16]


# --- Output schemas ----------------------------------------------------------------------------------

class AiPoint(BaseModel):
    kind: Literal["fix", "keep"] = Field(description="fix: a mistake to work on; keep: something that worked")
    title: str = Field(description=f"at most {AI_MAX_CHARS['title']} characters")
    detail: str = Field(description=f"why, quoting numbers from the input; at most {AI_MAX_CHARS['detail']} characters")
    rounds: list[int] = Field(description="rounds where it shows; empty for a point from the stats only")


class AiDrill(BaseModel):
    name: str
    how: str = Field(description=f"what to do; may hold minutes or repetitions; at most {AI_MAX_CHARS['how']} characters")
    for_point: int = Field(description="the number of the point it trains (1 to 3)")


class AiRewatch(BaseModel):
    round: int
    tick: int = Field(description="the death's tick, copied from `deaths`")
    look_for: str = Field(description=f"what to look at in the replay; at most {AI_MAX_CHARS['look_for']} characters")


class MatchReview(BaseModel):
    verdict: str = Field(description=f"the match in 1 or 2 sentences; at most {AI_MAX_CHARS['verdict']} characters")
    points: list[AiPoint] = Field(description="exactly 3 points, the most important first; at least one fix")
    drills: list[AiDrill] = Field(description="1 or 2 drills")
    rewatch: list[AiRewatch] = Field(description="2 or 3 deaths to rewatch, from `deaths`")
    hindsight: list[str] = Field(description="0 to 2 observations from the hindsight part only")


class MomentNote(BaseModel):
    idx: int
    explanation: str


class RoundExplanation(BaseModel):
    summary: str = Field(description="what happened in the round for the player, at most 2 sentences")
    moments: list[MomentNote] = Field(description="a note per important moment, by idx")
    takeaway: str = Field(description="one thing to keep or change next time")
    hindsight: list[str] = Field(description="observations from the hindsight part only; may be empty")


SCHEMAS: dict[str, type[BaseModel]] = {"match": MatchReview, "round": RoundExplanation}


# --- Number and reference check ------------------------------------------------------------------------

_NUM = re.compile(r"\d+(?:[.,]\d+)*")
_GROUPED = re.compile(r"[1-9]\d{0,2}(?:[.,]\d{3})+")


def _readings(token: str) -> set[float]:
    """The values a number token can mean: digits alone; one separator as a decimal point; groups of
    three digits as thousands separators ("1,250" -> 1.25 and 1250)."""
    out = set()
    parts = re.split(r"[.,]", token)
    if len(parts) == 1:
        out.add(float(token))
    elif len(parts) == 2:
        out.add(float(f"{parts[0]}.{parts[1]}"))
    if _GROUPED.fullmatch(token):
        out.add(float("".join(parts)))
    return out


def numbers(text: str) -> set[float]:
    """Every value any number in the text can mean."""
    out: set[float] = set()
    for tok in _NUM.findall(text):
        out |= _readings(tok)
    return out


def bad_numbers(text: str, allowed: set[float]) -> list[str]:
    """Number tokens of the text with no reading in `allowed`."""
    return sorted({tok for tok in _NUM.findall(text) if not _readings(tok) & allowed})


def _allowed(inp: dict) -> tuple[set[float], set[float]]:
    """(numbers outside the hindsight part, all numbers) of an input."""
    known = numbers(input_json({k: v for k, v in inp.items() if k != "hindsight"}))
    return known, known | numbers(input_json({"hindsight": inp.get("hindsight")}))


def _number_problems(texts: list[tuple[str, str]], hind: list[str], inp: dict) -> list[str]:
    known, every = _allowed(inp)
    problems = []
    for where, text in texts:
        if bad := bad_numbers(text, known):
            only_hind = [t for t in bad if _readings(t) & every]
            other = [t for t in bad if t not in only_hind]
            if other:
                problems.append(f"{where}: numbers not in the input: {', '.join(other)}")
            if only_hind:
                problems.append(f"{where}: numbers {', '.join(only_hind)} come from the hindsight part; "
                                "use them only in the `hindsight` field")
    for i, text in enumerate(hind):
        if bad := bad_numbers(text, every):
            problems.append(f"hindsight {i + 1}: numbers not in the input: {', '.join(bad)}")
    return problems


def max_chars(key: str, lang: str = "en") -> int:
    """The length limit of one text in `lang`: config.AI_MAX_CHARS, longer for Indonesian (AI_LANG_LENGTH)."""
    return round(AI_MAX_CHARS[key] * AI_LANG_LENGTH.get(lang, 1.0))


def _length_problems(texts: list[tuple[str, str, str]], lang: str) -> list[str]:
    """(where, limit key, text) longer than its limit in `lang`."""
    return [f"{where}: {len(text)} characters, at most {max_chars(key, lang)}"
            for where, key, text in texts if len(text) > max_chars(key, lang)]


_DEMO = re.compile(r"\bdemo", re.IGNORECASE)  # same word in English and Indonesian
_KEY = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")


def _key_problems(texts: list[tuple[str, str]]) -> list[str]:
    """Texts that name a JSON key (snake_case: seen_from_edge, pct_acc_speed) instead of plain words."""
    return [f"{where}: write {', '.join(sorted(set(keys)))} in plain words, not as a key"
            for where, text in texts if (keys := _KEY.findall(text))]


def check_review(r: MatchReview, inp: dict) -> list[str]:
    """Problems of a match review (empty = passed); see NUMBER RULE in the module docstring."""
    problems = []
    m = inp["match"]
    total = m["rounds_won"] + m["rounds_lost"]
    deaths = {(d["round"], d["tick"]) for d in inp.get("deaths", [])}
    if len(r.points) != 3:
        problems.append(f"write exactly 3 points, there are {len(r.points)}")
    if r.points and not any(p.kind == "fix" for p in r.points):
        problems.append("at least one point must be a fix")
    for p in r.points:
        if bad := [n for n in p.rounds if not 1 <= n <= total]:
            problems.append(f"point '{p.title}': rounds {bad} are not rounds of the match (1 to {total})")
    if not 1 <= len(r.drills) <= 2:
        problems.append(f"write 1 or 2 drills, there are {len(r.drills)}")
    for d in r.drills:
        if not 1 <= d.for_point <= len(r.points):
            problems.append(f"drill '{d.name}': for_point {d.for_point} is not a point number")
        if _DEMO.search(f"{d.name} {d.how}"):
            problems.append(f"drill '{d.name}': a drill is played in the game, not a demo to watch "
                            "(deaths to watch go in `rewatch`)")
    want = min(2, len(deaths))
    if not want <= len(r.rewatch) <= min(3, len(deaths)):
        problems.append(f"pick {want} to {min(3, len(deaths))} deaths to rewatch, there are {len(r.rewatch)}")
    for w in r.rewatch:
        if (w.round, w.tick) not in deaths:
            problems.append(f"rewatch round {w.round} tick {w.tick} is not a death in `deaths` (copy round and tick)")
    if len({(w.round, w.tick) for w in r.rewatch}) != len(r.rewatch):
        problems.append("rewatch: a death appears twice")
    if len(r.hindsight) > 2:
        problems.append(f"write 0 to 2 hindsight lines, there are {len(r.hindsight)}")
    lengths = [("verdict", "verdict", r.verdict)]
    lengths += [(f"point '{p.title}' title", "title", p.title) for p in r.points]
    lengths += [(f"point '{p.title}' detail", "detail", p.detail) for p in r.points]
    lengths += [(f"drill '{d.name}'", "how", d.how) for d in r.drills]
    lengths += [(f"rewatch round {w.round}", "look_for", w.look_for) for w in r.rewatch]
    lengths += [(f"hindsight {i + 1}", "hindsight", h) for i, h in enumerate(r.hindsight)]
    texts = [("verdict", r.verdict)]
    texts += [(f"point '{p.title}'", f"{p.title} {p.detail}") for p in r.points]
    texts += [(f"drill '{d.name}'", d.name) for d in r.drills]  # `how` may hold minutes and repetitions
    texts += [(f"rewatch round {w.round}", w.look_for) for w in r.rewatch]
    words = texts + [(f"drill '{d.name}' how", d.how) for d in r.drills]
    words += [(f"hindsight {i + 1}", h) for i, h in enumerate(r.hindsight)]
    return problems + _length_problems(lengths, inp.get("lang", "en")) + _key_problems(words) \
        + _number_problems(texts, r.hindsight, inp)


def check_round(r: RoundExplanation, inp: dict) -> list[str]:
    """Problems of a round explanation (empty = passed); see NUMBER RULE in the module docstring."""
    problems = []
    idx = {m["idx"] for m in inp["round"]["moments"]}
    if bad := sorted({m.idx for m in r.moments if m.idx not in idx}):
        problems.append(f"moments {bad} are not moments of this round (idx: {sorted(idx)})")
    if len({m.idx for m in r.moments}) != len(r.moments):
        problems.append("one note per moment: an idx appears twice")
    lengths = [("summary", "round_summary", r.summary), ("takeaway", "takeaway", r.takeaway)]
    lengths += [(f"moment {m.idx}", "note", m.explanation) for m in r.moments]
    lengths += [(f"hindsight {i + 1}", "hindsight", h) for i, h in enumerate(r.hindsight)]
    texts = [("summary", r.summary), ("takeaway", r.takeaway)]
    texts += [(f"moment {m.idx}", m.explanation) for m in r.moments]
    words = texts + [(f"hindsight {i + 1}", h) for i, h in enumerate(r.hindsight)]
    return problems + _length_problems(lengths, inp.get("lang", "en")) + _key_problems(words) \
        + _number_problems(texts, r.hindsight, inp)


CHECKS = {"match": check_review, "round": check_round}


# --- Prompts ---------------------------------------------------------------------------------------------

DEFINITIONS = """You are a CS2 coach for jkowi, a low-level FACEIT player who is chasing level 10 and compares \
their play with donk (Team Spirit). You receive the Game Review of one match, or of one round, as JSON. \
Every number and every text line in the JSON was computed by code from the demo; your job is to explain it \
so the player knows what to keep and what to change.

THE INPUT
- `match`: map, source (faceit or pro), result from the player's side (win, loss, draw), score, kills, deaths.
- `thresholds`: the label thresholds in percentage points of win probability, and the step win probability \
is rounded to.
- Win probability = the chance that the player's team wins the round, from an empirical table of all demos \
(alive players on each side, time, bomb, team buy). Shown as a whole percent rounded to `wp_step_pct`; \
`*_pp` are percentage points.
- `death_summary` (match): rounds_lost_through_deaths = the sum of win probability lost at the player's \
deaths (1.0 = one whole round); the costliest deaths with win probability before and after.
- `labels` (match): how many of the player's judged moments got each label.
- `stats` (match): this match (`this_match`), the player's other matches pooled (`you_usually`) and donk \
(`donk`, which one in `donk_is`): kills per round (kpr), damage per round (adr), KAST %, headshot kill %, \
opening duels won/taken, crosshair placement in degrees (lower is better), time to damage in ms (a server \
estimate, not reaction time), counter-strafe % (first shots at an accurate speed), duels won %, accuracy %, \
first-bullet accuracy %, head accuracy %, flashes per round, enemies flashed per flash, utility damage per \
round, grenades unused at death per death, trade kills per round, % of the player's deaths traded, trade \
chances won/taken, clutches won/played.
- `death_tags` (match): share of the player's deaths per cause, this match vs usually vs donk. Causes: \
lost_first_sight (saw the killer first, still lost), moving_shot (last shot fired while moving), \
seen_from_edge (killer unseen or first seen at the screen edge), crossfire (2+ enemies saw the player in the \
last second), flashed, not_traded (depends mostly on teammates: never the player's mistake).
- `deaths` (match): every death of the player, costliest first: round, time, tick (5 s before the death, \
for the replay), label, causes, win probability points lost.
- `rounds` (match) or `round` (one round): side (CT or T), result (won, lost, unknown), buy (the team's \
buy: eco, force, full, unknown), the eval bar (`wp_path`: the levels in order; `eval_steps`: every state \
point with time since freeze end, event, level and players alive on each team), `card` (lines of the round \
card) and `moments`.
- A moment: idx (its id in the round), time (m:ss since freeze end), type (kill, death, duel = a fight \
nobody died in, plant, grenade, no_contact = a round without any contact), label (null when the moment \
cannot be judged) and `text`: what happened, the verdict, the reasons for the label and other facts, as \
the app shows them.
- Labels: blunder = a death (or team kill) with an avoidable cause that cost at least `blunder_lost_pp`; \
mistake = the same costing at least `mistake_lost_pp`; inaccuracy = an execution error or avoidable cause \
that cost little (or the fight was won anyway); neutral = a loss without a clear error; great = a clean \
play that added at least `great_added_pp`; good = everything else.
- Avoidable causes and errors: shooting while moving, the enemy appearing at the edge of the screen, a slow \
first shot, losing a duel against an enemy the player saw first, dying in a crossfire.
- `hindsight`: facts the player could NOT know at that moment (enemies not on the radar, crossfire angles \
not seen yet, where the killer was). They explain an outcome; they are not something the player should \
have reacted to.
- `references`: what donk and other pros did in similar situations, when available (null otherwise). A \
reference says what usually worked, never the one correct answer; pros also have voice comms that are \
not in the demo.

RULES (most important first)
- Every number you write must appear exactly in the input JSON. Do not compute new numbers: no \
differences, sums, ratios or percentages of your own. Compare in words while quoting the numbers as they \
are in the input. Do not convert win probability to decimals.
- Facts from `hindsight` go only into your `hindsight` field. The page already labels that field: do not add \
a "(hindsight)" tag to its lines. Every other field may \
only use what the player could know at that moment, plus the outcome.
- Do not name other players. Say "you" for the player, "the enemy", "a teammate"; donk by name only when \
a reference names donk.
- Do not infer causes beyond the text lines: a moment without reasons has no known error, so do not guess \
one. Do not make up positions, callouts or utility that are not in the input.
- Refer to rounds by their number and to moments by their time; the idx is only for the structured fields.
- Write causes, labels and stats in plain words, never as JSON keys: "enemies seen at the edge of your \
screen", not "seen_from_edge"; "counter-strafe", not "pct_acc_speed".
- Style: casual, direct, address the player as "you". CS2 terms (peek, trade, crossfire, counter-strafe, \
prefire, eco, force buy) as usual."""

TASK = {
    "match": f"""TASK: a SHORT review of the match. The player reads it right after playing: only what matters, \
no filler, no repeating the same fact twice.
- `verdict`: 1 or 2 sentences: how the match went for the player and the main reason \
(at most {AI_MAX_CHARS['verdict']} characters).
- `points`: exactly 3, the most important first. `fix` = a mistake that repeats (several moments or deaths \
with the same cause, a stat clearly worse than usual or than donk); `keep` = something that worked. At least \
one fix. A cause that is just as common for donk is not a priority. `title` at most {AI_MAX_CHARS['title']} \
characters; `detail` at most {AI_MAX_CHARS['detail']} characters with the one or two numbers that prove it; \
`rounds` where it shows.
- `drills`: 1 or 2 concrete drills the player plays alone in the game (workshop maps for aim, prefire or \
counter-strafe, deathmatch), each for one point (`for_point` = 1, 2 or 3); \
`how` at most {AI_MAX_CHARS['how']} characters. Deathmatch has no teammates: no team play there.
- `rewatch`: 2 or 3 deaths from `deaths` worth watching again (costly, avoidable, or examples of a point): \
copy `round` and `tick` exactly; `look_for` at most {AI_MAX_CHARS['look_for']} characters.
- `hindsight`: 0 to 2 lines, only from the `hindsight` part, each at most {AI_MAX_CHARS['hindsight']} \
characters.""",
    "round": f"""TASK: explain this one round, SHORT.
- `summary`: at most 2 sentences ({AI_MAX_CHARS['round_summary']} characters): what happened for the player \
and how the win probability moved.
- `moments`: one sentence each ({AI_MAX_CHARS['note']} characters) for the important moments only (labelled \
ones first; skip grenades unless they matter), `idx` from the input: why it got its label and what to look \
at in the replay.
- `takeaway`: one sentence ({AI_MAX_CHARS['takeaway']} characters): one thing to keep or change next time.
- `hindsight`: 0 to 2 lines, only from the `hindsight` part.""",
}

LANGUAGE = {
    "en": "LANGUAGE: write everything in English.",
    "id": "LANGUAGE: write everything in Indonesian (Bahasa Indonesia santai yang wajar, sapa dengan \"kamu\"). "
          "The input lines are already in Indonesian. CS2 terms may stay in English. "
          "Indonesian needs more letters, so every character limit above is 15% higher in this answer: "
          + ", ".join(f"{k} {max_chars(k, 'id')}" for k in AI_MAX_CHARS) + ".",
}

_USER_TEXT = {
    "en": ("Game Review (JSON):\n", "\n\nThe previous answer was rejected because:\n- ",
           "\nWrite it again and fix all of the problems above."),
    "id": ("Game Review (JSON):\n", "\n\nJawaban sebelumnya ditolak karena:\n- ",
           "\nTulis ulang dan perbaiki semua masalah di atas."),
}


def system_blocks(kind: Kind, lang: str) -> list[dict]:
    """The system prompt: fixed definitions (cached), the task, the language."""
    return [
        {"type": "text", "text": DEFINITIONS, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": TASK[kind]},
        {"type": "text", "text": LANGUAGE[lang]},
    ]


def user_content(inp_json: str, lang: str, feedback: list[str] | None = None) -> str:
    head, rejected, retry = _USER_TEXT[lang]
    content = f"{head}{inp_json}"
    if feedback:
        content += rejected + "\n- ".join(feedback) + retry
    return content


# --- Cost estimate (no API call) -------------------------------------------------------------------------

def estimate(kind: Kind, inp: dict, model: str, *, batch: bool = False) -> dict:
    """Rough cost of one call: input tokens ~ characters / AI_CHARS_PER_TOKEN, output tokens from
    AI_EST_OUTPUT_TOKENS (thinking included), first call (the definitions written to the cache)."""
    lang = inp.get("lang", "en")
    defs = math.ceil(len(DEFINITIONS) / AI_CHARS_PER_TOKEN)
    rest = math.ceil((len(TASK[kind]) + len(LANGUAGE[lang]) + len(user_content(input_json(inp), lang)))
                     / AI_CHARS_PER_TOKEN)
    out = AI_EST_OUTPUT_TOKENS[kind]
    p_in, p_out, p_write, _ = AI_PRICES[model]
    usd = (defs * p_write + rest * p_in + out * p_out) / 1e6
    if batch:
        usd *= AI_BATCH_DISCOUNT
    return {"input_tokens": defs + rest, "output_tokens": out, "usd": round(usd, 4), "method": "chars"}


# --- Calls ---------------------------------------------------------------------------------------------

def _client():
    return coach._client()  # the same key (LLM_API_KEY in .env) and error as the AI coach


def has_key() -> bool:
    return coach.has_key()


def _usage(resp) -> dict:
    u = resp.usage
    return {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
            "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", None) or 0,
            "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", None) or 0}


def ask(client, kind: Kind, inp_json: str, lang: str, model: str, effort: str, feedback: list[str] | None = None):
    """One structured-output call; raises on a refusal, a cut-off answer or an answer off the schema."""
    kw = dict(model=model, max_tokens=MAX_TOKENS, system=system_blocks(kind, lang), output_config={"effort": effort},
              messages=[{"role": "user", "content": user_content(inp_json, lang, feedback)}],
              output_format=SCHEMAS[kind])
    if model in COACH_FALLBACK_MODELS:
        # on a refusal the server retries the request on a fallback model chosen by Anthropic
        resp = client.beta.messages.parse(**kw, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    else:
        resp = client.messages.parse(**kw)
    if resp.stop_reason == "refusal":
        cat = resp.stop_details.category if resp.stop_details else None
        raise RuntimeError(f"the model refused (category {cat}, request {resp._request_id})")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError(f"the answer was cut off at max_tokens (request {resp._request_id})")
    if resp.parsed_output is None:
        raise RuntimeError(f"the answer does not match the schema (request {resp._request_id})")
    return resp


def cache_path(demo_id: str, kind: Kind, model: str, lang: str, round_num: int | None = None) -> Path:
    if lang not in LANGS:
        raise ValueError(f"unknown review language {lang!r}")
    name = "summary" if kind == "match" else f"round{int(round_num):02d}"
    return config.AI_DIR / demo_id / f"{name}.{model}.{lang}.v{AI_INPUT_VERSION}.json"


def load_cached(demo_id: str, kind: Kind, model: str, lang: str, round_num: int | None = None) -> dict | None:
    p = cache_path(demo_id, kind, model, lang, round_num)
    return json.loads(p.read_text(encoding="utf-8")) | {"cached": True} if p.exists() else None


def is_stale(out: dict, inp: dict | None = None) -> bool:
    """Made with an older prompt version, or (given the current input) from a different input."""
    return out["prompt_version"] < AI_PROMPT_VERSION or (inp is not None and out["input_hash"] != input_hash(inp))


def _record(kind: Kind, inp: dict, demo_id: str, player: str, model: str, effort: str, lang: str,
            parsed: BaseModel, problems: list[str], attempts: list[dict], via: str) -> dict:
    return {
        "kind": kind, "demo_id": demo_id, "player": player, "round": inp["round"]["round"] if kind == "round" else None,
        "model": model, "effort": effort, "lang": lang, "via": via,
        "input_version": AI_INPUT_VERSION, "prompt_version": AI_PROMPT_VERSION, "input_hash": input_hash(inp),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "passed": not problems, "problems": problems, "attempts": attempts,
        "result": parsed.model_dump(), "input": inp,
    }


def _save(path: Path, out: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def generate(kind: Kind, inp: dict, demo_id: str, *, player: str = "jkowi", model: str, effort: str = AI_EFFORT,
             force: bool = False, client=None) -> dict:
    """The result for an input: from the cache, or by Claude (paid) with the check and one retry."""
    lang = inp["lang"]
    rn = inp["round"]["round"] if kind == "round" else None
    path = cache_path(demo_id, kind, model, lang, rn)
    if not force and (cached := load_cached(demo_id, kind, model, lang, rn)):
        return cached
    client = client or _client()
    inp_json = input_json(inp)
    attempts, feedback, parsed = [], [], None
    for _ in range(MAX_ATTEMPTS):
        resp = ask(client, kind, inp_json, lang, model, effort, feedback)
        parsed = resp.parsed_output
        feedback = CHECKS[kind](parsed, inp)
        attempts.append({"request_id": resp._request_id, "served_by": resp.model, "problems": feedback, **_usage(resp)})
        if not feedback:
            break
    out = _record(kind, inp, demo_id, player, model, effort, lang, parsed, feedback, attempts, "direct")
    _save(path, out)  # a result that fails the check is still saved (paid for), with passed=false
    return out | {"cached": False}


def summarize(demo_id: str, player: str = "jkowi", *, lang: str = "en", model: str, effort: str = AI_EFFORT,
              force: bool = False, references: list[dict] | None | str = AUTO, client=None) -> dict:
    inp = match_input(demo_id, player, lang, references)
    return generate("match", inp, demo_id, player=player, model=model, effort=effort, force=force, client=client)


def explain_round(demo_id: str, round_num: int, player: str = "jkowi", *, lang: str = "en", model: str,
                  effort: str = AI_EFFORT, force: bool = False, references: list[dict] | None | str = AUTO,
                  client=None) -> dict:
    inp = round_input(demo_id, round_num, player, lang, references)
    return generate("round", inp, demo_id, player=player, model=model, effort=effort, force=force, client=client)


# --- Message Batches API (match summaries, CLI) ------------------------------------------------------------

def batch_dir() -> Path:
    return config.AI_DIR / "batches"


def custom_id(demo_id: str, lang: str) -> str:
    """Batch request id: letters, digits, - and _ only (API rule)."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", f"summary-{demo_id}-{lang}")[:64]


def batch_request(cid: str, inp: dict, model: str, effort: str, feedback: list[str] | None = None) -> dict:
    """One Message Batches request: the same prompt as a direct call, the schema as a raw JSON schema
    (batch requests take params, not the SDK's parse helper) and no server-side fallback."""
    import anthropic

    return {"custom_id": cid, "params": {
        "model": model, "max_tokens": MAX_TOKENS, "system": system_blocks("match", inp["lang"]),
        "messages": [{"role": "user", "content": user_content(input_json(inp), inp["lang"], feedback)}],
        "output_config": {"effort": effort,
                          "format": {"type": "json_schema", "schema": anthropic.transform_schema(MatchReview)}},
    }}


def submit_batch(jobs: list[dict], model: str, effort: str = AI_EFFORT, client=None) -> str:
    """Submit match summaries as one batch. jobs: {"demo_id", "player", "input", "attempts", "feedback"}
    (attempts/feedback empty on a first try). Stores the batch record and returns its id."""
    client = client or _client()
    reqs = {custom_id(j["demo_id"], j["input"]["lang"]): j for j in jobs}
    batch = client.messages.batches.create(
        requests=[batch_request(cid, j["input"], model, effort, j.get("feedback")) for cid, j in reqs.items()])
    rec = {"batch_id": batch.id, "model": model, "effort": effort,
           "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "requests": {cid: {"demo_id": j["demo_id"], "player": j["player"], "input": j["input"],
                              "attempts": j.get("attempts", [])} for cid, j in reqs.items()}}
    _save(batch_dir() / f"{batch.id}.json", rec)
    return batch.id


def pending_batches() -> list[str]:
    d = batch_dir()
    return sorted(p.stem for p in d.glob("*.json")) if d.exists() else []


def collect_batch(batch_id: str, client=None) -> dict:
    """Results of an ended batch: each checked like a direct call and cached; failures get one retry in a
    new batch. Returns {"status", "saved": [paths], "retry_batch": id or None, "errors": [...]}.
    The batch record is removed once collected."""
    client = client or _client()
    rec_path = batch_dir() / f"{batch_id}.json"
    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    b = client.messages.batches.retrieve(batch_id)
    if b.processing_status != "ended":
        return {"status": b.processing_status, "saved": [], "retry_batch": None, "errors": []}
    saved, retry, errors = [], [], []
    for res in client.messages.batches.results(batch_id):
        req = rec["requests"].get(res.custom_id)
        if req is None:
            continue
        if res.result.type != "succeeded":
            errors.append(f"{res.custom_id}: {res.result.type}")
            continue
        msg = res.result.message
        text = next((c.text for c in msg.content if c.type == "text"), "")
        try:
            parsed = MatchReview.model_validate_json(text)
        except ValueError as e:
            errors.append(f"{res.custom_id}: answer does not match the schema ({e.__class__.__name__})")
            continue
        inp = req["input"]
        problems = check_review(parsed, inp)
        attempts = req["attempts"] + [{"request_id": getattr(msg, "id", None), "served_by": msg.model,
                                       "problems": problems, "batch_id": batch_id, **_usage(msg)}]
        if problems and len(attempts) < MAX_ATTEMPTS:
            retry.append({"demo_id": req["demo_id"], "player": req["player"], "input": inp,
                          "attempts": attempts, "feedback": problems})
            continue
        out = _record("match", inp, req["demo_id"], req["player"], rec["model"], rec["effort"], inp["lang"],
                      parsed, problems, attempts, "batch")
        path = cache_path(req["demo_id"], "match", rec["model"], inp["lang"])
        _save(path, out)
        saved.append(path)
    retry_id = submit_batch(retry, rec["model"], rec["effort"], client) if retry else None
    rec_path.unlink()
    return {"status": "ended", "saved": saved, "retry_batch": retry_id, "errors": errors}

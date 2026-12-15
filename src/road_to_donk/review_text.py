"""Review texts from templates (Phase 7 G7): data -> text items {key, params, hindsight}.

Pure functions. They never write words: they pick a stable English template key and the numbers
behind it. The words live in the frontend locale namespace `review`
(web/src/locales/review/en.json and id.json). `render` fills a template here too (Markdown sample,
later the match report and the AI input), with the same rules as web/src/review/renderReview.ts.

TEXT ITEM
  {"key": "moment.death.change", "params": {"wp_before_pct": 85, "wp_after_pct": 55},
   "hindsight": False}
  key        a leaf key of the `review` namespace; every key is in TEMPLATES with its param names.
  params     exactly the params TEMPLATES lists for the key (no more, no fewer), each a number or an
             enum value (see PARAMS). `_item` checks this on every call, so a drift fails loudly.
  hindsight  True for keys under "hindsight.": facts the player did not have at that moment (enemy
             positions off the radar, crossfire angles). The UI shows them apart from the rest.

PARAMS (the kind comes from the param name)
  *_pct      int 0..100, a percentage. Win probability levels: whole percent rounded to
             WP_DISPLAY_STEP points, halves up (death_cost.pct_step, the eval bar and the death
             summary use the same). Shares, survival rates: whole percent, halves up.
  *_pp       int, signed percentage points; rendered with a sign: "+4", "−19" (U+2212), "0".
             A change of one moment (round card) = rounded after - rounded before, so it matches
             the two levels on screen. A mean over cases (references) = the raw mean, rounded to a
             whole point, halves up.
  enum       str, one value of ENUMS[ENUM_PARAMS[name]]. Templates show it only as
             $t(enum.<group>.{{name}}), so its words are in the locale files too.
  any other  int >= 0: counts, ms, u/s, degrees, units, seconds (whole numbers, halves up).
  Numbers are rendered with the UI language's digit grouping (en 1,234; id 1.234). No floats: a
  template never shows decimals.

TEMPLATE RULES (checked by tests/test_review_text.py and web/src/review/reviewLocales.test.ts)
  - every key in TEMPLATES exists in en and id, and the locale files have no other text keys
    (besides `enum.*` words and `ui.*` labels of the frontend);
  - the {{placeholders}} of a template are exactly its params, in both languages;
  - no digit in any template: every number comes from params.

To add or change a text: add/edit the key and its params in TEMPLATES (one line), write the en and
id template, and emit it with `_item(key, **params)` below. The tests list anything missing.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable
from functools import cache
from pathlib import Path

from road_to_donk.config import (
    CHOICE_HORIZON_SECONDS, OUTCOME_HORIZON_SECONDS, PREAIM_RARE_FRAC, REF_CI, REF_HINDSIGHT_UNITS,
    REF_MIN_CASES, REF_MIN_PER_CHOICE, ROOT,
)
from road_to_donk.death_cost import pct_step
from road_to_donk.moments import LABELS, TYPES
from road_to_donk.references import CHOICES

LOCALE_DIR = ROOT / "web" / "src" / "locales" / "review"
LANGS = ("en", "id")

# --- Registry ------------------------------------------------------------------------------------

# Every key this module can emit -> its param names. Grouped as the items come out.
TEMPLATES: dict[str, tuple[str, ...]] = {
    # moment: what happened (one per moment). change / flat (same rounded level) / plain (no win probability)
    "moment.kill.change": ("wp_before_pct", "wp_after_pct"),
    "moment.kill.flat": ("wp_pct",),
    "moment.kill.plain": (),
    "moment.team_kill.change": ("wp_before_pct", "wp_after_pct"),
    "moment.team_kill.flat": ("wp_pct",),
    "moment.team_kill.plain": (),
    "moment.death.change": ("wp_before_pct", "wp_after_pct"),
    "moment.death.flat": ("wp_pct",),
    "moment.death.plain": (),
    "moment.plant.change": ("wp_before_pct", "wp_after_pct"),
    "moment.plant.flat": ("wp_pct",),
    "moment.plant.plain": (),
    "moment.duel.wp": ("wp_pct",),
    "moment.duel.plain": (),
    "moment.grenade.thrown": ("grenade",),
    "moment.no_contact.plain": (),
    # verdict: the label in words (evaluated moments only)
    "verdict.blunder": (),
    "verdict.mistake": (),
    "verdict.inaccuracy.loss": (),
    "verdict.inaccuracy.win": (),
    "verdict.inaccuracy.duel": (),
    "verdict.neutral": (),
    "verdict.great": (),
    "verdict.good": (),
    # reason: why the label (moments.py reasons)
    "reason.moving_shot.first": ("speed", "limit"),
    "reason.moving_shot.first_nolimit": ("speed",),
    "reason.moving_shot.first_plain": (),
    "reason.moving_shot.last": ("speed", "limit"),
    "reason.moving_shot.last_nolimit": ("speed",),
    "reason.moving_shot.last_plain": (),
    "reason.seen_from_edge.angle": ("dyaw",),
    "reason.seen_from_edge.plain": (),
    "reason.seen_from_edge.killer_edge": (),
    "reason.seen_from_edge.never_seen": (),
    "reason.slow_first_shot.late": ("tts_ms", "limit"),
    "reason.slow_first_shot.no_shot": ("alive_ms", "limit"),
    "reason.lost_first_sight": ("lead_ms",),
    # context: other facts of the moment (moments.py context)
    "context.saw_first.lead": ("lead_ms",),
    "context.saw_first.never_seen": (),
    "context.seen_first": ("lead_ms",),
    "context.prefire.shots": ("shots",),
    "context.prefire.plain": (),
    "context.wallbang": (),
    "context.trade_gave": (),
    "context.trade_received": (),
    "context.flashed.by": ("by",),
    "context.flashed.plain": (),
    "context.not_traded.alive": ("teammates_alive",),
    "context.not_traded.plain": (),
    "context.after_round_end": (),
    # pre-aim (G6): the enemy's direction at first sight against donk's habits from the player's cell
    "preaim.missed": ("cover_pct", "xh_err_deg"),
    "preaim.held": ("cover_pct",),
    "preaim.uncommon": ("cover_pct",),  # context only, never a fault
    # round card
    "round.header": ("round", "side", "buy", "result"),
    "round.decisive": ("type", "label", "delta_pp"),
    "round.won_but": ("n",),
    "round.won_clean": (),
    "round.lost_errors": ("n",),
    "round.lost_clean": (),
    "round.no_contact.won": (),
    "round.no_contact.lost": (),
    "round.no_contact.unknown": (),
    # reference (G5): what usually worked in similar situations
    "ref.you_did": ("choice", "wp_before_pct", "wp_after_pct", "horizon_s"),
    "ref.killer_radar.now": (),  # known to the player (team radar), so not hindsight
    "ref.killer_radar.recent": ("seconds",),
    "ref.radar.all_known": ("alive",),  # every enemy on the team radar: known to the player, not hindsight
    "ref.similar": ("n", "n_donk", "level"),
    "ref.level_l3": (),
    "ref.choice_row.other": ("choice", "share_pct", "n", "delta_pp", "survived_pct"),
    "ref.choice_row.own": ("choice", "share_pct", "n", "delta_pp", "survived_pct"),
    "ref.choice_row.other_few": ("choice", "share_pct", "n", "delta_pp", "survived_pct"),  # n < REF_MIN_PER_CHOICE
    "ref.choice_row.own_few": ("choice", "share_pct", "n", "delta_pp", "survived_pct"),
    "ref.suggest.vs_own": ("best", "diff_pp", "ci_lo_pp", "ci_hi_pp", "ci_pct"),
    "ref.suggest.vs_others": ("best", "diff_pp", "ci_lo_pp", "ci_hi_pp", "ci_pct"),
    "ref.no_clear.own_best": ("choice",),
    "ref.no_clear.overlap": ("best", "diff_pp"),
    "ref.no_clear.spread": ("min_per_choice",),
    "ref.no_clear.plain": (),
    "ref.not_enough": ("n", "min_cases"),
    "ref.avoidance.split": ("avoided_pct", "n", "window_s", "avoid_delta_pp", "avoid_survived_pct",
                           "contact_delta_pp", "contact_survived_pct"),
    "ref.avoidance.all_fought": ("n", "window_s"),
    "ref.avoidance.none_fought": ("n", "window_s", "avoid_delta_pp", "avoid_survived_pct"),
    "ref.caveat": (),
    # short reference result of one death (G9b death summary, moments panel): one line
    "ref.short.suggest_own": ("best", "diff_pp", "n", "level"),
    "ref.short.suggest_others": ("best", "diff_pp", "n", "level"),
    "ref.short.no_clear": ("n", "level"),
    "ref.short.not_enough": ("n", "min_cases"),
    # hindsight: what the player did not know at that moment (kept apart, marked)
    "hindsight.crossfire.count": ("viewers",),
    "hindsight.crossfire.plain": (),
    "hindsight.radar.unknown": ("unknown", "alive"),
    "hindsight.radar.none_known": ("alive",),
    "hindsight.unknown_near": ("near", "radius_u"),
    "hindsight.killer.last_seen": ("seconds",),
    "hindsight.killer.never": (),
}

# Enum groups: their words are under enum.<group> in the locale files.
ENUMS: dict[str, tuple[str, ...]] = {
    "label": LABELS,
    "moment": (*TYPES, "team_kill"),
    "choice": CHOICES,
    "side": ("CT", "T"),
    "buy": ("eco", "force", "full", "unknown"),
    "result": ("won", "lost", "unknown"),
    "level": ("L1", "L2", "L3"),
    "grenade": ("he", "flash", "smoke", "fire"),
    "flash_by": ("self", "team", "enemy"),
}
# Enum params -> their group. Every other param is a number.
ENUM_PARAMS: dict[str, str] = {
    "label": "label", "type": "moment", "choice": "choice", "best": "choice", "side": "side", "buy": "buy",
    "result": "result", "level": "level", "grenade": "grenade", "by": "flash_by",
}

HINDSIGHT_PREFIX = "hindsight."
# Labels a round card counts as "something to look at".
FLAGGED = ("inaccuracy", "mistake", "blunder")
# moments.py reason / context keys that the headline or the verdict already says (no line of their own).
SILENT_REASONS = {"team_kill", "no_clear_error", "high_impact"}
SILENT_CONTEXT = {"grenade", "no_contact"}


def kind(param: str) -> str:
    """'pct', 'pp', 'enum' or 'int' (module docstring, PARAMS)."""
    if param in ENUM_PARAMS:
        return "enum"
    if param.endswith("_pct"):
        return "pct"
    if param.endswith("_pp"):
        return "pp"
    return "int"


def _item(key: str, **params) -> dict:
    """One text item; raises ValueError when key or params do not match the registry."""
    if key not in TEMPLATES:
        raise ValueError(f"review text key not in TEMPLATES: {key}")
    want = set(TEMPLATES[key])
    if set(params) != want:
        raise ValueError(f"{key}: params {sorted(params)} != registry {sorted(want)}")
    for name, v in params.items():
        k = kind(name)
        if k == "enum":
            if v not in ENUMS[ENUM_PARAMS[name]]:
                raise ValueError(f"{key}: {name}={v!r} is not in enum {ENUM_PARAMS[name]}")
        elif not isinstance(v, int) or isinstance(v, bool):
            raise ValueError(f"{key}: {name}={v!r} must be an int")
        elif k == "pct" and not 0 <= v <= 100:
            raise ValueError(f"{key}: {name}={v} is not a percentage")
        elif k == "int" and v < 0:
            raise ValueError(f"{key}: {name}={v} must be >= 0")
    return {"key": key, "params": dict(params), "hindsight": key.startswith(HINDSIGHT_PREFIX)}


# --- Rounding (module docstring, PARAMS) ---------------------------------------------------------

def whole(v: float) -> int:
    """A number as a whole number, halves up."""
    return int(math.floor(float(v) + 0.5))


def pct(frac: float) -> int:
    """A fraction 0..1 as a whole percent, halves up, clipped to 0..100."""
    return min(max(whole(frac * 100), 0), 100)


def pp(frac: float) -> int:
    """A change in probability (fraction) as whole signed percentage points, halves up."""
    return whole(frac * 100)


def _wp(p: float) -> int:
    return min(max(pct_step(p), 0), 100)


# --- Moments -------------------------------------------------------------------------------------

def _params(row: dict) -> dict:
    p = row.get("params")
    if p is None:
        return {}
    return json.loads(p) if isinstance(p, str) else dict(p)


def _headline_group(row: dict) -> str:
    return "team_kill" if row["type"] == "kill" and row.get("team_kill") else row["type"]


def _wp_headline(group: str, row: dict) -> dict:
    b, a = row.get("wp_before"), row.get("wp_after")
    if b is None or a is None:
        return _item(f"moment.{group}.plain")
    if _wp(b) == _wp(a):
        return _item(f"moment.{group}.flat", wp_pct=_wp(b))
    return _item(f"moment.{group}.change", wp_before_pct=_wp(b), wp_after_pct=_wp(a))


def headline(row: dict) -> dict:
    """What happened in the moment."""
    t = row["type"]
    if t in ("kill", "death", "plant"):
        return _wp_headline(_headline_group(row), row)
    if t == "duel":
        b = row.get("wp_before")
        return _item("moment.duel.plain") if b is None else _item("moment.duel.wp", wp_pct=_wp(b))
    if t == "grenade":
        return _item("moment.grenade.thrown", grenade=row.get("grenade") or _params(row)["grenade"]["grenade"])
    if t == "no_contact":
        return _item("moment.no_contact.plain")
    raise ValueError(f"unknown moment type: {t}")


def verdict(row: dict) -> dict | None:
    """The label in words; None for moments that are not evaluated (grenade, no contact)."""
    if not row.get("evaluated"):
        return None
    label = row["label"]
    if label == "inaccuracy":
        loss = row["type"] == "death" or bool(row.get("team_kill"))
        return _item("verdict.inaccuracy." + ("loss" if loss else "duel" if row["type"] == "duel" else "win"))
    return _item(f"verdict.{label}")


def _int(v) -> int | None:
    return None if v is None else whole(v)


def reason_items(key: str, p: dict) -> list[dict]:
    """Items of one moments.py reason key (hindsight ones come back marked)."""
    if key in SILENT_REASONS:
        return []
    if key == "moving_shot":
        shot = "first" if p.get("shot") == "first" else "last"
        speed, limit = _int(p.get("speed")), _int(p.get("limit"))
        if speed is None:
            return [_item(f"reason.moving_shot.{shot}_plain")]
        if limit is None:
            return [_item(f"reason.moving_shot.{shot}_nolimit", speed=speed)]
        return [_item(f"reason.moving_shot.{shot}", speed=speed, limit=limit)]
    if key == "seen_from_edge":
        if "never_seen" in p:
            return [_item("reason.seen_from_edge." + ("never_seen" if p["never_seen"] else "killer_edge"))]
        dyaw = _int(p.get("dyaw"))
        return [_item("reason.seen_from_edge.plain") if dyaw is None else _item("reason.seen_from_edge.angle", dyaw=dyaw)]
    if key == "slow_first_shot":
        if p.get("no_shot"):
            return [_item("reason.slow_first_shot.no_shot", alive_ms=_int(p["alive_ms"]), limit=_int(p["limit"]))]
        return [_item("reason.slow_first_shot.late", tts_ms=_int(p["tts_ms"]), limit=_int(p["limit"]))]
    if key == "lost_first_sight":
        return [_item("reason.lost_first_sight", lead_ms=_int(p["lead_ms"]))]
    if key == "crossfire":
        n = p.get("viewers")
        return [_item("hindsight.crossfire.plain") if n is None else _item("hindsight.crossfire.count", viewers=int(n))]
    raise ValueError(f"no review text for reason key: {key}")


def context_items(key: str, p: dict) -> list[dict]:
    """Items of one moments.py context key."""
    if key in SILENT_CONTEXT:
        return []
    if key == "saw_first":
        if p.get("enemy_never_saw"):
            return [_item("context.saw_first.never_seen")]
        return [_item("context.saw_first.lead", lead_ms=_int(p["lead_ms"]))]
    if key == "seen_first":
        return [_item("context.seen_first", lead_ms=_int(p["lead_ms"]))]
    if key == "prefire":
        n = p.get("shots")
        return [_item("context.prefire.plain") if n is None else _item("context.prefire.shots", shots=int(n))]
    if key == "flashed":
        by = p.get("by")
        return [_item("context.flashed.plain") if by is None else _item("context.flashed.by", by=by)]
    if key == "not_traded":
        n = p.get("teammates_alive")
        return [_item("context.not_traded.plain") if n is None else _item("context.not_traded.alive", teammates_alive=int(n))]
    if key in ("wallbang", "trade_gave", "trade_received", "after_round_end"):
        return [_item(f"context.{key}")]
    raise ValueError(f"no review text for context key: {key}")


PREAIM_TYPES = ("duel", "kill", "death")


def preaim_items(p: dict | None) -> list[dict]:
    """The pre-aim line of a fight (G6, preaim.py per engagement): did the enemy come from an angle
    donk commonly holds from the player's cell, and was the crosshair there.

    p: preaim.MOMENT_KEYS of the moment's engagement (donk_cover, xh_err_deg, common_angle,
    missed_common_angle), or None. Nothing without enough donk data (no "not enough data" line).
      missed    common angle and the crosshair was off it (missed_common_angle)
      held      common angle and the crosshair was on it
      uncommon  donk_cover < PREAIM_RARE_FRAC: context only, never a fault
    Not hindsight: the enemy's direction is the one the player saw at first sight, and donk's
    habits are reference data, so these are normal lines.
    """
    cover = None if not p else p.get("donk_cover")
    if cover is None or math.isnan(cover):
        return []
    xh = p.get("xh_err_deg")
    if p.get("missed_common_angle"):
        return [_item("preaim.missed", cover_pct=pct(cover), xh_err_deg=whole(xh))]
    if p.get("common_angle"):
        return [] if xh is None else [_item("preaim.held", cover_pct=pct(cover))]
    if cover < PREAIM_RARE_FRAC:
        return [_item("preaim.uncommon", cover_pct=pct(cover))]
    return []


def moment_items(row: dict, preaim: dict[str, dict] | None = None) -> list[dict]:
    """Text items of one moments row: headline, verdict, reasons, context, pre-aim, then hindsight.

    row: a moments_<player>.parquet row as a dict (type, label, evaluated, reasons, context,
    params as JSON, wp_before, wp_after, team_kill, engagement_id). Unknown reason/context keys
    raise ValueError, so a new key in moments.py fails the tests until it has a text.
    preaim: engagement_id -> pre-aim facts (preaim.by_engagement); duels, kills and deaths with an
    engagement in it get the pre-aim line (preaim_items).
    """
    p = _params(row)
    items = [headline(row)]
    v = verdict(row)
    if v:
        items.append(v)
    for k in row.get("reasons") or []:
        items += reason_items(k, p.get(k, {}))
    for k in row.get("context") or []:
        items += context_items(k, p.get(k, {}))
    if preaim and row["type"] in PREAIM_TYPES and not row.get("team_kill") and row.get("engagement_id"):
        items += preaim_items(preaim.get(row["engagement_id"]))
    return _hindsight_last(items)


def _hindsight_last(items: list[dict]) -> list[dict]:
    return [i for i in items if not i["hindsight"]] + [i for i in items if i["hindsight"]]


# --- Round card ----------------------------------------------------------------------------------

def decisive_moment(moments: Iterable[dict]) -> dict | None:
    """The evaluated moment with the largest |shown change| of win probability (rounded levels);
    None when no moment changes the shown level. Ties: the earlier moment."""
    best, best_abs = None, 0
    for m in moments:
        if not m.get("evaluated") or m.get("after_round_end") or m.get("wp_before") is None or m.get("wp_after") is None:
            continue
        d = _wp(m["wp_after"]) - _wp(m["wp_before"])
        if abs(d) > best_abs:
            best, best_abs = m, abs(d)
    return best


def round_items(*, round_num: int, side: str, buy: str | None, won: bool | None, moments: list[dict]) -> list[dict]:
    """Round card: header, decisive moment, and one line on how the round went for the player.

    moments: the player's moments rows of this round (dicts, any order). A round with a no_contact
    moment gets a short question about position and timing, never a verdict. A won round with
    flagged moments (FLAGGED) is still called out ("it worked this time, but..."). A round without
    evaluated moments (only grenades) gets no line on errors.
    """
    result = "unknown" if won is None else "won" if won else "lost"
    items = [_item("round.header", round=int(round_num), side=side, buy=buy or "unknown", result=result)]
    d = decisive_moment(moments)
    if d is not None:
        items.append(_item("round.decisive", type=_headline_group(d), label=d["label"],
                           delta_pp=_wp(d["wp_after"]) - _wp(d["wp_before"])))
    if any(m["type"] == "no_contact" for m in moments):
        items.append(_item(f"round.no_contact.{result}"))
        return items
    evaluated = [m for m in moments if m.get("evaluated")]
    if not evaluated:  # e.g. only grenades: nothing to call clean or not
        return items
    flagged = sum(1 for m in evaluated if m.get("label") in FLAGGED)
    if won:
        items.append(_item("round.won_but", n=flagged) if flagged else _item("round.won_clean"))
    elif won is False:
        items.append(_item("round.lost_errors", n=flagged) if flagged else _item("round.lost_clean"))
    return items


# --- References (G5) -----------------------------------------------------------------------------

def reference_items(*, own_choice: str, wp_t0: float, wp_delta: float, level: str, n: int, n_donk: int,
                    agg: list[dict], suggestion: dict, avoid: dict | None,
                    hindsight: dict | None = None) -> list[dict]:
    """Text items of one G5 reference result (references.py names; see its module docstring).

    own_choice, wp_t0, wp_delta: the player's own choice and outcome (references.classify_choice and
    references.outcome); level: "L1"/"L2"/"L3"; n, n_donk: candidates with contact and how many of
    them are donk; agg: references.aggregate rows (dicts; a row with n < REF_MIN_PER_CHOICE is marked
    "few cases"); suggestion: references.suggest; avoid: references.avoidance; hindsight:
    references.hindsight, for the line on a killer the team radar knew (known to the player, so a
    normal line; the rest of it goes to hindsight_items).
    The texts say "what usually worked", never "the correct answer"; the caveat line closes the block
    whenever choices are compared. L3 adds a line saying the cases come from every map.
    """
    items = [
        _item("ref.you_did", choice=own_choice, wp_before_pct=_wp(wp_t0), wp_after_pct=_wp(wp_t0 + wp_delta),
              horizon_s=whole(OUTCOME_HORIZON_SECONDS)),
        *known_items(hindsight),
        _item("ref.similar", n=int(n), n_donk=int(n_donk), level=level),
    ]
    if level == "L3":
        items.append(_item("ref.level_l3"))
    status = suggestion["status"]
    if status == "not_enough":
        items.append(_item("ref.not_enough", n=int(suggestion["n"]), min_cases=REF_MIN_CASES))
    else:
        for r in agg:
            few = "_few" if int(r["n"]) < REF_MIN_PER_CHOICE else ""
            items.append(_item("ref.choice_row." + ("own" if r["choice"] == own_choice else "other") + few,
                               choice=r["choice"], share_pct=pct(r["share"]), n=int(r["n"]),
                               delta_pp=pp(r["wp_delta"]), survived_pct=pct(r["survived"])))
        items.append(_suggestion_item(suggestion, own_choice))
    items += avoidance_items(avoid)
    if status != "not_enough":
        items.append(_item("ref.caveat"))
    return items


def known_items(h: dict | None) -> list[dict]:
    """What the team radar told the player at the decision point (facts the player had, not hindsight):
    the killer was on it, and / or every enemy alive was."""
    if not h:
        return []
    items = []
    if h.get("killer_known") is True:
        s = h.get("killer_last_seen_s")
        items.append(_item("ref.killer_radar.now") if s is None or whole(s) == 0
                     else _item("ref.killer_radar.recent", seconds=whole(s)))
    if not h.get("unknown_enemies") and h.get("enemies_alive"):
        items.append(_item("ref.radar.all_known", alive=int(h["enemies_alive"])))
    return items


def _suggestion_item(s: dict, own_choice: str) -> dict:
    best, diff, ci = s.get("best"), s.get("diff"), s.get("diff_ci")
    if s["status"] == "suggest":
        return _item("ref.suggest.vs_own" if s["against"] == "own" else "ref.suggest.vs_others", best=best,
                     diff_pp=pp(diff), ci_lo_pp=pp(ci[0]), ci_hi_pp=pp(ci[1]), ci_pct=pct(REF_CI))
    if best is None:
        return _item("ref.no_clear.spread", min_per_choice=REF_MIN_PER_CHOICE)
    if best == own_choice:
        return _item("ref.no_clear.own_best", choice=own_choice)
    if diff is None:
        return _item("ref.no_clear.plain")
    return _item("ref.no_clear.overlap", best=best, diff_pp=pp(diff))


def avoidance_items(a: dict | None) -> list[dict]:
    """The avoidance line (context, never a suggestion); nothing without a pool."""
    if not a or not a.get("n"):
        return []
    window = whole(CHOICE_HORIZON_SECONDS)
    if not a["n_avoided"]:
        return [_item("ref.avoidance.all_fought", n=int(a["n"]), window_s=window)]
    if a.get("wp_delta_contact") is None:
        return [_item("ref.avoidance.none_fought", n=int(a["n"]), window_s=window, avoid_delta_pp=pp(a["wp_delta"]),
                      avoid_survived_pct=pct(a["survived"]))]
    return [_item("ref.avoidance.split", avoided_pct=pct(a["share"]), n=int(a["n"]), window_s=window,
                  avoid_delta_pp=pp(a["wp_delta"]), avoid_survived_pct=pct(a["survived"]),
                  contact_delta_pp=pp(a["wp_delta_contact"]), contact_survived_pct=pct(a["survived_contact"]))]


def hindsight_items(h: dict) -> list[dict]:
    """The hindsight block of a reference result (references.hindsight): all items are marked.

    What the radar did show (a killer on it, every enemy on it) is not hindsight: known_items (in
    reference_items) says it.
    """
    items = []
    if h["unknown_enemies"]:
        alive, unknown = int(h["enemies_alive"]), int(h["unknown_enemies"])
        items.append(_item("hindsight.radar.none_known", alive=alive) if unknown == alive
                     else _item("hindsight.radar.unknown", unknown=unknown, alive=alive))
        items.append(_item("hindsight.unknown_near", near=int(h["unknown_near"]), radius_u=whole(REF_HINDSIGHT_UNITS)))
    if h.get("killer_known") is False:
        s = h.get("killer_last_seen_s")
        items.append(_item("hindsight.killer.never") if s is None else _item("hindsight.killer.last_seen", seconds=whole(s)))
    return items


def case_items(case: dict) -> list[dict]:
    """Every text item of one references_match case (its JSON shape): reference block, then hindsight."""
    own, sug = case["own"], case["suggestion"]
    suggestion = {**sug, "diff_ci": tuple(sug["diff_ci"]) if sug.get("diff_ci") else None}
    return reference_items(own_choice=own["choice"], wp_t0=own["wp_t0"], wp_delta=own["wp_delta"],
                           level=case["level"], n=case["n"], n_donk=case["n_donk"], agg=case["choices"],
                           suggestion=suggestion, avoid=case["avoidance"], hindsight=case["hindsight"]
                           ) + hindsight_items(case["hindsight"])


def short_items(case: dict) -> list[dict]:
    """The reference result of one case in one line (G9b death summary, moments panel): what usually
    worked with its margin, or no clearly better choice, or not enough similar cases; with n and level."""
    sug, level, n = case["suggestion"], case["level"], int(case["n"])
    if sug["status"] == "not_enough":
        return [_item("ref.short.not_enough", n=int(sug["n"]), min_cases=REF_MIN_CASES)]
    if sug["status"] == "suggest":
        if sug["against"] == "own":
            return [_item("ref.short.suggest_own", best=sug["best"], diff_pp=pp(sug["diff"]), n=n, level=level)]
        return [_item("ref.short.suggest_others", best=sug["best"], diff_pp=pp(sug["diff"]), n=n, level=level)]
    return [_item("ref.short.no_clear", n=n, level=level)]


def reference_items_from_case(res: dict) -> list[dict]:
    """case_items for a references_match case; kept under its G7 name for callers of the spike era."""
    return case_items(res)


# --- Rendering (same rules as web/src/review/renderReview.ts) --------------------------------------

PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")
NESTED = re.compile(r"\$t\(([\w.]+)\)")
MINUS = "−"


@cache
def _locale(lang: str) -> dict:
    return json.loads((LOCALE_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def load_locale(lang: str, locale_dir: Path | None = None) -> dict:
    """The review namespace of one language (nested dict)."""
    if locale_dir is None:
        return _locale(lang)
    return json.loads((locale_dir / f"{lang}.json").read_text(encoding="utf-8"))


def lookup(tree: dict, key: str) -> str | None:
    node = tree
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node if isinstance(node, str) else None


def format_param(name: str, value, lang: str) -> str:
    """A param as shown: enum values as they are (the template nests their words), numbers with the
    language's digit grouping, *_pp with a sign."""
    if kind(name) == "enum":
        return str(value)
    s = f"{abs(int(value)):,}"
    if lang == "id":
        s = s.replace(",", ".")
    if kind(name) == "pp":
        return s if value == 0 else ("+" if value > 0 else MINUS) + s
    return s if value >= 0 else MINUS + s


def render(item: dict, lang: str, tree: dict | None = None) -> str:
    """The text of one item: fill {{params}}, then resolve $t(key) from the same namespace (i18next
    does it in this order too). Raises KeyError for a missing key."""
    tree = tree if tree is not None else load_locale(lang)
    text = lookup(tree, item["key"])
    if text is None:
        raise KeyError(f"{lang}: {item['key']}")
    params = {k: format_param(k, v, lang) for k, v in item["params"].items()}
    text = PLACEHOLDER.sub(lambda m: params[m.group(1)], text)

    def nest(m: re.Match) -> str:
        sub = lookup(tree, m.group(1))
        if sub is None:
            raise KeyError(f"{lang}: {m.group(1)}")
        return sub

    return NESTED.sub(nest, text)


def render_lines(items: list[dict], lang: str) -> list[str]:
    """Rendered items; hindsight ones prefixed with the namespace's hindsight label."""
    tree = load_locale(lang)
    label = lookup(tree, "ui.hindsight")
    return [(f"{label}: " if i["hindsight"] else "") + render(i, lang, tree) for i in items]

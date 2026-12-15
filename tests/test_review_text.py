"""Review texts (G7): the key registry, the locale templates and the item builders stay in step.

Key/placeholder parity between en and id is also checked on the frontend
(web/src/review/reviewLocales.test.ts); the frontend renderer is checked against the same
render cases (web/src/review/cases.json, regenerate with UPDATE_REVIEW_CASES=1).
"""

import json
import os
import re
from pathlib import Path

import polars as pl
import pytest

from road_to_donk import review_text as rt
from road_to_donk import store
from road_to_donk.config import REF_MIN_CASES, REF_MIN_PER_CHOICE

CASES = Path(__file__).resolve().parents[1] / "web" / "src" / "review" / "cases.json"


def flatten(tree: dict, prefix: str = "") -> dict[str, str]:
    out = {}
    for k, v in tree.items():
        key = f"{prefix}.{k}" if prefix else k
        out.update(flatten(v, key) if isinstance(v, dict) else {key: v})
    return out


LOC = {lang: flatten(rt.load_locale(lang)) for lang in rt.LANGS}


def placeholders(s: str) -> set[str]:
    return set(rt.PLACEHOLDER.findall(s))


# --- Registry vs locale files --------------------------------------------------------------------

@pytest.mark.parametrize("lang", rt.LANGS)
def test_every_registry_key_has_a_template(lang):
    assert sorted(k for k in rt.TEMPLATES if k not in LOC[lang]) == []


@pytest.mark.parametrize("lang", rt.LANGS)
def test_no_orphan_templates(lang):
    # Text keys are the registry; enum words and frontend labels (ui.*) are the only others
    extra = [k for k in LOC[lang] if k not in rt.TEMPLATES and not k.startswith(("enum.", "ui."))]
    assert extra == []


@pytest.mark.parametrize("lang", rt.LANGS)
def test_placeholders_are_exactly_the_params(lang):
    differ = {k: (sorted(placeholders(LOC[lang][k])), sorted(p)) for k, p in rt.TEMPLATES.items()
              if placeholders(LOC[lang][k]) != set(p)}
    assert differ == {}


@pytest.mark.parametrize("lang", rt.LANGS)
def test_enum_words_and_nesting(lang):
    # Every enum value has its words, and nothing else is under enum.*
    for group, values in rt.ENUMS.items():
        assert set(rt.load_locale(lang)["enum"][group]) == set(values), group
    assert set(rt.load_locale(lang)["enum"]) == set(rt.ENUMS)
    for key, params in rt.TEMPLATES.items():
        text = LOC[lang][key]
        nested = dict(re.findall(r"\$t\(enum\.(\w+)\.\{\{(\w+)\}\}\)", text))  # group -> param
        enum_params = {p for p in params if rt.kind(p) == "enum"}
        # enum params appear only as $t(enum.<their group>.{{param}}), numbers never inside $t()
        assert {p: g for g, p in nested.items()} == {p: rt.ENUM_PARAMS[p] for p in enum_params}, key
        bare = placeholders(rt.NESTED.sub("", re.sub(r"\$t\(enum\.\w+\.\{\{\w+\}\}\)", "", text)))
        assert bare == set(params) - enum_params, key


@pytest.mark.parametrize("lang", rt.LANGS)
def test_no_number_is_hardcoded(lang):
    hard = {k: v for k, v in LOC[lang].items() if re.search(r"\d", rt.PLACEHOLDER.sub("", v))}
    assert hard == {}


@pytest.mark.parametrize("lang", rt.LANGS)
def test_no_empty_template(lang):
    assert [k for k, v in LOC[lang].items() if not v.strip()] == []


def test_enum_params_have_a_group():
    assert set(rt.ENUM_PARAMS.values()) <= set(rt.ENUMS)
    used = {p for ps in rt.TEMPLATES.values() for p in ps}
    assert {p for p in rt.ENUM_PARAMS if p not in used} == set()  # no stale enum param


# --- Item validation -----------------------------------------------------------------------------

def test_item_checks_key_and_params():
    assert rt._item("moment.death.change", wp_before_pct=85, wp_after_pct=55) == {
        "key": "moment.death.change", "params": {"wp_before_pct": 85, "wp_after_pct": 55}, "hindsight": False}
    assert rt._item("hindsight.killer.never")["hindsight"] is True
    with pytest.raises(ValueError, match="not in TEMPLATES"):
        rt._item("moment.death.nope")
    with pytest.raises(ValueError, match="params"):
        rt._item("moment.death.change", wp_before_pct=85)
    with pytest.raises(ValueError, match="must be an int"):
        rt._item("moment.death.flat", wp_pct=0.5)
    with pytest.raises(ValueError, match="percentage"):
        rt._item("moment.death.flat", wp_pct=120)
    with pytest.raises(ValueError, match="enum"):
        rt._item("moment.grenade.thrown", grenade="decoy")
    with pytest.raises(ValueError, match=">= 0"):
        rt._item("round.won_but", n=-1)


def test_rounding_rules():
    assert rt.pct(0.555) == 56 and rt.pct(1.2) == 100
    assert rt.pp(-0.045) == -4 and rt.pp(0.045) == 5  # halves up
    assert rt._wp(0.8338) == 85 and rt._wp(0.5420) == 55 and rt._wp(0.025) == 5


# --- Builders: every registry key is reachable ---------------------------------------------------

def moment(type_, label="good", *, wp=(0.5, 0.5), reasons=(), context=(), params=None, **kw):
    return {"type": type_, "label": label, "evaluated": type_ in ("duel", "kill", "death", "plant"),
            "reasons": list(reasons), "context": list(context), "params": json.dumps(params or {}),
            "wp_before": wp[0], "wp_after": wp[1], "team_kill": False, "after_round_end": False, **kw}


MOMENTS = [
    moment("death", "blunder", wp=(0.83, 0.54), reasons=["seen_from_edge"], context=["seen_first", "not_traded"],
           params={"seen_from_edge": {"never_seen": False}, "seen_first": {"lead_ms": 1125},
                   "not_traded": {"teammates_alive": 4}}),
    moment("death", "mistake", wp=(0.21, 0.10), reasons=["moving_shot", "crossfire"],
           params={"moving_shot": {"speed": 103, "limit": 75, "shot": "last", "weapon": "mp7"},
                   "crossfire": {"viewers": 2}}),
    moment("death", "inaccuracy", wp=(0.98, 0.96), reasons=["slow_first_shot", "lost_first_sight"],
           context=["trade_received", "flashed"],
           params={"slow_first_shot": {"tts_ms": 938, "limit": 600}, "lost_first_sight": {"lead_ms": 984},
                   "flashed": {"by": "team"}}),
    moment("death", "mistake", wp=(0.99, 0.85), reasons=["slow_first_shot", "seen_from_edge", "crossfire"],
           context=["flashed", "not_traded"],
           params={"slow_first_shot": {"no_shot": True, "alive_ms": 984, "limit": 600},
                   "seen_from_edge": {"never_seen": True}, "crossfire": {"viewers": None}, "flashed": {"by": None},
                   "not_traded": {"teammates_alive": None}}),
    moment("death", "neutral", wp=(None, None), reasons=["no_clear_error"], context=["after_round_end"]),
    moment("death", "neutral", wp=(0.31, 0.29), reasons=["no_clear_error"]),
    moment("kill", "inaccuracy", wp=(0.73, 0.89), reasons=["moving_shot", "seen_from_edge"], context=["saw_first"],
           params={"moving_shot": {"speed": 81, "limit": 73, "shot": "first"}, "seen_from_edge": {"dyaw": 37},
                   "saw_first": {"lead_ms": 47}}),
    moment("kill", "inaccuracy", wp=(0.40, 0.60), reasons=["moving_shot", "seen_from_edge"],
           context=["saw_first", "prefire", "wallbang"],
           params={"moving_shot": {"speed": 150, "limit": None, "shot": "first"}, "seen_from_edge": {"dyaw": None},
                   "saw_first": {"enemy_never_saw": True}, "prefire": {"shots": 3}}),
    moment("kill", "inaccuracy", wp=(0.40, 0.42), reasons=["moving_shot"], context=["prefire"],
           params={"moving_shot": {"speed": None, "limit": None, "shot": "first"}, "prefire": {"shots": None}}),
    moment("death", "inaccuracy", wp=(0.10, 0.09), reasons=["moving_shot"],
           params={"moving_shot": {"speed": 120, "limit": None, "shot": "last"}}),
    moment("death", "inaccuracy", wp=(0.10, 0.09), reasons=["moving_shot"],
           params={"moving_shot": {"speed": None, "limit": None, "shot": "last"}}),
    moment("kill", "great", wp=(0.48, 0.73), reasons=["high_impact"], context=["trade_gave"],
           params={"high_impact": {"wp_added": 0.255}}),
    moment("kill", "good", wp=(None, None), context=["after_round_end"]),
    moment("kill", "mistake", wp=(0.6, 0.45), reasons=["team_kill"], team_kill=True),
    moment("kill", "inaccuracy", wp=(0.6, 0.58), reasons=["team_kill"], team_kill=True),
    moment("kill", "inaccuracy", wp=(None, None), reasons=["team_kill"], team_kill=True),
    moment("duel", "inaccuracy", wp=(0.42, 0.42), reasons=["slow_first_shot"], context=["seen_first"],
           params={"slow_first_shot": {"tts_ms": 700, "limit": 600}, "seen_first": {"lead_ms": 300}}),
    moment("duel", "good", wp=(None, None)),
    moment("plant", "great", wp=(0.40, 0.65), reasons=["high_impact"]),
    moment("plant", "good", wp=(0.50, 0.51)),
    moment("plant", "good", wp=(None, None)),
    moment("grenade", wp=(0.5, 0.5), context=["grenade"], params={"grenade": {"grenade": "smoke"}}, grenade="smoke"),
    moment("no_contact", wp=(0.5, 1.0), context=["no_contact"], params={"no_contact": {"round_won": True}}),
]

AGG = [
    {"choice": "hold", "n": 24, "share": 0.51, "wp_delta": 0.04, "survived": 0.7},
    {"choice": "solo_peek", "n": 8, "share": 0.17, "wp_delta": -0.19, "survived": 0.25},
    {"choice": "utility_first", "n": 10, "share": 0.21, "wp_delta": 0.02, "survived": 0.6},
]
AVOID = {"n": 120, "n_avoided": 90, "share": 0.75, "wp_delta": 0.01, "survived": 0.93,
         "wp_delta_contact": -0.08, "survived_contact": 0.5}


FEW = [*AGG, {"choice": "fall_back", "n": REF_MIN_PER_CHOICE - 1, "share": 0.08, "wp_delta": 0.3, "survived": 1.0},
       {"choice": "team_peek", "n": 1, "share": 0.02, "wp_delta": -0.1, "survived": 0.0}]


def ref(status, best=None, against=None, diff=None, ci=None, n=47, avoid=AVOID, own="solo_peek", level="L1",
        agg=AGG, hindsight=None):
    return rt.reference_items(
        own_choice=own, wp_t0=0.46, wp_delta=-0.28, level=level, n=n, n_donk=12, agg=agg,
        suggestion={"status": status, "n": n, "best": best, "against": against, "diff": diff, "diff_ci": ci},
        avoid=avoid, hindsight=hindsight)


REFS = [
    ref("suggest", "hold", "own", 0.23, (0.10, 0.35)),
    ref("suggest", "hold", "others", 0.08, (0.01, 0.15)),
    ref("no_clear", "solo_peek", "own"),
    ref("no_clear", "hold", "own", 0.05, (-0.02, 0.12)),
    ref("no_clear", None),
    ref("no_clear", "hold", "others"),
    ref("not_enough", n=REF_MIN_CASES - 3, avoid={"n": 30, "n_avoided": 0, "share": 0.0, "wp_delta": None,
                                                    "survived": None, "wp_delta_contact": -0.1, "survived_contact": 0.4}),
    ref("not_enough", n=4, avoid={"n": 30, "n_avoided": 30, "share": 1.0, "wp_delta": 0.0, "survived": 0.95,
                                  "wp_delta_contact": None, "survived_contact": None}),
    ref("not_enough", n=0, avoid={"n": 0, "n_avoided": 0, "share": None}),
    # L3, rows with few cases (own and other), a killer the team radar knew (now / a while ago)
    ref("no_clear", "hold", "own", 0.05, (-0.02, 0.12), level="L3", agg=FEW, own="team_peek",
        hindsight={"killer_known": True, "killer_last_seen_s": 0.3}),
    ref("not_enough", n=3, level="L3", hindsight={"killer_known": True, "killer_last_seen_s": 4.6}),
    # every enemy alive on the team radar: a normal line (the player knew), next to the killer line
    ref("no_clear", "hold", "others", hindsight={"enemies_alive": 3, "unknown_enemies": 0, "unknown_near": 0,
                                                 "killer_known": True, "killer_last_seen_s": 0.2}),
]

HINDSIGHT = [
    rt.hindsight_items({"enemies_alive": 4, "unknown_enemies": 2, "unknown_near": 1, "killer_known": False,
                        "killer_last_seen_s": 6.4}),
    rt.hindsight_items({"enemies_alive": 3, "unknown_enemies": 0, "unknown_near": 0, "killer_known": True,
                        "killer_last_seen_s": 0.5}),
    rt.hindsight_items({"enemies_alive": 2, "unknown_enemies": 2, "unknown_near": 0, "killer_known": False,
                        "killer_last_seen_s": None}),
]


def rounds_items():
    r = lambda won, ms, buy="full": rt.round_items(round_num=7, side="CT", buy=buy, won=won, moments=ms)  # noqa: E731
    return [
        r(True, [MOMENTS[6], MOMENTS[11]]),  # won with an inaccuracy: won_but
        r(True, [MOMENTS[11]], buy=None),  # clean win
        r(False, [MOMENTS[0], MOMENTS[16]]),  # lost with errors
        r(False, [MOMENTS[5]]),  # lost clean
        r(True, [MOMENTS[22]]),
        r(False, [MOMENTS[22], MOMENTS[21]], buy="eco"),
        r(None, [MOMENTS[22]], buy="force"),
        r(True, [MOMENTS[21]]),  # only a grenade: header only
    ]


def short_case(status: str, against: str | None = None) -> dict:
    return {"level": "L2", "n": 24, "own": {"choice": "solo_peek"},
            "suggestion": {"status": status, "n": 24, "best": "hold", "against": against, "diff": 0.183}}


SHORT = [rt.short_items(short_case(s, a)) for s, a in
         [("suggest", "own"), ("suggest", "others"), ("no_clear", None), ("not_enough", None)]]


def pa(cover, xh, common=None, missed=None) -> dict:
    """Pre-aim facts of one engagement (preaim.MOMENT_KEYS), flags as preaim.evaluate sets them."""
    common = cover >= 0.25 if common is None else common
    return {"donk_cover": cover, "xh_err_deg": xh, "common_angle": common,
            "missed_common_angle": common and xh is not None and xh > 15 if missed is None else missed}


PREAIM = {"e_missed": pa(0.415, 31.6), "e_held": pa(0.38, 4.2), "e_rare": pa(0.04, 60.0), "e_mid": pa(0.18, 40.0),
          "e_nan": pa(float("nan"), 3.0, common=False, missed=False), "e_noxh": pa(0.5, None)}
PREAIM_MOMENTS = [
    moment("death", "mistake", wp=(0.6, 0.4), reasons=["moving_shot", "crossfire"], engagement_id="e_missed",
           params={"moving_shot": {"speed": 103, "limit": 75, "shot": "last"}, "crossfire": {"viewers": 2}}),
    moment("kill", "good", wp=(0.5, 0.6), engagement_id="e_held"),
    moment("duel", "good", wp=(0.5, 0.5), engagement_id="e_rare"),
]


def all_items() -> list[dict]:
    out = [i for m in MOMENTS for i in rt.moment_items(m)]
    out += [i for m in PREAIM_MOMENTS for i in rt.moment_items(m, PREAIM)]
    out += [i for items in REFS + HINDSIGHT + SHORT + rounds_items() for i in items]
    return out


def test_every_registry_key_is_emitted_by_some_case():
    # Dead keys (never emitted) or keys emitted outside the registry both fail
    assert set(rt.TEMPLATES) - {i["key"] for i in all_items()} == set()


@pytest.mark.parametrize("lang", rt.LANGS)
def test_every_emitted_item_renders_fully(lang):
    for i in all_items():
        text = rt.render(i, lang)
        assert "{{" not in text and "$t(" not in text and "enum." not in text, (i, text)


def test_moment_items_order_and_hindsight_last():
    keys = [i["key"] for i in rt.moment_items(MOMENTS[1])]
    assert keys == ["moment.death.change", "verdict.mistake", "reason.moving_shot.last", "hindsight.crossfire.count"]
    items = rt.moment_items(MOMENTS[1])
    assert [i["hindsight"] for i in items] == [False, False, False, True]


def test_preaim_lines():
    keys = lambda m: [i["key"] for i in rt.moment_items(m, PREAIM)]  # noqa: E731
    # after reasons and context, before hindsight; params whole numbers
    assert keys(PREAIM_MOMENTS[0]) == ["moment.death.change", "verdict.mistake", "reason.moving_shot.last",
                                       "preaim.missed", "hindsight.crossfire.count"]
    assert rt.moment_items(PREAIM_MOMENTS[0], PREAIM)[3]["params"] == {"cover_pct": 42, "xh_err_deg": 32}
    assert rt.moment_items(PREAIM_MOMENTS[0], PREAIM)[3]["hindsight"] is False
    assert keys(PREAIM_MOMENTS[1])[-1] == "preaim.held"
    assert rt.moment_items(PREAIM_MOMENTS[2], PREAIM)[-1] == rt._item("preaim.uncommon", cover_pct=4)
    # nothing without enough donk data, between rare and common, without a crosshair error, without
    # an engagement, for team kills, other moment types, or without the pre-aim table
    for eng in ("e_mid", "e_nan", "e_noxh", "e_unknown", None):
        assert not any(k.startswith("preaim.") for k in keys(moment("duel", engagement_id=eng))), eng
    assert not any(k.startswith("preaim.") for k in keys(moment("kill", "mistake", reasons=["team_kill"],
                                                                team_kill=True, engagement_id="e_held")))
    assert not any(k.startswith("preaim.") for k in keys(moment("plant", engagement_id="e_held")))
    assert rt.moment_items(PREAIM_MOMENTS[1]) == rt.moment_items(PREAIM_MOMENTS[1], {})


def test_moment_items_rejects_unknown_keys():
    with pytest.raises(ValueError, match="reason key"):
        rt.moment_items(moment("death", "mistake", reasons=["new_reason"]))
    with pytest.raises(ValueError, match="context key"):
        rt.moment_items(moment("death", "neutral", context=["new_context"]))


def test_verdicts():
    assert rt.verdict(MOMENTS[6])["key"] == "verdict.inaccuracy.win"  # kill with errors: "worked this time, but"
    assert rt.verdict(MOMENTS[16])["key"] == "verdict.inaccuracy.duel"
    assert rt.verdict(MOMENTS[2])["key"] == "verdict.inaccuracy.loss"
    assert rt.verdict(MOMENTS[14])["key"] == "verdict.inaccuracy.loss"  # team kill is a loss
    assert rt.verdict(MOMENTS[21]) is None and rt.verdict(MOMENTS[22]) is None  # not evaluated


def test_round_card():
    won_but, clean, lost, lost_clean, nc_won, nc_lost, nc_unknown, quiet = rounds_items()
    assert [i["key"] for i in won_but] == ["round.header", "round.decisive", "round.won_but"]
    # decisive = largest shown change: the great kill (50 -> 75 = +25) beats the inaccuracy kill (75 -> 90)
    assert won_but[1]["params"] == {"type": "kill", "label": "great", "delta_pp": 25}
    assert won_but[2]["params"] == {"n": 1}
    assert clean[0]["params"]["buy"] == "unknown" and clean[-1]["key"] == "round.won_clean"
    assert lost[1]["params"] == {"type": "death", "label": "blunder", "delta_pp": -30}
    assert lost[-1] == rt._item("round.lost_errors", n=2)
    assert [i["key"] for i in lost_clean] == ["round.header", "round.lost_clean"]  # 30 -> 30: no swing shown
    assert [i["key"] for i in nc_won] == ["round.header", "round.no_contact.won"]
    assert nc_lost[-1]["key"] == "round.no_contact.lost" and nc_unknown[-1]["key"] == "round.no_contact.unknown"
    assert [i["key"] for i in quiet] == ["round.header"]


def test_reference_suggestion_and_caveat():
    items = REFS[0]
    keys = [i["key"] for i in items]
    assert keys == ["ref.you_did", "ref.similar", "ref.choice_row.other", "ref.choice_row.own", "ref.choice_row.other",
                    "ref.suggest.vs_own", "ref.avoidance.split", "ref.caveat"]
    assert items[0]["params"] == {"choice": "solo_peek", "wp_before_pct": 45, "wp_after_pct": 20, "horizon_s": 10}
    assert items[5]["params"] == {"best": "hold", "diff_pp": 23, "ci_lo_pp": 10, "ci_hi_pp": 35, "ci_pct": 90}
    assert REFS[4][-3]["params"] == {"min_per_choice": REF_MIN_PER_CHOICE}
    # not enough cases: no rows, no suggestion, no caveat
    assert [i["key"] for i in REFS[6]] == ["ref.you_did", "ref.similar", "ref.not_enough", "ref.avoidance.all_fought"]
    assert REFS[6][2]["params"] == {"n": REF_MIN_CASES - 3, "min_cases": REF_MIN_CASES}
    assert [i["key"] for i in REFS[8]] == ["ref.you_did", "ref.similar", "ref.not_enough"]


def test_reference_l3_few_cases_and_known_killer():
    keys = [i["key"] for i in REFS[9]]
    assert keys == ["ref.you_did", "ref.killer_radar.now", "ref.similar", "ref.level_l3", "ref.choice_row.other",
                    "ref.choice_row.other", "ref.choice_row.other", "ref.choice_row.other_few",
                    "ref.choice_row.own_few", "ref.no_clear.overlap", "ref.avoidance.split", "ref.caveat"]
    assert not any(i["hindsight"] for i in REFS[9])  # the player knew where the killer was
    assert REFS[10][1] == rt._item("ref.killer_radar.recent", seconds=5)
    assert REFS[9][7]["params"]["n"] == REF_MIN_PER_CHOICE - 1
    assert rt.render(REFS[9][8], "en") == ("peek with a teammate (your choice): 2% of cases (n = 1, few cases), "
                                           "average −10 pp, survived 0%.")
    assert rt.known_items({"killer_known": False, "killer_last_seen_s": 12.0}) == []
    assert rt.known_items(None) == []


def test_all_enemies_on_radar_is_a_normal_line():
    """G9b/G10c: 'every enemy was on your radar' moved out of hindsight, like the killer line."""
    items = REFS[11]
    assert [i["key"] for i in items[:4]] == ["ref.you_did", "ref.killer_radar.now", "ref.radar.all_known", "ref.similar"]
    assert items[2] == rt._item("ref.radar.all_known", alive=3) and not items[2]["hindsight"]
    assert not any(i["hindsight"] for i in items)
    assert rt.render(items[2], "en") == "Every enemy alive (3) was on your team's radar at the decision point."
    h = {"enemies_alive": 3, "unknown_enemies": 0, "unknown_near": 0, "killer_known": False, "killer_last_seen_s": 2.0}
    assert [i["key"] for i in rt.known_items(h)] == ["ref.radar.all_known"]
    assert [i["key"] for i in rt.hindsight_items(h)] == ["hindsight.killer.last_seen"]
    assert rt.known_items({"enemies_alive": 0, "unknown_enemies": 0}) == []  # nobody alive: nothing to say


def test_short_reference_lines():
    assert [i["key"] for s in SHORT for i in s] == ["ref.short.suggest_own", "ref.short.suggest_others",
                                                    "ref.short.no_clear", "ref.short.not_enough"]
    assert SHORT[0][0]["params"] == {"best": "hold", "diff_pp": 18, "n": 24, "level": "L2"}
    assert rt.render(SHORT[2][0], "id") == "Tidak ada pilihan yang jelas lebih baik di 24 kasus serupa (map dan side sama, area lebih luas)."


def test_hindsight_items_are_marked():
    for items in (HINDSIGHT[0], HINDSIGHT[2]):
        assert items and all(i["hindsight"] for i in items)
    # a killer the team radar knew, or every enemy on it, is not hindsight (reference_items says it)
    assert "hindsight.killer.known" not in rt.TEMPLATES and "hindsight.radar.all_known" not in rt.TEMPLATES
    assert HINDSIGHT[1] == []
    assert [i["key"] for i in HINDSIGHT[0]] == ["hindsight.radar.unknown", "hindsight.unknown_near",
                                                "hindsight.killer.last_seen"]
    assert HINDSIGHT[0][2]["params"] == {"seconds": 6}


# --- Rendering -----------------------------------------------------------------------------------

def test_render_examples():
    death = rt.moment_items(MOMENTS[0])
    assert rt.render_lines(death, "en") == [
        "You died: win chance 85% → 55%.",
        "Blunder: a costly death, and the cause was avoidable.",
        "Your killer appeared at the edge of your screen.",
        "They saw you 1,125 ms first.",
        "Nobody traded you (teammates alive: 4).",
    ]
    assert rt.render_lines(death, "id")[3] == "Musuh melihatmu 1.125 ms lebih dulu."
    assert rt.render(REFS[0][5], "id") == (
        "Yang biasanya berhasil di sini: tahan posisi. Di situasi serupa, rata-ratanya +23 poin peluang menang "
        "dibanding pilihanmu (interval 90%: +10 sampai +35).")
    assert rt.render(REFS[0][3], "en") == "solo peek (your choice): 17% of cases (n = 8), average −19 pp, survived 25%."
    assert rt.render_lines(rt.moment_items(MOMENTS[1]), "en")[-1] == (
        "Hindsight: 2 enemies had you in sight in your last second (crossfire).")


def test_format_param():
    assert rt.format_param("delta_pp", 0, "en") == "0"
    assert rt.format_param("delta_pp", -19, "id") == "−19"
    assert rt.format_param("n", 12345, "id") == "12.345"
    assert rt.format_param("choice", "hold", "id") == "hold"


def _cases() -> list[dict]:
    picks = [rt.moment_items(MOMENTS[i]) for i in (0, 1, 3, 6, 21)] + [REFS[0], REFS[3], REFS[6], REFS[9]] + HINDSIGHT[:1]
    picks += [rounds_items()[0], rounds_items()[5], rt.moment_items(PREAIM_MOMENTS[0], PREAIM)[3:4]]
    items = [i for p in picks for i in p] + [rt._item("ref.similar", n=1234, n_donk=0, level="L2")]
    return [{"item": i, **{lang: rt.render(i, lang) for lang in rt.LANGS}} for i in items]


def test_render_cases_shared_with_the_frontend():
    cases = _cases()
    if os.environ.get("UPDATE_REVIEW_CASES"):
        CASES.write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert json.loads(CASES.read_text(encoding="utf-8")) == cases


# --- Real data -----------------------------------------------------------------------------------

def _jkowi_demos() -> list[str]:
    try:
        from road_to_donk import moments
        return [m["demo_id"] for m in store.all_metas() if "jkowi" in moments.demo_players(m)]
    except Exception:
        return []


@pytest.mark.skipif(not _jkowi_demos(), reason="no ingested jkowi demo in data/")
def test_every_real_moment_has_texts():
    from road_to_donk import moments, preaim
    for demo_id in _jkowi_demos():
        m = moments.load_moments(demo_id, "jkowi")
        pa = preaim.by_engagement(demo_id, "jkowi")
        for row in m.iter_rows(named=True):
            for lang in rt.LANGS:
                rt.render_lines(rt.moment_items(row, pa), lang)
        for (rn,), g in m.group_by(["round_num"]):
            rt.round_items(round_num=rn, side=g["side"][0] or "CT", buy="full", won=True, moments=g.to_dicts())


@pytest.mark.skipif(not _jkowi_demos(), reason="no ingested jkowi demo in data/")
def test_sample_markdown(tmp_path):
    from road_to_donk import review_sample
    out = review_sample.write_sample(out=tmp_path / "sample.md", with_references=False)
    text = out.read_text(encoding="utf-8")
    assert "{{" not in text and "$t(" not in text
    assert pl.Series(text.splitlines()).str.contains("^### ").sum() >= 3

"""The frontend translation files cover every stable key the API sends (tags, groups, results, ...).

A new death tag or comparison row added here without a translation fails this test instead of
showing up as a raw key in the UI. Key parity between the two languages is tested on the frontend
side (web/src/locales/locales.test.ts).
"""

import json
from pathlib import Path

import pytest

from road_to_donk.api.schemas import DeathFacts
from road_to_donk.benchmark import GROUP_ORDER
from road_to_donk.deaths import TAGS
from road_to_donk.match_report import COMPARE_ROWS
from road_to_donk.match_stats import ROWS as STATS_ROWS

LOCALES = Path(__file__).resolve().parents[1] / "web" / "src" / "locales"


@pytest.fixture(params=["en", "id"])
def loc(request):
    return json.loads((LOCALES / f"{request.param}.json").read_text(encoding="utf-8"))


def test_death_tags(loc):
    assert set(loc["tag"]) == set(TAGS)
    assert all(set(v) == {"label", "desc"} for v in loc["tag"].values())


def test_comparison_rows_groups_results(loc):
    assert set(loc["compare"]) == set(COMPARE_ROWS) | set(STATS_ROWS)
    assert set(loc["group"]) == set(GROUP_ORDER)
    assert set(loc["result"]) == {"win", "loss", "draw"}
    assert set(loc["side"]) == {"CT", "T"}


def test_duel_outcomes(loc):
    # engagement.py `outcome` (also ghost_outcome): win / loss / trade / none
    assert set(loc["duel"]) == {"win", "loss", "trade", "none"}


def test_kill_types_and_flash_sources(loc):
    assert set(loc["killType"]) == {"enemy", "teamkill", "suicide", "world"}
    flashed_by = DeathFacts.model_fields["flashed_by"].annotation.__args__[0].__args__
    assert set(loc["death"]["flashedBy"]) == set(flashed_by)


def test_every_death_fact_has_a_sentence(loc):
    # web/src/i18n/deathNote.ts turns each DeathFacts field into one of these sentences
    used_by_fact = {
        "saw_first_s": "sawFirst", "seen_first_s": "seenFirst", "killer_never_seen": "killerNeverSeen",
        "killer_watched_s": "killerNeverSeenWatched", "killer_at_edge": "killerAtEdge",
        "last_shot_speed": "lastShot", "last_shot_weapon": "lastShot", "crossfire_viewers": "crossfire",
        "flashed_by": "flashed", "teammates_alive": "notTraded", "after_round_end": "afterRoundEnd",
    }
    assert set(used_by_fact) == set(DeathFacts.model_fields)
    assert set(used_by_fact.values()) <= set(loc["death"])


def test_game_review_keys(loc):
    # review.py / moments.py send these stable keys; the Replay page's Game Review shows each one
    from road_to_donk.moments import GRENADE_WEAPON, LABELS, TYPES
    from road_to_donk.review import CONTEXT_KEYS, REASON_KEYS
    from road_to_donk.winprob import EVENTS

    g = loc["gameReview"]
    assert set(g["label"]) == set(LABELS)
    assert set(g["type"]) == set(TYPES)
    assert set(g["reason"]) == set(REASON_KEYS)
    assert set(g["context"]) == set(CONTEXT_KEYS)
    assert set(g["event"]) == set(EVENTS)
    assert set(g["grenade"]) == set(GRENADE_WEAPON.values())

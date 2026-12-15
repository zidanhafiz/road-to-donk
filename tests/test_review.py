"""Game Review view (review.py): eval bar steps from the team's side, moment items, round summary."""

import json

import polars as pl
import pytest

from road_to_donk.review import decisive, label_counts, moment_items, round_steps


def _bar():
    return pl.DataFrame({
        "round_num": [1, 1, 1, 2], "seq": [0, 1, 2, 0], "tick": [100, 300, 500, 900],
        "clock_s": [0.0, 3.125, 6.25, 0.0], "event": ["freeze_end", "kill", "round_end", "freeze_end"],
        "alive_ct": [5, 4, 4, 5], "alive_t": [5, 5, 5, 5], "bomb_planted": [0, 0, 0, 0],
        "wp_ct": [0.55, 0.40, 0.0, 0.5], "wp_n": [600, 200, None, 600], "wp_level": [0, 1, -1, 0],
    })


def test_steps_from_the_player_side():
    ct = round_steps(_bar(), 1, "CT")
    t = round_steps(_bar(), 1, "T")
    assert [s["event"] for s in ct] == ["freeze_end", "kill", "round_end"]
    assert [s["wp"] for s in ct] == [0.55, 0.4, 0.0]
    assert [s["wp"] for s in t] == pytest.approx([0.45, 0.6, 1.0])
    assert ct[1]["alive_own"] == 4 and ct[1]["alive_enemy"] == 5
    assert t[1]["alive_own"] == 5 and t[1]["alive_enemy"] == 4
    assert ct[2]["wp_n"] is None and ct[2]["wp_level"] == -1 and ct[0]["bomb_planted"] is False
    assert round_steps(_bar(), 7, "CT") == []


def _moments():
    def row(idx, typ, tick, label, evaluated, delta, opp=None, reasons=(), params=None):
        return {"moment_idx": idx, "type": typ, "tick": tick, "clock_s": tick / 64, "label": label,
                "evaluated": evaluated, "reasons": list(reasons), "context": [],
                "params": json.dumps(params or {}), "wp_before": 0.5 if delta is not None else None,
                "wp_after": 0.5 + delta if delta is not None else None, "wp_delta": delta, "wp_n": 10,
                "first_seen_tick": None, "goto_tick": tick - 320, "opponent_steamid": opp, "weapon": None,
                "grenade": "smoke" if typ == "grenade" else None, "trade": None, "team_kill": False,
                "after_round_end": False}
    return pl.DataFrame([
        row(2, "death", 700, "blunder", True, -0.30, opp=7, reasons=["crossfire"], params={"crossfire": {"viewers": 2}}),
        row(0, "grenade", 200, "good", False, 0.0),
        row(1, "kill", 500, "great", True, 0.30, opp=8),
    ], schema_overrides={"opponent_steamid": pl.UInt64})


def test_moment_items_keys_and_order():
    items = moment_items(_moments(), {7: "enemyA", 8: "enemyB"})
    assert [m["idx"] for m in items] == [0, 1, 2]
    d = items[2]
    assert d["type"] == "death" and d["opponent"] == "enemyA" and d["reasons"] == ["crossfire"]
    assert d["params"] == {"crossfire": {"viewers": 2}} and d["wp_delta"] == pytest.approx(-0.3)
    assert items[0]["opponent"] is None and items[0]["grenade"] == "smoke"


def test_decisive_and_label_counts():
    items = moment_items(_moments(), {})
    # equal |delta|: the earliest wins; non-evaluated moments never count
    assert decisive(items)["idx"] == 1
    assert decisive([m for m in items if not m["evaluated"]]) is None
    counts = label_counts(items)
    assert counts["blunder"] == 1 and counts["great"] == 1 and counts["good"] == 0  # the grenade is not evaluated
    assert set(counts) == {"blunder", "mistake", "inaccuracy", "neutral", "great", "good"}

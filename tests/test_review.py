"""Game Review view (review.py): eval bar steps from the team's side, moment items, round summary."""

import json

import polars as pl
import pytest

from road_to_donk import review_text
from road_to_donk.review import decisive, label_counts, moment_items, round_card, round_steps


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
    # equal shown change: the earliest wins; non-evaluated moments never count
    assert decisive(_moments()) == 1
    assert decisive(_moments().filter(~pl.col("evaluated"))) is None
    counts = label_counts(items)
    assert counts["blunder"] == 1 and counts["great"] == 1 and counts["good"] == 0  # the grenade is not evaluated
    assert set(counts) == {"blunder", "mistake", "inaccuracy", "neutral", "great", "good"}


def test_decisive_uses_the_shown_change():
    """The decisive moment is the largest change of the 5 %-rounded levels, as the round card says."""
    m = _moments().with_columns(
        # kill: 0.5 -> 0.8 shown +30; death: 0.52 -> 0.21 raw -0.31 but shown 50 -> 20 = -30 (tie: earlier wins)
        pl.when(pl.col("moment_idx") == 2).then(0.52).otherwise(pl.col("wp_before")).alias("wp_before"),
        pl.when(pl.col("moment_idx") == 2).then(0.21).otherwise(pl.col("wp_after")).alias("wp_after"),
    )
    assert decisive(m) == 1
    # a moment after the round's end never counts
    assert decisive(m.with_columns(pl.col("after_round_end") | (pl.col("moment_idx") == 1))) == 2


def test_moment_items_carry_their_texts():
    items = moment_items(_moments(), {})
    by_idx = {m["idx"]: m for m in items}
    death = [i["key"] for i in by_idx[2]["text"]]
    assert death[0] == "moment.death.change" and death[1] == "verdict.blunder"
    assert death[-1] == "hindsight.crossfire.count" and by_idx[2]["text"][-1]["hindsight"] is True
    assert by_idx[0]["text"] == [{"key": "moment.grenade.thrown", "params": {"grenade": "smoke"}, "hindsight": False}]
    for m in items:  # every item renders in both languages
        for item in m["text"]:
            assert review_text.render(item, "en") and review_text.render(item, "id")


def test_round_card():
    card = round_card(4, "T", "win", "force", _moments())
    assert card[0] == {"key": "round.header", "params": {"round": 4, "side": "T", "buy": "force", "result": "won"},
                       "hindsight": False}
    assert card[1]["key"] == "round.decisive" and card[1]["params"]["type"] == "kill"
    assert card[2] == {"key": "round.won_but", "params": {"n": 1}, "hindsight": False}  # the blunder
    assert round_card(4, "CT", None, None, _moments())[0]["params"] == {"round": 4, "side": "CT", "buy": "unknown",
                                                                         "result": "unknown"}
    assert round_card(4, None, None, None, _moments()) == []

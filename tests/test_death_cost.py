"""Death summary (Phase 7 G9a): win probability per death, cost order, match summary, and the
AI coach input that must not change (synthetic data)."""

import json

import polars as pl
import pytest

from road_to_donk import coach
from road_to_donk import death_cost as dc
from road_to_donk import winprob as w
from road_to_donk.api.schemas import Death, DeathSummary
from road_to_donk.config import WP_MIN_CELL
from road_to_donk.match_report import summary_text

CT_S, T_S = "counter-terrorist", "terrorist"


def _events(rows):
    """rows: (round_num, tick, event, wp_before, wp_after, wp_n_after)."""
    return pl.DataFrame(
        [{"round_num": r, "tick": t, "event": e, "wp_before": b, "wp_after": a,
          "wp_lost": (b - a) if e == "death" else None, "wp_n_after": n} for r, t, e, b, a, n in rows],
        schema={"round_num": pl.Int32, "tick": pl.Int64, "event": pl.String, "wp_before": pl.Float64,
                "wp_after": pl.Float64, "wp_lost": pl.Float64, "wp_n_after": pl.Int64})


def test_death_wp_matches_round_and_tick_and_keeps_unmatched():
    deaths = pl.DataFrame({"round_num": [2, 5, 9], "death_tick": [1000, 5000, 9000]},
                          schema={"round_num": pl.Int32, "death_tick": pl.Int32})
    ev = _events([
        (2, 1000, "death", 0.6, 0.35, 120),
        (2, 900, "kill", 0.5, 0.6, 80),  # a kill of the player: not a death
        (5, 5001, "death", 0.5, 0.2, 40),  # other tick: no match
        (9, 9000, "death", 0.3, 0.0, None),  # last alive: terminal after state
    ])
    out = dc.death_wp(deaths, ev).sort("round_num")
    assert out.columns == ["round_num", "death_tick", *dc.WP_KEYS]
    r = out.to_dicts()
    assert r[0]["wp_lost"] == pytest.approx(0.25) and r[0]["wp_n"] == 120
    assert r[1]["wp_before"] is None and r[1]["wp_lost"] is None
    assert r[2]["wp_after"] == 0.0 and r[2]["wp_n"] is None


def test_player_death_wp_from_state_points(monkeypatch):
    """End to end through winprob.player_events; a death after the round was decided has no cost."""
    rounds = pl.DataFrame(
        [{"round_num": 1, "freeze_end_tick": 0, "end_tick": 6400, "official_end_tick": 6848, "winner": 2,
          "winner_side": T_S, "is_knife_round": False}],
        schema_overrides={"round_num": pl.Int32, "freeze_end_tick": pl.Int32, "end_tick": pl.Int32,
                          "official_end_tick": pl.Int32, "winner": pl.Int32})
    kills = pl.DataFrame(
        [{"tick": t, "attacker_steamid": a, "attacker_side": asd, "victim_steamid": v, "victim_side": vsd,
          "weapon": "ak47"} for t, a, asd, v, vsd in
         [(100, 201, T_S, 102, CT_S), (200, 202, T_S, 101, CT_S), (6500, 203, T_S, 103, CT_S)]],
        schema={"tick": pl.Int32, "attacker_steamid": pl.UInt64, "attacker_side": pl.String,
                "victim_steamid": pl.UInt64, "victim_side": pl.String, "weapon": pl.String})
    economy = pl.DataFrame(
        [{"round_num": 1, "steamid": s, "team_num": tn, "equip_freeze": 5000}
         for s, tn in [*((100 + i, 3) for i in range(5)), *((200 + i, 2) for i in range(5))]],
        schema={"round_num": pl.Int32, "steamid": pl.UInt64, "team_num": pl.Int64, "equip_freeze": pl.Int32})
    bomb = pl.DataFrame(schema={"tick": pl.Int32, "bombsite": pl.String, "steamid": pl.UInt64, "round_num": pl.Int32})
    pts = w.state_points({"rounds": rounds, "kills": kills, "bomb": bomb, "economy": economy}, 64.0, "d1",
                         "faceit", "mirage")
    monkeypatch.setattr(w, "demo_state_points", lambda demo_id: pts)
    monkeypatch.setattr(w, "WP_SMOOTHING", 0.0)  # plain backoff, no clipping: exact cell values
    monkeypatch.setattr(w, "WP_CLIP", 0.0)
    m = WP_MIN_CELL
    table = pl.DataFrame(
        [{"demo_id": "other", "source": "pro", "map": "mirage", "alive_ct": a, "alive_t": 5, "bomb_planted": 0,
          "time_bucket": 0, "buy_ct": "full", "buy_t": "full", "ct_wins": cw, "n": m}
         for a, cw in [(5, m // 2), (4, m // 4), (3, m // 10)]],
        schema_overrides={"alive_ct": pl.Int8, "alive_t": pl.Int8, "bomb_planted": pl.Int8, "time_bucket": pl.Int8})
    deaths = pl.DataFrame({"round_num": [1, 1], "death_tick": [200, 6500]},
                          schema={"round_num": pl.Int32, "death_tick": pl.Int32})
    got = {r["death_tick"]: r for r in dc.player_death_wp("d1", 101, deaths, table).to_dicts()}
    got_late = dc.player_death_wp("d1", 103, deaths.filter(pl.col("death_tick") == 6500), table).to_dicts()
    d = got[200]  # second CT death: 4v5 -> 3v5, from the player's (CT) side
    assert d["wp_before"] == pytest.approx((m // 4) / m) and d["wp_after"] == pytest.approx((m // 10) / m)
    assert d["wp_lost"] == pytest.approx(d["wp_before"] - d["wp_after"]) and d["wp_n"] == m
    assert got_late[0]["wp_lost"] is None  # after end_tick: not a state point


def _death(rank, rnd, tick, lost=None, before=None, priority=0, tags=()):
    after = None if lost is None else before - lost
    return {"rank": rank, "round": rnd, "time": "0:30", "side": "CT", "killer": "Enemy", "killer_weapon": "ak47",
            "headshot": False, "kill_type": "enemy", "tags": list(tags), "priority": priority, "facts": {},
            "goto_tick": tick - 320, "death_tick": tick, "wp_before": before, "wp_after": after,
            "wp_lost": lost, "wp_n": None if lost is None else 50}


def test_order_by_cost_and_summary():
    deaths = [
        _death(1, 3, 3000, lost=0.10, before=0.5, priority=6, tags=["moving_shot", "lost_first_sight"]),
        _death(2, 7, 7000, lost=0.30, before=0.6, priority=3),
        _death(3, 12, 12000),  # no win probability (after round end)
        _death(4, 4, 4000, lost=0.30, before=0.4, priority=1),  # same cost as round 7: earlier round first
        _death(5, 15, 15000, lost=-0.02, before=0.2),
    ]
    out = dc.order_by_cost(deaths)
    assert [(d["cost_rank"], d["rank"]) for d in out] == [(1, 4), (2, 2), (3, 1), (4, 5), (5, 3)]
    s = dc.summarize(out)
    assert s["deaths_with_wp"] == 4 and s["wp_lost_total"] == pytest.approx(0.68)
    assert [c["cost_rank"] for c in s["costliest"]] == [1, 2, 3]
    assert s["costliest"][0] == {"cost_rank": 1, "round": 4, "time": "0:30", "wp_before": 0.4,
                                 "wp_after": pytest.approx(0.1), "wp_lost": 0.3}
    # the API schemas accept both
    DeathSummary.model_validate(s)
    for d in out:
        Death.model_validate(d)
    none = dc.summarize(dc.order_by_cost([_death(1, 2, 2000)]))
    assert none == {"wp_lost_total": None, "deaths_with_wp": 0, "costliest": []}
    assert dc.summarize([]) == {"wp_lost_total": None, "deaths_with_wp": 0, "costliest": []}


def test_display_rounding_to_five_percent():
    assert [dc.pct_step(p) for p in (0.0, 0.024, 0.026, 0.474, 0.99, 1.0)] == [0, 0, 5, 45, 100, 100]
    assert dc.pct_step(None) is None
    d = {"wp_before": 0.56, "wp_after": 0.31}
    assert dc.before_after(d) == "55% → 30%" and dc.lost_text(d) == "25"
    assert dc.before_after({"wp_before": None}) == "-" and dc.lost_text({}) == "-"


def test_death_summary_markdown():
    deaths = dc.order_by_cost([_death(1, 3, 3000, lost=0.2, before=0.6), _death(2, 8, 8000, lost=0.45, before=0.5),
                               _death(3, 9, 9000)])
    md = dc.death_summary_md({"death_list": deaths, "death_summary": dc.summarize(deaths)})
    assert md.startswith("## Ringkasan kematian")
    assert "dari 2 kematian: **0.65 ronde**" in md
    assert "| 1 | 8 | 0:30 | 50% → 5% | 45 |" in md and "| 2 | 3 | 0:30 | 60% → 40% | 20 |" in md
    empty = dc.death_summary_md({"death_list": [], "death_summary": dc.summarize([])})
    assert "Tidak ada kematian" in empty
    no_wp = dc.order_by_cost([_death(1, 3, 3000)])
    assert "Tidak ada kematian yang punya nilai" in dc.death_summary_md(
        {"death_list": no_wp, "death_summary": dc.summarize(no_wp)})


OLD_DEATH_KEYS = ["rank", "round", "time", "side", "killer", "killer_weapon", "headshot", "kill_type", "tags",
                  "priority", "note", "goto_tick"]


def test_coach_input_keeps_priority_order_and_old_keys(monkeypatch):
    """The coach input is byte-identical to before G9a: deaths in rank (priority) order with the old
    keys only, whatever order match_summary now returns them in."""
    deaths = dc.order_by_cost([
        _death(1, 3, 3000, lost=0.1, before=0.5, priority=6, tags=["moving_shot"]),
        _death(2, 7, 7000, lost=0.3, before=0.6, priority=3, tags=["crossfire"]),
    ])
    base = {"demo_id": "abcd1234", "player": "jkowi", "map": "mirage", "source": "faceit", "match_no": 3,
            "playdemo": "x", "rounds_won": 13, "rounds_lost": 9, "kills": 20, "deaths": 2,
            "mechanics": [], "death_tags": []}
    s = base | {"death_list": deaths, "death_summary": dc.summarize(deaths)}
    assert [d["rank"] for d in s["death_list"]] == [2, 1]  # cost order
    text = summary_text(s)
    assert [d["rank"] for d in text["death_list"]] == [1, 2]
    assert all(list(d) == OLD_DEATH_KEYS for d in text["death_list"])
    # the same match as the pre-G9a match_summary returned it: priority order, no cost keys
    old = base | {"death_list": [{k: v for k, v in d.items() if k not in dc.COST_KEYS}
                                 for d in sorted(deaths, key=lambda d: d["rank"])]}
    monkeypatch.setattr(coach, "match_summary", lambda demo_id, player: s)
    new_json = coach.coach_input_json("abcd1234")
    monkeypatch.setattr(coach, "match_summary", lambda demo_id, player: old)
    assert new_json == coach.coach_input_json("abcd1234")
    assert "wp_" not in new_json and "cost_rank" not in new_json and "death_summary" not in json.loads(new_json)

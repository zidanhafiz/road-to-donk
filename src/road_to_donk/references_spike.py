"""G5 spike: run the reference pipeline on one map and write the manual check sheet.

`road-to-donk references --spike mirage` -> output/g5_spike.md. Definitions live in references.py;
this module only loads data, runs every case of the target player, and writes the sheet.

Cases: the target player's deaths by an enemy on the map (a lost duel ends in a death, so deaths
cover lost duels), each with its wp_lost from G2. The sheet lists the costliest cases first
(wp_lost >= SHEET_WP_LOST first), statistics cover every case.
Reference demos: pro demos and FACEIT demos of donk on the same map (every player in them).
No player nicknames are written: players are "you", "donk" or "a player".
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from road_to_donk import references as ref
from road_to_donk import snapshots, store, winprob
from road_to_donk.config import (
    CHOICE_HORIZON_SECONDS, DECISION_LOOKBACK_SECONDS, GHOST_POS_SCALE, HOLD_MAX_SPEED, MATE_NEAR_UNITS,
    OUTPUT_DIR, PLAYERS, RADAR_MEMORY_SECONDS, REF_K, REF_L2_POS_FACTOR, REF_MAX_DISTANCE, REF_MIN_CASES,
    REF_MIN_PER_CHOICE, REF_NO_CONTACT_SECONDS, REF_SAMPLE_STEP,
)
from road_to_donk.ghost import place_names

APP_URL = "http://127.0.0.1:8502"
SHEET_WP_LOST = 0.10  # cases with at least this wp_lost come first in the sheet
SAMPLE_SEED = 11
DIST_SAMPLE = 2000  # random safe pro snapshots classified for the overall choice distribution


@dataclass
class DemoData:
    meta: dict
    track: ref.Track
    steps: pl.DataFrame  # eval-bar steps (round_num, tick, wp_ct), incl. round_end
    kills: pl.DataFrame
    damages: pl.DataFrame
    winner: dict[int, int]  # round -> winning team_num


def load_demo(meta: dict, table: pl.DataFrame) -> DemoData:
    d = store.demo_dir(meta["demo_id"])
    rate = float(meta["tick_rate"])
    ticks = (pl.scan_parquet(d / "ticks.parquet").select(ref.TRACK_COLS)
             .filter(pl.col("tick") % REF_SAMPLE_STEP == 0).collect())
    slots = {int(k): int(v) for k, v in meta["slots"].items()}
    track = ref.build_track(ticks, slots, rate)
    steps = winprob.eval_bar(meta["demo_id"], table).select("round_num", "tick", "wp_ct")
    side = {"counter-terrorist": "CT", "terrorist": "T"}
    cols = ["tick", "attacker_steamid", "victim_steamid", "attacker_side", "victim_side"]
    kills = pl.read_parquet(d / "kills.parquet", columns=cols).with_columns(
        pl.col("attacker_side").replace_strict(side, default=None), pl.col("victim_side").replace_strict(side, default=None))
    damages = pl.read_parquet(d / "damages.parquet", columns=[*cols, "dmg_health"]).with_columns(
        pl.col("attacker_side").replace_strict(side, default=None), pl.col("victim_side").replace_strict(side, default=None))
    rounds = pl.read_parquet(d / "rounds.parquet", columns=["round_num", "winner"])
    return DemoData(meta, track, steps, kills, damages,
                    {int(r): int(w) if w is not None else 0 for r, w in rounds.iter_rows()})


def evaluate(dd: DemoData, steamid: int, side: str, t0: int, round_num: int, ref_xy) -> dict:
    """Choice and outcome of one player at one decision tick."""
    c = ref.classify_choice(dd.track, steamid, t0, ref_xy)
    rk = (pl.col("tick") >= t0 - 1) & (pl.col("tick") <= t0 + 20 * dd.track.tick_rate)
    o = ref.outcome(steps=dd.steps.filter(pl.col("round_num") == round_num), kills=dd.kills.filter(rk),
                    damages=dd.damages.filter(rk), steamid=steamid, side=side, t0=t0,
                    tick_rate=dd.track.tick_rate, round_won=dd.winner.get(round_num) == (3 if side == "CT" else 2))
    return {**c, **o}


def replay_link(demo_id: str, round_num: int, tick: int, player: str) -> str:
    q = f"t={int(tick)}" + ("" if player == "jkowi" else f"&player={player}")
    return f"[replay]({APP_URL}/replay/{demo_id}/{round_num}?{q}) · `demo_gototick {int(tick)}`"


def _pos(tr: ref.Track, steamid: int, tick: int) -> np.ndarray:
    p, i = tr.col(steamid), tr.index(tick)
    while i > 0 and not tr.alive[i, p]:
        i -= 1
    return np.array([tr.x[i, p], tr.y[i, p]], dtype=np.float64)


# --- Cases -----------------------------------------------------------------------------------------

def player_cases(meta: dict, player: str, table: pl.DataFrame) -> pl.DataFrame:
    """Deaths by an enemy of the player in one demo, with wp_lost and contact tick."""
    d = store.demo_dir(meta["demo_id"])
    sid = PLAYERS[player].steamid
    deaths = pl.read_parquet(d / f"deaths_{player}.parquet").filter(
        (pl.col("kill_type") == "enemy") & ~pl.col("after_round_end"))
    ev = winprob.player_events(meta["demo_id"], sid, table).filter(pl.col("event") == "death").select(
        "round_num", pl.col("tick").cast(pl.Int64).alias("death_tick"), "wp_before", "wp_lost")
    deaths = deaths.with_columns(pl.col("death_tick").cast(pl.Int64)).join(ev, on=["round_num", "death_tick"], how="left")
    return deaths.with_columns(pl.struct("death_tick", "first_seen_tick", "killer_first_seen_tick").map_elements(
        lambda r: ref.contact_tick_of_death(r["death_tick"], r["first_seen_tick"], r["killer_first_seen_tick"]),
        return_dtype=pl.Int64).alias("contact_tick"))


def run_case(case: dict, snaps: pl.DataFrame, own: DemoData, pool: ref.Pool, data: dict[str, DemoData],
             sid: int) -> dict | None:
    t_start = time.perf_counter()
    rate = own.track.tick_rate
    series = snaps.filter((pl.col("round_num") == case["round_num"]) & (pl.col("steamid") == sid)).sort("tick")
    dp = ref.decision_point(series["tick"].to_numpy(), series["speed"].to_numpy(), case["contact_tick"], rate)
    if dp is None:
        return None
    query = series.row(dp[0], named=True)
    t0, rn, side = int(query["tick"]), case["round_num"], query["side"]
    ref_xy = _pos(own.track, sid, case["contact_tick"])
    mine = evaluate(own, sid, side, t0, rn, ref_xy)
    cands, level = pool.similar(query)
    rows = []
    for c in cands.iter_rows(named=True):
        e = evaluate(data[c["demo_id"]], int(c["steamid"]), side, int(c["tick"]), int(c["round_num"]), ref_xy)
        rows.append({**{k: c[k] for k in ("demo_id", "round_num", "tick", "steamid", "distance", "source")},
                     "is_donk": int(c["steamid"]) == PLAYERS["donk"].steamid, **e})
    cases = pl.DataFrame(rows) if rows else pl.DataFrame(schema={"choice": pl.String, "wp_delta": pl.Float64,
                                                                 "survived": pl.Boolean, "kill": pl.Boolean,
                                                                 "round_won": pl.Boolean, "is_donk": pl.Boolean})
    agg = ref.aggregate(cases)
    sug = ref.suggest(cases, mine["choice"])
    hs = ref.hindsight(own.track, sid, t0, case["contact_tick"], int(case["killer_steamid"]))
    elapsed = time.perf_counter() - t_start
    return {"case": case, "query": query, "rule": dp[1], "t0": t0, "mine": mine, "level": level,
            "cands": cases, "agg": agg, "suggest": sug, "hindsight": hs, "seconds": elapsed}


# --- Sheet ---------------------------------------------------------------------------------------

def _pct(v) -> str:
    return "–" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v * 100:.0f}%"


def _pp(v) -> str:
    return "–" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v * 100:+.0f} pp"


def situation_text(q: dict, place: str | None) -> str:
    known = (f"{q['enemies_known']} enemy known on radar (nearest last-known {q['known_enemy_dist']:.0f} u)"
             if q["enemies_known"] else "no enemy on radar")
    bomb = f"bomb planted {q['since_plant']:.0f} s ago" if q["bomb_planted"] else "bomb not planted"
    nades = "/".join(str(q[u]) for u in ref.UTIL)
    return (f"{q['side']}, {place or 'unnamed spot'}, clock {q['clock']:.0f} s, {q['alive_own']}v{q['alive_enemy']}, "
            f"{bomb}, team equip ${q['team_equip'] or 0:,.0f}, grenades HE/flash/smoke/fire {nades}, "
            f"{q['mates_near']} mate(s) within {MATE_NEAR_UNITS:.0f} u, {known}, speed {q['speed']:.0f} u/s, "
            + ("no contact yet" if q["since_contact"] is None else f"last own contact {q['since_contact']:.1f} s ago"))


def choice_facts(c: dict) -> str:
    parts = [f"moved {c['displacement']:.0f} u"]
    if c["contact_tick"] is not None:
        parts.append(f"contact at tick {c['contact_tick']}, speed {c['speed_at_contact']:.0f} u/s")
        parts.append(f"mate contact ±1 s {'yes' if c['mate_contact'] else 'no'}, mate within trade range "
                     f"{'yes' if c['mate_close'] else 'no'}")
    else:
        parts.append("no contact in the window")
    if c["thrown"]:
        parts.append("threw a grenade")
    parts.append(f"distance to reference point {c['ref_change']:+.0f} u")
    return ", ".join(parts)


def suggestion_text(s: dict, own: str) -> str:
    if s["status"] == "not_enough":
        return f"**Not enough similar cases** ({s['n']} < {REF_MIN_CASES}): no suggestion."
    if s["status"] == "suggest":
        vs = "your choice" if s["against"] == "own" else "all other choices"
        return (f"**Suggestion: {s['best']}** (mean win probability change {_pp(s['diff'])} vs {vs}, "
                f"{int(ref.REF_CI * 100)}% interval {_pp(s['diff_ci'][0])} .. {_pp(s['diff_ci'][1])}).")
    if s["best"] is None:
        return f"**No clearly better choice** (no choice has {REF_MIN_PER_CHOICE}+ cases)."
    if s["best"] == own:
        return f"**No clearly better choice**: your choice ({own}) has the best mean outcome among the similar cases."
    vs = "your choice" if s["against"] == "own" else "all other choices"
    return (f"**No clearly better choice**: best mean is {s['best']} ({_pp(s['diff'])} vs {vs}, interval "
            f"{_pp(s['diff_ci'][0])} .. {_pp(s['diff_ci'][1])} includes 0)." if s["diff_ci"]
            else f"**No clearly better choice** (best mean: {s['best']}).")


def hindsight_text(h: dict, crossfire_viewers: int) -> str:
    parts = [f"{h['unknown_enemies']} of {h['enemies_alive']} alive enemies were not on your radar at the decision point"]
    if h["unknown_enemies"]:
        parts.append(f"{h['unknown_near']} of them within 1000 u of where the contact happened")
    if h["killer_known"] is not None:
        parts.append("the killer was on your radar" if h["killer_known"] else (
            "the killer was not on your radar" + (f" (last seen {h['killer_last_seen_s']:.0f} s before)"
                                                   if h["killer_last_seen_s"] is not None else " (not seen this round)")))
    if crossfire_viewers >= 2:
        parts.append(f"crossfire: {crossfire_viewers} enemies saw you in the last second before death")
    return "; ".join(parts) + "."


def agg_table(agg: pl.DataFrame) -> list[str]:
    lines = ["| Choice | n (donk) | Share | Mean Δwp 10 s | 90% interval | Survived | Kill | Round won |",
             "|---|---|---|---|---|---|---|---|"]
    for r in agg.iter_rows(named=True):
        lines.append(f"| {r['choice']} | {r['n']} ({r['n_donk']}) | {_pct(r['share'])} | {_pp(r['wp_delta'])} | "
                     f"{_pp(r['ci_lo'])} .. {_pp(r['ci_hi'])} | {_pct(r['survived'])} | {_pct(r['kill'])} | "
                     f"{_pct(r['round_won'])} |")
    return lines


def examples(res: dict) -> list[str]:
    s = res["suggest"]
    if s["status"] != "suggest":
        return []
    c = (res["cands"].filter((pl.col("choice") == s["best"]) & (pl.col("wp_delta") > 0) & pl.col("survived"))
         .sort(["is_donk", "distance"], descending=[True, False]).head(3))
    out = []
    for r in c.iter_rows(named=True):
        who = "donk" if r["is_donk"] else "a player"
        out.append(f"  - {who}, {r['source']}, distance {r['distance']:.2f}, Δwp {_pp(r['wp_delta'])}: "
                   + replay_link(r["demo_id"], r["round_num"], r["tick"], "donk"))
    return ["- Examples of the suggested choice that worked:", *out] if out else []


def case_section(k: int, res: dict, map_name: str) -> list[str]:
    case, q, m = res["case"], res["query"], res["mine"]
    rate = 64.0
    place = place_names(f"de_{map_name}", [(q["x"], q["y"], q["z"])])[0]
    lead = (case["contact_tick"] - res["t0"]) / rate
    wl = case["wp_lost"]
    lines = [
        f"### Case {k}: {case['demo_id']} round {case['round_num']}, death tick {case['death_tick']}"
        f" (wp lost {_pct(wl)}; tags: {', '.join(case['tags']) or 'none'})",
        "",
        f"- **Decision point:** tick {res['t0']} (rule `{res['rule']}`, {lead:.1f} s before contact at tick "
        f"{case['contact_tick']}) · " + replay_link(case["demo_id"], case["round_num"], res["t0"], "jkowi"),
        f"- **Situation (known to you):** {situation_text(q, place)}.",
        f"- **Your choice:** `{m['choice']}` ({choice_facts(m)}). Win probability {_pct(m['wp_t0'])} → "
        f"{_pct(m['wp_t0'] + m['wp_delta'])} 10 s later ({_pp(m['wp_delta'])}).",
        f"- **Similar cases:** {res['cands'].height} "
        f"({int(res['cands']['is_donk'].sum()) if res['cands'].height else 0} donk), level {res['level']}"
        + (f", median distance {res['cands']['distance'].median():.2f}" if res["cands"].height else "") + ".",
        "",
        *(agg_table(res["agg"]) if res["cands"].height else []),
        "",
        f"- {suggestion_text(res['suggest'], m['choice'])}",
        *examples(res),
        f"- **Hindsight (you did NOT know this at the decision point):** "
        f"{hindsight_text(res['hindsight'], int(case['crossfire_viewers'] or 0))}",
        f"- Query time: {res['seconds'] * 1000:.0f} ms.",
        "- Check: decision point right? ✓/✗ · your choice right? ✓/✗ · suggestion sensible? ✓/✗",
        "",
    ]
    return lines


def sample_section(rows: list[dict]) -> list[str]:
    lines = ["| # | Demo | Round | Tick | Side | Who | Choice | Facts | Link | Right? |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        lines.append(f"| {i} | {r['demo_id']} | {r['round_num']} | {r['tick']} | {r['side']} | "
                     f"{'donk' if r['is_donk'] else 'a player'} | `{r['choice']}` | {choice_facts(r)} | "
                     f"{replay_link(r['demo_id'], r['round_num'], r['tick'], 'donk')} | ✓/✗ |")
    return lines


def _dist(values: list[str]) -> str:
    s = pl.Series(values).value_counts().sort("count", descending=True)
    n = len(values)
    return ", ".join(f"{c} {k / n:.0%}" for c, k in s.iter_rows())


def run_spike(map_name: str = "mirage", player: str = "jkowi", n_cases: int = 20, n_sample: int = 20,
              out: Path | None = None, log=print) -> Path:
    t_load = time.perf_counter()
    table = winprob.load_table()
    metas = [m for m in store.all_metas() if m["map_name"].removeprefix("de_") == map_name]
    mine = [m for m in metas if player in m.get("players_done", [])]
    refs = [m for m in metas if player not in m.get("players_done", [])
            and (m["source"] == "pro" or "donk" in m.get("players_done", []))]
    log(f"{len(mine)} {player} demos, {len(refs)} reference demos on {map_name}")
    snaps = pl.concat([snapshots.load_snapshots(m["demo_id"]) for m in refs], how="vertical_relaxed")
    all_safe = ref.safe(snaps)
    pool = ref.Pool(all_safe)
    data = {m["demo_id"]: load_demo(m, table) for m in refs + mine}
    load_s = time.perf_counter() - t_load
    log(f"loaded in {load_s:.1f} s: {snaps.height} snapshots, {all_safe.height} safe")

    sid = PLAYERS[player].steamid
    results = []
    for m in mine:
        own_snaps = snapshots.load_snapshots(m["demo_id"])
        for case in player_cases(m, player, table).iter_rows(named=True):
            r = run_case(case, own_snaps, data[m["demo_id"]], pool, data, sid)
            if r:
                results.append(r)
    log(f"{len(results)} cases run")

    # Random safe pro snapshots: (b) sample and the overall choice distribution
    pro = all_safe.filter(pl.col("source") == "pro")
    picks = pro.sample(n=min(DIST_SAMPLE, pro.height), seed=SAMPLE_SEED)
    dist_rows = []
    for c in picks.iter_rows(named=True):
        e = ref.classify_choice(data[c["demo_id"]].track, int(c["steamid"]), int(c["tick"]))
        dist_rows.append({**{k: c[k] for k in ("demo_id", "round_num", "tick", "side")},
                          "is_donk": int(c["steamid"]) == PLAYERS["donk"].steamid, **e})
    # (b) stratified: up to n_sample / len(CHOICES) per choice (rounded up), so rare choices get checked too
    per = -(-n_sample // len(ref.CHOICES))
    sample = [r for c in ref.CHOICES for r in [x for x in dist_rows if x["choice"] == c][:per]][:n_sample + len(ref.CHOICES)]

    md = write_sheet(results, sample, dist_rows, all_safe, map_name, n_cases, load_s, len(refs), len(mine), out)
    log(f"{md} written")
    return md


def write_sheet(results, sample, dist_rows, pool_df, map_name, n_cases, load_s, n_refs, n_mine, out) -> Path:
    out = out or OUTPUT_DIR / "g5_spike.md"
    ordered = sorted(results, key=lambda r: -(r["case"]["wp_lost"] or 0))  # wp lost >= SHEET_WP_LOST come first
    shown = ordered[:n_cases]
    status = pl.Series([r["suggest"]["status"] for r in results]).value_counts().sort("count", descending=True)
    levels = pl.Series([r["level"] for r in results]).value_counts()
    secs = np.array([r["seconds"] for r in results]) * 1000
    cand_choices = pl.concat([r["cands"].select("demo_id", "round_num", "tick", "steamid", "choice")
                              for r in results if r["cands"].height]).unique()["choice"].to_list()
    rules = pl.Series([r["rule"] for r in results]).value_counts().sort("count", descending=True)
    pooled = pl.concat([r["cands"].select("choice", "wp_delta", "survived", "contact_tick")
                        for r in results if r["cands"].height], how="vertical_relaxed")
    split = (pooled.with_columns(pl.col("contact_tick").is_not_null().alias("contact"))
             .group_by("contact", "choice").agg(pl.len().alias("n"), pl.col("wp_delta").mean(), pl.col("survived").mean())
             .sort("contact", "n", descending=[True, True]))
    n_cands = np.array([r["cands"].height for r in results])
    leads = np.array([(r["case"]["contact_tick"] - r["t0"]) / 64.0 for r in results])
    k15 = []
    for r in results:
        dist = r["cands"]["distance"].to_numpy() if r["cands"].height else np.zeros(0)
        k15.append(dist[REF_MIN_CASES - 1] if len(dist) >= REF_MIN_CASES else np.inf)
    k15 = np.array(k15)
    seen = [r["hindsight"]["killer_last_seen_s"] for r in results if r["hindsight"]["killer_last_seen_s"] is not None]
    mates = pool_df["mates_near"].value_counts().sort("mates_near")
    known = pool_df["enemies_known"].value_counts().sort("enemies_known")
    lines = [
        f"# G5 spike: decision points and pro references ({map_name.capitalize()})",
        "",
        "_Generated by `road-to-donk references --spike " + map_name + "`. Definitions: `references.py`; "
        "constants: `config.py` (block Phase 7 G5). Manual check sheet: mark ✓/✗ per line._",
        "",
        "Reading guide: *Δwp* = change of your team's win probability (G2) from the decision point over the next "
        "10 s; *pp* = percentage points. Choices are read from the next "
        f"{CHOICE_HORIZON_SECONDS:.0f} s with the rules in `references.py`. The suggestion is an empirical reference "
        "(what usually worked for similar situations in pro / donk demos), not a correct answer: pros have "
        "communication and sound that the demo does not show. The hindsight line uses information you did not have.",
        "",
        "## Summary",
        "",
        f"- Demos: {n_mine} of yours, {n_refs} reference demos (pro + donk FACEIT) on {map_name}.",
        f"- Candidate pool: {pool_df.height} safe snapshots (speed < {HOLD_MAX_SPEED:.0f} u/s, no own contact in "
        f"{REF_NO_CONTACT_SECONDS} s). Loading everything: {load_s:.1f} s (once).",
        f"- Cases: {len(results)} deaths by an enemy (a lost duel ends in a death). Sheet shows {len(shown)}: "
        f"wp lost ≥ {SHEET_WP_LOST:.0%} first, by wp lost.",
        f"- Result: " + ", ".join(f"{s} {c}" for s, c in status.iter_rows()) + "; levels "
        + ", ".join(f"{lv} {c}" for lv, c in levels.sort("count", descending=True).iter_rows()) + ".",
        f"- Query time per case (NN + choices + outcomes + bootstrap, data loaded): median {np.median(secs):.0f} ms, "
        f"max {secs.max():.0f} ms.",
        f"- Decision rule used: " + ", ".join(f"{s} {c}" for s, c in rules.iter_rows())
        + f"; decision point to contact: median {np.median(leads):.1f} s (max {DECISION_LOOKBACK_SECONDS:.0f} s).",
        f"- Your choices: {_dist([r['mine']['choice'] for r in results])}.",
        f"- Candidate choices (all cases, unique): {_dist(cand_choices)}.",
        f"- Random safe pro snapshots ({len(dist_rows)}): {_dist([r['choice'] for r in dist_rows])}.",
        "",
        "## Selection check: candidates with and without contact",
        "",
        "Your decision points always lead to a contact (that is how cases are picked); candidates are any safe "
        f"moment. Pooled over all cases (a candidate counted once per case): {pooled.height} candidate rows, "
        f"{pooled['contact_tick'].is_not_null().mean():.0%} with a contact in the {CHOICE_HORIZON_SECONDS:.0f} s window.",
        "",
        "| Contact in window | Choice | n | Mean Δwp 10 s | Survived |",
        "|---|---|---|---|---|",
        *(f"| {'yes' if c else 'no'} | {ch} | {n} | {_pp(w)} | {_pct(sv)} |" for c, ch, n, w, sv in split.iter_rows()),
        "",
        "## Calibration notes",
        "",
        f"- Similar cases per decision point: median {np.median(n_cands):.0f}, min {n_cands.min()}, max {n_cands.max()} "
        f"(cap REF_K {REF_K}).",
        f"- Distance of the {REF_MIN_CASES}th nearest candidate (L1, one per demo/round/player, k = {REF_K}, "
        f"max {REF_MAX_DISTANCE}): " + (f"median {np.median(k15[np.isfinite(k15)]):.2f}, " if np.isfinite(k15).any() else "")
        + f"{int((~np.isfinite(k15)).sum())} of {len(k15)} cases had fewer than {REF_MIN_CASES} within the max "
        f"distance at the level used (L2 = position scale × {REF_L2_POS_FACTOR:g}, {GHOST_POS_SCALE * REF_L2_POS_FACTOR:.0f} u).",
        f"- mates_near in the pool (MATE_NEAR_UNITS {MATE_NEAR_UNITS:.0f}): "
        + ", ".join(f"{a}: {b / pool_df.height:.0%}" for a, b in mates.iter_rows()) + ".",
        f"- enemies_known in the pool (RADAR_MEMORY_SECONDS {RADAR_MEMORY_SECONDS:g}): "
        + ", ".join(f"{a}: {b / pool_df.height:.0%}" for a, b in known.iter_rows()) + ".",
        f"- Killer last on your team radar before the decision point (cases where it was seen this round, "
        f"{len(seen)} of {len(results)}): "
        + (", ".join(f"≤{t:g} s {np.mean(np.array(seen) <= t):.0%}" for t in (2, 5, 10, 20)) if seen else "–") + ".",
        "",
        f"## (a) Your cases ({len(shown)})",
        "",
    ]
    for k, r in enumerate(shown, 1):
        lines += case_section(k, r, map_name)
    lines += [
        f"## (b) Random decision points in pro demos ({len(sample)})",
        "",
        "Safe snapshots (same filter as the candidates) drawn at random from pro demos, then up to "
        f"{-(-len(sample) // len(ref.CHOICES))} per choice so that rare choices are checked too (the overall shares are in the "
        "summary). The choice is read with the "
        "same rules; the reference point for fall_back is the nearest alive enemy at the snapshot. Open the link, "
        "watch the next 4 s and mark whether the label matches what the player did.",
        "",
        *sample_section(sample),
        "",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out

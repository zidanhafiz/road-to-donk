"""G5 spike: run the reference module on one map and write the manual check sheet.

`road-to-donk references --spike mirage` -> output/g5_spike.md. Definitions live in references.py,
the per-case pipeline in references_match.py; this module only runs every case of the target player
on one map (keeping the candidate frames) and writes the sheet with calibration notes.

Cases: the target player's deaths by an enemy on the map (a lost duel ends in a death, so deaths
cover lost duels), each with its wp_lost from G2. The sheet lists the costliest cases first
(wp_lost >= SHEET_WP_LOST first), statistics cover every case.
Reference demos: pro demos and FACEIT demos of donk (references_match.reference_metas); L1 / L2 on the
same map, L3 on every map. For the selection check, the pool of an L1 / L2 case is classified with
the same rules (the whole pool, with and without contact); L3 pools are left out of that table (their
choices are known for contact rows only).
No player nicknames are written: players are "you", "donk" or "a player".
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import polars as pl

from road_to_donk import references as ref
from road_to_donk import references_match as rm
from road_to_donk import store
from road_to_donk.config import (
    CHOICE_HORIZON_SECONDS, DECISION_LOOKBACK_SECONDS, GHOST_POS_SCALE, HOLD_MAX_SPEED, MATE_NEAR_UNITS,
    OUTPUT_DIR, PLAYERS, RADAR_MEMORY_SECONDS, REF_K, REF_L2_POS_FACTOR, REF_MAX_DISTANCE, REF_MIN_CASES,
    REF_MIN_PER_CHOICE, REF_NO_CONTACT_SECONDS, REF_PLAYER, REF_POOL_K,
)
from road_to_donk.ghost import place_names

APP_URL = "http://127.0.0.1:8502"
SHEET_WP_LOST = 0.10  # cases with at least this wp_lost come first in the sheet
SAMPLE_SEED = 11
DIST_SAMPLE = 2000  # random safe pro snapshots classified for the overall choice distribution
SENS_DISTANCES = (REF_MAX_DISTANCE, 3.0, 3.5)  # calibration note: contact candidates at larger max distances


def replay_link(demo_id: str, round_num: int, tick: int, player: str | None, steamid: int | None = None) -> str:
    """Link to the replay. `player`: the target player whose view opens the demo; `steamid`: the
    player to watch when that is someone else (a candidate), as `follow=` (spike bug: every candidate
    link used to look like donk's)."""
    q = f"t={int(tick)}" + ("" if player in (None, "jkowi") else f"&player={player}")
    if steamid is not None and (player is None or int(steamid) != PLAYERS[player].steamid):
        q += f"&follow={int(steamid)}"
    return f"[replay]({APP_URL}/replay/{demo_id}/{round_num}?{q}) · `demo_gototick {int(tick)}`"


def pool_choices(res: dict, index: rm.RefIndex) -> pl.DataFrame:
    """The pool of an L1 / L2 case with each row's choice (same rules and reference point as the
    candidates); empty for L3."""
    pool = res["_pool"]
    if res["level"] == "L3" or pool.is_empty():
        return pl.DataFrame(schema={"choice": pl.String, "wp_delta": pl.Float64, "survived": pl.Boolean,
                                    "contact": pl.Boolean, "contact_tick": pl.Int64})
    rows = [ref.classify_choice(index.track(d), int(s), int(t), res["_ref_xy"])
            for d, s, t in pool.select("demo_id", "steamid", "tick").iter_rows()]
    return pool.select("wp_delta", "survived", "contact").with_columns(
        pl.Series("choice", [r["choice"] for r in rows], dtype=pl.String),
        pl.Series("contact_tick", [r["contact_tick"] for r in rows], dtype=pl.Int64))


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


def avoidance_text(a: dict) -> str:
    if not a["n"]:
        return "no similar spot in the pool."
    text = (f"From similar spots, pros (and donk) avoided contact in {_pct(a['share'])} of {a['n']} cases "
            f"({a['n_avoided']})")
    if a["n_avoided"]:
        text += f"; those cases: mean Δwp {_pp(a['wp_delta'])}, survival {_pct(a['survived'])}"
    if a["wp_delta_contact"] is not None:
        text += f" (with contact: {_pp(a['wp_delta_contact'])}, survival {_pct(a['survived_contact'])})"
    return text + "."


def hindsight_text(h: dict, crossfire_viewers: int) -> str:
    parts = [f"{h['unknown_enemies']} of {h['enemies_alive']} alive enemies were not on your radar at the decision point"]
    if h["unknown_enemies"]:
        parts.append(f"{h['unknown_near']} of them within 1000 u of where the contact happened")
    if h["killer_known"] is False:  # a killer on the radar is known to the player: Situation line
        parts.append("the killer was not on your radar" + (f" (last seen {h['killer_last_seen_s']:.0f} s before)"
                                                             if h["killer_last_seen_s"] is not None else " (not seen this round)"))
    if crossfire_viewers >= 2:
        parts.append(f"crossfire: {crossfire_viewers} enemies saw you in the last second before death")
    return "; ".join(parts) + "."


def agg_table(agg: list[dict]) -> list[str]:
    lines = ["| Choice | n (donk) | Share | Mean Δwp 10 s | 90% interval | Survived | Kill | Round won |",
             "|---|---|---|---|---|---|---|---|"]
    for r in agg:
        few = " · few cases" if r["few_cases"] else ""
        lines.append(f"| {r['choice']} | {r['n']} ({r['n_donk']}){few} | {_pct(r['share'])} | {_pp(r['wp_delta'])} | "
                     f"{_pp(r['ci_lo'])} .. {_pp(r['ci_hi'])} | {_pct(r['survived'])} | {_pct(r['kill'])} | "
                     f"{_pct(r['round_won'])} |")
    return lines


def examples(res: dict) -> list[str]:
    out = []
    for e in res["examples"]:
        who = "donk" if e["is_donk"] else "a player"
        where = "" if e["map"] == res["_query"]["map"] else f", {e['map']}"
        out.append(f"  - {who}, {e['source']}{where}, distance {e['distance']:.2f}, Δwp {_pp(e['wp_delta'])}: "
                   + replay_link(e["demo_id"], e["round"], e["tick"], e["replay_player"], int(e["steamid"])))
    return ["- Examples of the suggested choice that worked:", *out] if out else []


def case_section(k: int, res: dict, map_name: str) -> list[str]:
    case, q, m = res["_case"], res["_query"], res["_mine"]
    rate = 64.0
    place = place_names(f"de_{map_name}", [(q["x"], q["y"], q["z"])])[0]
    lead = (case["contact_tick"] - res["decision_tick"]) / rate
    wl = case["wp_lost"]
    cands = res["_cands"]
    lines = [
        f"### Case {k}: {case['demo_id']} round {case['round_num']}, death tick {case['death_tick']}"
        f" (wp lost {_pct(wl)}; label {case.get('label') or '–'}; tags: {', '.join(case['tags']) or 'none'})",
        "",
        f"- **Decision point:** tick {res['decision_tick']} (rule `{res['decision_rule']}`, {lead:.1f} s before contact "
        f"at tick {case['contact_tick']}) · " + replay_link(case["demo_id"], case["round_num"], res["decision_tick"], "jkowi"),
        f"- **Situation (known to you):** {situation_text(q, place)}"
        + (f"; your killer was on your team radar (last spotted {res['hindsight']['killer_last_seen_s']:.0f} s before)"
           if res["hindsight"]["killer_known"] else "") + ".",
        f"- **Your choice:** `{m['choice']}` ({choice_facts(m)}). Win probability {_pct(m['wp_t0'])} → "
        f"{_pct(m['wp_t0'] + m['wp_delta'])} 10 s later ({_pp(m['wp_delta'])}).",
        f"- **Similar cases with contact:** {res['n']} ({res['n_donk']} donk), level {res['level']}"
        + (f" (any map: {', '.join(f'{a} {b}' for a, b in cands['map'].value_counts(sort=True).iter_rows())})"
           if res["level"] == "L3" and cands.height else "")
        + (f", median distance {res['median_distance']:.2f}" if res["median_distance"] is not None else "")
        + f"; from a pool of {res['n_pool']} similar safe moments (with and without contact).",
        *(["", *agg_table(res["choices"])] if res["n"] else []),
        "",
        f"- **Avoidance (context, not a suggestion):** {avoidance_text(res['avoidance'])}",
        f"- {suggestion_text(res['suggestion'], m['choice'])}",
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
                     f"{replay_link(r['demo_id'], r['round_num'], r['tick'], r['replay_player'], r['steamid'])} | ✓/✗ |")
    return lines


def _dist(values: list[str]) -> str:
    s = pl.Series(values).value_counts().sort("count", descending=True)
    n = len(values)
    return ", ".join(f"{c} {k / n:.0%}" for c, k in s.iter_rows())


def run_spike(map_name: str = "mirage", player: str = "jkowi", n_cases: int = 20, n_sample: int = 20,
              out: Path | None = None, log=print) -> Path:
    t_load = time.perf_counter()
    metas = store.all_metas()
    index = rm.RefIndex(metas=metas, log=log)
    mine = [m for m in metas if m["map_name"].removeprefix("de_") == map_name and player in rm.target_players(m)]
    on_map = index.df.filter(pl.col("map") == map_name)
    load_s = time.perf_counter() - t_load
    n_refs = on_map["demo_id"].n_unique() if on_map.height else 0
    log(f"{len(mine)} {player} demos, {n_refs} reference demos on {map_name}")

    results = [r for m in mine for r in rm.match_cases(m, player, index, keep_frames=True)]
    for r in results:
        r["_pool_eval"] = pool_choices(r, index)
    log(f"{len(results)} cases run")
    # Calibration only: candidates with contact if the max distance were larger (L1 and L2 scales)
    sens = {}
    for md in SENS_DISTANCES:
        for lv, scale in (("L1", GHOST_POS_SCALE), ("L2", GHOST_POS_SCALE * REF_L2_POS_FACTOR)):
            sens[(md, lv)] = np.array([
                index.pool.nearest(r["_query"], k=REF_POOL_K, max_distance=md, pos_scale=scale, contact_only=True,
                                   exclude_demo=r["_case"]["demo_id"]).height for r in results])

    # Random safe pro snapshots: (b) sample and the overall choice distribution
    pro = on_map.filter(pl.col("source") == "pro")
    picks = pro.sample(n=min(DIST_SAMPLE, pro.height), seed=SAMPLE_SEED)
    donk = PLAYERS[REF_PLAYER].steamid
    dist_rows = []
    for c in picks.iter_rows(named=True):
        e = ref.classify_choice(index.track(c["demo_id"]), int(c["steamid"]), int(c["tick"]))
        dist_rows.append({**{k: c[k] for k in ("demo_id", "round_num", "tick", "side", "steamid")},
                          "is_donk": int(c["steamid"]) == donk,
                          "replay_player": rm.replay_player(index.metas[c["demo_id"]]), **e})
    # (b) stratified: up to n_sample / len(CHOICES) per choice (rounded up), so rare choices get checked too
    per = -(-n_sample // len(ref.CHOICES))
    sample = [r for c in ref.CHOICES for r in [x for x in dist_rows if x["choice"] == c][:per]][:n_sample + len(ref.CHOICES)]

    md = write_sheet(results, sample, dist_rows, on_map, map_name, n_cases, load_s, n_refs, len(mine), out, sens)
    log(f"{md} written")
    return md


def write_sheet(results, sample, dist_rows, pool_df, map_name, n_cases, load_s, n_refs, n_mine, out, sens) -> Path:
    out = out or OUTPUT_DIR / "g5_spike.md"
    ordered = sorted(results, key=lambda r: -(r["_case"]["wp_lost"] or 0))  # wp lost >= SHEET_WP_LOST come first
    shown = ordered[:n_cases]
    shown += [r for r in ordered[n_cases:] if r["suggestion"]["status"] == "suggest"]  # every suggestion gets checked
    status = pl.Series([r["suggestion"]["status"] for r in results]).value_counts().sort("count", descending=True)
    levels = pl.Series("level", [r["level"] for r in results]).value_counts()
    secs = np.array([r["seconds"] for r in results]) * 1000
    key = ["demo_id", "round_num", "tick", "steamid", "choice"]
    cand_choices = pl.concat([r["_cands"].select(key) for r in results if r["n"]]).unique()["choice"].to_list()
    rules = pl.Series([r["decision_rule"] for r in results]).value_counts().sort("count", descending=True)
    evals = [r["_pool_eval"] for r in results if r["_pool_eval"].height]
    pooled = pl.concat(evals, how="vertical_relaxed")
    split = (pooled.group_by("contact", "choice")
             .agg(pl.len().alias("n"), pl.col("wp_delta").mean(), pl.col("survived").mean())
             .sort("contact", "n", descending=[True, True]))
    n_cands = np.array([r["n"] for r in results])
    n_pool = np.array([r["n_pool"] for r in results])
    mismatch = int((pooled["contact"] != pooled["contact_tick"].is_not_null()).sum())
    own_no_contact = sum(r["_mine"]["contact_tick"] is None for r in results)
    avoid = np.array([r["avoidance"]["share"] for r in results if r["avoidance"]["share"] is not None])
    dist_contact = [r["choice"] for r in dist_rows if r["contact_tick"] is not None]
    sens_lines = [f"  - max distance {md:g}: " + ", ".join(
        f"{lv} {int((sens[(md, lv)] >= REF_MIN_CASES).sum())} of {len(results)} (median {np.median(sens[(md, lv)]):.0f})"
        for lv in ("L1", "L2")) for md in SENS_DISTANCES]
    leads = np.array([(r["contact_tick"] - r["decision_tick"]) / 64.0 for r in results])
    k15 = []
    for r in results:
        dist = r["_cands"]["distance"].to_numpy() if r["n"] and r["level"] != "L3" else np.zeros(0)
        k15.append(dist[REF_MIN_CASES - 1] if len(dist) >= REF_MIN_CASES else np.inf)
    k15 = np.array(k15)
    seen = [r["hindsight"]["killer_last_seen_s"] for r in results if r["hindsight"]["killer_last_seen_s"] is not None]
    mates = pool_df["mates_near"].value_counts().sort("mates_near")
    known = pool_df["enemies_known"].value_counts().sort("enemies_known")
    n_l3 = sum(r["level"] == "L3" for r in results)
    lines = [
        f"# G5 spike: decision points and pro references ({map_name.capitalize()})",
        "",
        "_Generated by `road-to-donk references --spike " + map_name + "`. Definitions: `references.py`; "
        "per-case pipeline: `references_match.py`; constants: `config.py` (block Phase 7 G5). Manual check sheet: "
        "mark ✓/✗ per line._",
        "",
        "Reading guide: *Δwp* = change of your team's win probability (G2) from the decision point over the next "
        "10 s; *pp* = percentage points. Choices are read from the next "
        f"{CHOICE_HORIZON_SECONDS:.0f} s with the rules in `references.py`. The suggestion is an empirical reference "
        "(what usually worked for similar situations in pro / donk demos), not a correct answer: pros have "
        "communication and sound that the demo does not show. The hindsight line uses information you did not have.",
        "",
        "The per-choice table compares only similar pro / donk moments that **also led to a contact** in the "
        f"{CHOICE_HORIZON_SECONDS:.0f} s window, like yours (the question is \"how to take this fight\"). The avoidance "
        "line beside it is context: how often pros at similar spots had no contact at all, and how that went. It never "
        f"produces a suggestion. Choices with fewer than {REF_MIN_PER_CHOICE} cases are marked *few cases* and are never "
        "suggested. Level L3 (when L2 has too few cases with contact) matches the situation on every map, without "
        "the position.",
        "",
        "## Summary",
        "",
        f"- Demos: {n_mine} of yours, {n_refs} reference demos (pro + donk FACEIT) on {map_name} "
        f"({len({m for m in pool_df['demo_id'].unique()}) if pool_df.height else 0} with safe snapshots; L3 searches all "
        "reference demos of every map). Your own demo is never a candidate.",
        f"- Candidate snapshots: {pool_df.height} safe snapshots on {map_name} (speed < {HOLD_MAX_SPEED:.0f} u/s, no own "
        f"contact in {REF_NO_CONTACT_SECONDS} s), {pool_df['contact'].mean():.0%} with a contact in the choice window. "
        f"Loading every reference pool: {load_s:.1f} s (once).",
        f"- Cases: {len(results)} deaths by an enemy (a lost duel ends in a death). Sheet shows {len(shown)}: "
        f"the {min(n_cases, len(results))} with the most wp lost, then every other case with a suggestion.",
        f"- Result: " + ", ".join(f"{s} {c}" for s, c in status.iter_rows()) + "; levels "
        + ", ".join(f"{lv} {c}" for lv, c in levels.sort("level").iter_rows()) + ".",
        f"- Query time per case (NN + choices of the candidates with contact + bootstrap, data loaded): median "
        f"{np.median(secs):.0f} ms, max {secs.max():.0f} ms.",
        f"- Decision rule used: " + ", ".join(f"{s} {c}" for s, c in rules.iter_rows())
        + f"; decision point to contact: median {np.median(leads):.1f} s (max {DECISION_LOOKBACK_SECONDS:.0f} s).",
        f"- Your choices: {_dist([r['_mine']['choice'] for r in results])} ({own_no_contact} of {len(results)} without "
        f"a contact in your own {CHOICE_HORIZON_SECONDS:.0f} s window: the flag contact came later).",
        f"- Candidate choices with contact (all cases, unique): {_dist(cand_choices)}.",
        f"- Random safe pro snapshots ({len(dist_rows)}): {_dist([r['choice'] for r in dist_rows])}; "
        f"those with contact ({len(dist_contact)}): {_dist(dist_contact)}.",
        f"- Avoidance share (pool without contact) per case: median {np.median(avoid):.0%}, "
        f"range {avoid.min():.0%} .. {avoid.max():.0%}.",
        f"- Contact check: precomputed contact (`contact_in_window`) vs the classified window: {mismatch} mismatches "
        f"in {pooled.height} pool rows (L1 / L2 cases).",
        "",
        "## Selection check: pool with and without contact",
        "",
        f"Pooled over the {len(results) - n_l3} L1 / L2 cases (a candidate counted once per case): "
        f"{pooled.height} pool rows, {pooled['contact'].mean():.0%} with a contact in the "
        f"{CHOICE_HORIZON_SECONDS:.0f} s window. Only the rows with contact enter the per-choice tables.",
        "",
        "| Contact in window | Choice | n | Mean Δwp 10 s | Survived |",
        "|---|---|---|---|---|",
        *(f"| {'yes' if c else 'no'} | {ch} | {n} | {_pp(w)} | {_pct(sv)} |" for c, ch, n, w, sv in split.iter_rows()),
        "",
        "## Calibration notes",
        "",
        f"- Pool per decision point (within max distance {REF_MAX_DISTANCE}, cap REF_POOL_K {REF_POOL_K}): median "
        f"{np.median(n_pool):.0f}, min {n_pool.min()}, max {n_pool.max()}; {int((n_pool >= REF_POOL_K).sum())} cases "
        "hit the cap.",
        f"- Similar cases with contact per decision point: median {np.median(n_cands):.0f}, min {n_cands.min()}, "
        f"max {n_cands.max()} (cap REF_K {REF_K}).",
        f"- Distance of the {REF_MIN_CASES}th nearest candidate with contact (one per demo/round/player, "
        f"max {REF_MAX_DISTANCE}): " + (f"median {np.median(k15[np.isfinite(k15)]):.2f}, " if np.isfinite(k15).any() else "")
        + f"{int((~np.isfinite(k15)).sum())} of {len(k15)} cases had fewer than {REF_MIN_CASES} within the max "
        f"distance at L1 / L2 (L2 = position scale × {REF_L2_POS_FACTOR:g}, {GHOST_POS_SCALE * REF_L2_POS_FACTOR:.0f} u); "
        f"{n_l3} of them went to L3.",
        f"- Cases with ≥ {REF_MIN_CASES} candidates with contact if the max distance were larger (calibration only; "
        "median candidates with contact in brackets):",
        *sens_lines,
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
        "same rules; the reference point for fall_back and advance is the nearest alive enemy at the snapshot "
        "(hindsight, only to label the choice). Open the link, follow the player given by `follow=` (steamid), "
        "watch the next 4 s and mark whether the label matches what the player did.",
        "",
        *sample_section(sample),
        "",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out

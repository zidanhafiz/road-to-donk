"""References per match (Phase 7 G5 module): each death of a target player, compared with similar
situations of donk and other pros. Definitions: references.py; constants: config.py (G5 block).

CASES
  Every death by an enemy (deaths_<player>: kill_type "enemy", not after the round end) of each target
  player of a demo (moments.demo_players) except REF_PLAYER: donk is the reference, his own deaths are
  not cases. Each case carries its G3 moment (the death moment of the same round and tick):
  moment_idx, label, wp_before, wp_after, wp_lost, so G9b can pick the mistake / blunder ones.

REFERENCE DEMOS
  Current demos of REF_SOURCES (pro) and current demos where REF_PLAYER's ingest is done (his FACEIT
  demos), every map. Candidates of a case: L1 / L2 the reference demos of the case's map, L3 all of
  them; never the case's own demo.

REFERENCE POOL (per reference demo, cached as references_pool.parquet next to its tables)
  The demo's safe snapshots (references.safe) of players in its track, with
    contact    a contact in the choice window (references.contact_in_window)
    choice_l3  the choice classified on its own (reference point: nearest alive enemy at the snapshot),
               contact rows only; the L3 choice, which does not depend on the query
    survived, kill, round_won   references.outcomes
  None of it depends on the win probability table, which changes with every ingest: wp_t0 and wp_delta
  (references.outcomes, from winprob.eval_bar) are added when the pool is loaded (RefIndex).
  Stale when REFERENCES_VERSION differs or ticks / snapshots / kills / rounds of the demo are newer.

PER CASE (`run_case`)
  decision point (references.decision_point on the player's snapshots) -> query snapshot ->
  Pool.similar (L1 / L2 / L3, own demo excluded) -> choices of the candidates with contact (L1 / L2:
  classify_choice with the query's contact point as reference point, on the candidate demo's track;
  L3: choice_l3) -> aggregate, suggest, examples -> avoidance over the pool -> hindsight -> text items
  (review_text.case_items). The player's own choice and outcome use the same rules.

CACHE (per match and player: data/parsed/<demo_id>/references_<player>.json)
  {"references_version", "demo_id", "player", "map", "ref_demos", "seconds", "cases": [...]}.
  Built lazily (load_references) or with `road-to-donk references [--demo ID] [--force]`. Stale when
  REFERENCES_VERSION differs, the set of reference demos changed, or an input is newer than the file:
  the demo's snapshots, ticks, kills, deaths, engagements and moments of the player; the win
  probability table; ticks and snapshots of every reference demo.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from road_to_donk import moments, snapshots, store, winprob
from road_to_donk import references as ref
from road_to_donk.config import PLAYERS, REF_PLAYER, REF_SAMPLE_STEP, REF_SOURCES, REFERENCES_VERSION, WINPROB_PATH
from road_to_donk.ghost import place_names

POOL_FILE = "references_pool.parquet"
SIDE = {"counter-terrorist": "CT", "terrorist": "T"}
KILL_COLS = ["tick", "attacker_steamid", "victim_steamid", "attacker_side", "victim_side"]
POOL_COLS = ["demo_id", "round_num", "tick", "steamid", "side", "source", "map", "x", "y", "z", "speed", "clock",
             "bomb_planted", "alive_own", "alive_enemy", "team_equip", *ref.UTIL, "mates_near", "enemies_known"]
SITUATION = ["x", "y", "z", "speed", "clock", "since_plant", "alive_own", "alive_enemy", "team_equip", *ref.UTIL,
             "mates_near", "enemies_known", "known_enemy_dist", "since_contact"]


def _r(v, nd: int = 4):
    """A JSON number: None, int, or a float rounded to nd decimals (NaN -> None)."""
    if v is None:
        return None
    v = float(v)
    return None if np.isnan(v) else round(v, nd)


# --- Demos ---------------------------------------------------------------------------------------

def reference_metas(metas: list[dict] | None = None) -> list[dict]:
    """Reference demos (module docstring, REFERENCE DEMOS)."""
    metas = store.all_metas() if metas is None else metas
    return [m for m in metas if store.is_current(m)
            and (m["source"] in REF_SOURCES or REF_PLAYER in m.get("players_done", []))]


def target_players(meta: dict) -> list[str]:
    """Players of a demo that get cases: its target players except the reference player."""
    return [p for p in moments.demo_players(meta) if p != REF_PLAYER]


def _map(meta: dict) -> str:
    return meta["map_name"].removeprefix("de_")


def replay_player(meta: dict) -> str | None:
    """The target player whose view opens the replay of this demo (the replay needs one); the
    example's own steamid is a separate field, since most candidates are other players."""
    return next((p for p in meta.get("players_done", []) if p in PLAYERS), None)


def _kills(d: Path) -> pl.DataFrame:
    return pl.read_parquet(d / "kills.parquet", columns=KILL_COLS).with_columns(
        pl.col("attacker_side").replace_strict(SIDE, default=None),
        pl.col("victim_side").replace_strict(SIDE, default=None))


def _winner(d: Path) -> dict[int, int]:
    rounds = pl.read_parquet(d / "rounds.parquet", columns=["round_num", "winner"])
    return {int(r): int(w) if w is not None else 0 for r, w in rounds.iter_rows()}


def load_track(meta: dict) -> ref.Track:
    d = store.demo_dir(meta["demo_id"])
    ticks = (pl.scan_parquet(d / "ticks.parquet").select(ref.TRACK_COLS)
             .filter(pl.col("tick") % REF_SAMPLE_STEP == 0).collect())
    slots = {int(k): int(v) for k, v in meta["slots"].items()}
    return ref.build_track(ticks, slots, float(meta["tick_rate"]))


@dataclass
class DemoData:
    """What a case needs of its own demo: track, eval-bar steps, kills, damages, round winners."""

    meta: dict
    track: ref.Track
    steps: pl.DataFrame  # eval-bar steps (round_num, tick, wp_ct), incl. round_end
    kills: pl.DataFrame
    damages: pl.DataFrame
    winner: dict[int, int]  # round -> winning team_num


def load_demo(meta: dict, table: pl.DataFrame) -> DemoData:
    d = store.demo_dir(meta["demo_id"])
    damages = pl.read_parquet(d / "damages.parquet", columns=[*KILL_COLS, "dmg_health"]).with_columns(
        pl.col("attacker_side").replace_strict(SIDE, default=None),
        pl.col("victim_side").replace_strict(SIDE, default=None))
    return DemoData(meta, load_track(meta), winprob.eval_bar(meta["demo_id"], table).select("round_num", "tick", "wp_ct"),
                    _kills(d), damages, _winner(d))


def evaluate(dd: DemoData, steamid: int, side: str, t0: int, round_num: int, ref_xy) -> dict:
    """Choice and outcome of one player at one decision tick (references.classify_choice + outcome)."""
    c = ref.classify_choice(dd.track, steamid, t0, ref_xy)
    rk = (pl.col("tick") >= t0 - 1) & (pl.col("tick") <= t0 + 20 * dd.track.tick_rate)
    o = ref.outcome(steps=dd.steps.filter(pl.col("round_num") == round_num), kills=dd.kills.filter(rk),
                    damages=dd.damages.filter(rk), steamid=steamid, side=side, t0=t0,
                    tick_rate=dd.track.tick_rate, round_won=dd.winner.get(round_num) == (3 if side == "CT" else 2))
    return {**c, **o}


# --- Reference pool (per reference demo, cached) -------------------------------------------------

def _pool_path(demo_id: str) -> Path:
    return store.demo_dir(demo_id) / POOL_FILE


def _pool_inputs(demo_id: str) -> list[Path]:
    d = store.demo_dir(demo_id)
    return [d / "ticks.parquet", d / snapshots.FILE, d / "kills.parquet", d / "rounds.parquet"]


def _newer(paths: list[Path], mtime: float) -> bool:
    return any(p.exists() and p.stat().st_mtime > mtime for p in paths)


def pool_is_fresh(demo_id: str) -> bool:
    f = _pool_path(demo_id)
    if not f.exists() or _newer(_pool_inputs(demo_id), f.stat().st_mtime):
        return False
    v = pl.read_parquet(f, columns=["references_version"], n_rows=1)
    return v.is_empty() or int(v["references_version"][0]) == REFERENCES_VERSION


def build_pool(meta: dict, track: ref.Track | None = None) -> pl.DataFrame:
    """The reference pool of one demo (module docstring); written to references_pool.parquet."""
    demo_id = meta["demo_id"]
    d = store.demo_dir(demo_id)
    track = track or load_track(meta)
    safe = ref.safe(snapshots.load_snapshots(demo_id)).select(POOL_COLS)
    safe = safe.filter(pl.Series(np.isin(safe["steamid"].to_numpy().astype(np.uint64), track.players)))
    contact = ref.contact_in_window(track, safe["steamid"].to_numpy(), safe["tick"].to_numpy())
    safe = safe.with_columns(pl.Series("contact", contact))
    choice = [None] * safe.height
    for i in np.flatnonzero(contact):
        choice[i] = ref.classify_choice(track, int(safe["steamid"][int(i)]), int(safe["tick"][int(i)]))["choice"]
    safe = safe.with_columns(pl.Series("choice_l3", choice, dtype=pl.String))
    out = ref.fight_outcomes(safe, kills=_kills(d), winner=_winner(d), tick_rate=float(meta["tick_rate"]))
    out = out.with_columns(pl.lit(REFERENCES_VERSION, pl.Int16).alias("references_version"))
    out.write_parquet(_pool_path(demo_id))
    return out


def load_pool(meta: dict) -> pl.DataFrame:
    """The reference pool of one demo, from cache; built on first read or when stale."""
    return pl.read_parquet(_pool_path(meta["demo_id"])) if pool_is_fresh(meta["demo_id"]) else build_pool(meta)


class RefIndex:
    """Every reference demo's pool with win probability, searchable (references.Pool); tracks on demand.

    `metas`: all stored metas (default: store.all_metas()); `table`: the win probability table.
    """

    def __init__(self, table: pl.DataFrame | None = None, metas: list[dict] | None = None, log=None):
        t0 = time.perf_counter()
        self.table = winprob.load_table() if table is None else table
        self.metas = {m["demo_id"]: m for m in reference_metas(metas)}
        parts = []
        for demo_id, m in self.metas.items():
            p = load_pool(m)
            steps = winprob.eval_bar(demo_id, self.table).select("round_num", "tick", "wp_ct")
            p = ref.wp_change(p, steps=steps, tick_rate=float(m["tick_rate"]))
            parts.append(p.filter(pl.col("wp_delta").is_not_null()))
        self.df = pl.concat(parts, how="vertical_relaxed") if parts else pl.DataFrame()
        self.pool = ref.Pool(self.df)
        self._tracks: dict[str, ref.Track] = {}
        self.seconds = time.perf_counter() - t0
        if log:
            log(f"{len(self.metas)} reference demos, {self.df.height} safe snapshots "
                f"({self.df['contact'].mean():.0%} with contact) loaded in {self.seconds:.1f} s"
                if self.df.height else "no reference demos")

    @property
    def ids(self) -> list[str]:
        return sorted(self.metas)

    def track(self, demo_id: str) -> ref.Track:
        if demo_id not in self._tracks:
            self._tracks[demo_id] = load_track(self.metas[demo_id])
        return self._tracks[demo_id]

    def keep_tracks(self, map_name: str) -> None:
        """Free the tracks of other maps (a run goes map by map)."""
        for demo_id in [d for d in self._tracks if _map(self.metas[d]) != map_name]:
            del self._tracks[demo_id]


# --- Cases ---------------------------------------------------------------------------------------

def player_cases(meta: dict, player: str) -> pl.DataFrame:
    """Deaths by an enemy of the player in one demo, with contact tick and the G3 death moment."""
    d = store.demo_dir(meta["demo_id"])
    deaths = pl.read_parquet(d / f"deaths_{player}.parquet").filter(
        (pl.col("kill_type") == "enemy") & ~pl.col("after_round_end"))
    deaths = deaths.with_columns(pl.col("death_tick").cast(pl.Int64), pl.col("round_num").cast(pl.Int64))
    m = (moments.load_moments(meta["demo_id"], player).filter(pl.col("type") == "death")
         .select(pl.col("round_num").cast(pl.Int64), pl.col("tick").cast(pl.Int64).alias("death_tick"),
                 "moment_idx", "label", "wp_before", "wp_after", "wp_lost")
         .unique(["round_num", "death_tick"], keep="first"))
    deaths = deaths.join(m, on=["round_num", "death_tick"], how="left")
    return deaths.with_columns(pl.struct("death_tick", "first_seen_tick", "killer_first_seen_tick").map_elements(
        lambda r: ref.contact_tick_of_death(r["death_tick"], r["first_seen_tick"], r["killer_first_seen_tick"]),
        return_dtype=pl.Int64).alias("contact_tick")).sort("round_num", "death_tick")


def _pos(tr: ref.Track, steamid: int, tick: int) -> np.ndarray:
    p, i = tr.col(steamid), tr.index(tick)
    while i > 0 and not tr.alive[i, p]:
        i -= 1
    return np.array([tr.x[i, p], tr.y[i, p]], dtype=np.float64)


CAND_COLS = ["demo_id", "round_num", "tick", "steamid", "source", "map", "distance", "contact", "choice",
             "contact_tick", "wp_delta", "survived", "kill", "round_won", "is_donk"]


def classify_candidates(frame: pl.DataFrame, index: RefIndex, level: str, ref_xy) -> pl.DataFrame:
    """Candidates with their choice (module docstring, PER CASE) and is_donk.

    L3 (and every row of another map than the reference point's) takes choice_l3; contact_tick is
    then null for L3 rows, whose contact is the precomputed `contact` column.
    """
    donk = PLAYERS[REF_PLAYER].steamid
    if frame.is_empty():
        return pl.DataFrame(schema={c: pl.Float64 for c in CAND_COLS})
    if level == "L3":
        choice, ctick = frame["choice_l3"].to_list(), [None] * frame.height
    else:
        choice, ctick = [], []
        for r in frame.select("demo_id", "steamid", "tick").iter_rows():
            c = ref.classify_choice(index.track(r[0]), int(r[1]), int(r[2]), ref_xy)
            choice.append(c["choice"])
            ctick.append(c["contact_tick"])
    return frame.with_columns(pl.Series("choice", choice, dtype=pl.String),
                              pl.Series("contact_tick", ctick, dtype=pl.Int64),
                              (pl.col("steamid").cast(pl.UInt64) == donk).alias("is_donk")).select(CAND_COLS)


def situation(q: dict, map_name: str) -> dict:
    """The query snapshot as numbers (only what the player knew; see snapshots.py)."""
    out = {k: _r(q.get(k), 2) for k in SITUATION}
    for k in ("alive_own", "alive_enemy", *ref.UTIL, "mates_near", "enemies_known"):
        out[k] = int(q[k])
    out["side"] = q["side"]
    out["bomb_planted"] = bool(q["bomb_planted"])
    out["place"] = place_names(f"de_{map_name}", [(q["x"], q["y"], q["z"])])[0]
    return out


def run_case(case: dict, own_snaps: pl.DataFrame, own: DemoData, index: RefIndex, steamid: int,
             *, keep_frames: bool = False) -> dict | None:
    """One case (module docstring, PER CASE): a JSON-able dict. None when no snapshot lies before the
    contact. `keep_frames`: also return the candidate frames and the query (`_cands`, `_pool`,
    `_query`; for the spike sheet, never cached)."""
    from road_to_donk import review_text as rt

    t_start = time.perf_counter()
    meta = own.meta
    rate = own.track.tick_rate
    series = own_snaps.filter((pl.col("round_num") == case["round_num"]) & (pl.col("steamid") == steamid)).sort("tick")
    dp = ref.decision_point(series["tick"].to_numpy(), series["speed"].to_numpy(), case["contact_tick"], rate)
    if dp is None:
        return None
    query = series.row(dp[0], named=True)
    t0, rn, side = int(query["tick"]), int(case["round_num"]), query["side"]
    ref_xy = _pos(own.track, steamid, case["contact_tick"])
    mine = evaluate(own, steamid, side, t0, rn, ref_xy)
    hit, pool_df, level = index.pool.similar(query, exclude_demo=meta["demo_id"])
    cands = classify_candidates(hit, index, level, ref_xy)
    agg = ref.aggregate(cands)
    sug = ref.suggest(cands, mine["choice"])
    ex = ref.examples(cands, sug)
    killer = case.get("killer_steamid")
    hs = ref.hindsight(own.track, steamid, t0, case["contact_tick"], int(killer) if killer is not None else None)
    out = {
        "round": rn, "death_tick": int(case["death_tick"]),
        "moment_idx": None if case.get("moment_idx") is None else int(case["moment_idx"]),
        "label": case.get("label"),
        "wp_before": _r(case.get("wp_before")), "wp_after": _r(case.get("wp_after")), "wp_lost": _r(case.get("wp_lost")),
        "tags": list(case.get("tags") or []),
        "killer_steamid": None if killer is None else str(int(killer)),
        "contact_tick": int(case["contact_tick"]), "decision_tick": t0, "decision_rule": dp[1],
        "lead_s": _r((case["contact_tick"] - t0) / rate, 2),
        "situation": situation(query, _map(meta)),
        "own": {"choice": mine["choice"], "wp_t0": _r(mine["wp_t0"]), "wp_delta": _r(mine["wp_delta"]),
                "survived": bool(mine["survived"]), "kill": bool(mine["kill"]), "damage": int(mine["damage"]),
                "round_won": bool(mine["round_won"]), "contact_tick": mine["contact_tick"],
                "displacement": _r(mine["displacement"], 1), "thrown": bool(mine["thrown"]),
                "ref_change": _r(mine["ref_change"], 1), "speed_at_contact": _r(mine["speed_at_contact"], 1),
                "mate_contact": mine["mate_contact"], "mate_close": mine["mate_close"]},
        "level": level, "n": cands.height, "n_donk": int(cands["is_donk"].sum()) if cands.height else 0,
        "n_pool": pool_df.height,
        "median_distance": _r(cands["distance"].median(), 3) if cands.height else None,
        "choices": [{**{k: _r(v) if isinstance(v, float) else v for k, v in r.items()}} for r in agg.to_dicts()],
        "avoidance": {k: _r(v) if isinstance(v, float) else v for k, v in ref.avoidance(pool_df).items()},
        "suggestion": {"status": sug["status"], "n": sug["n"], "best": sug["best"], "against": sug["against"],
                       "diff": _r(sug["diff"]), "diff_ci": [_r(x) for x in sug["diff_ci"]] if sug["diff_ci"] else None},
        "examples": [{"demo_id": e["demo_id"], "round": int(e["round_num"]), "tick": int(e["tick"]),
                      "steamid": str(int(e["steamid"])), "is_donk": bool(e["is_donk"]), "source": e["source"],
                      "map": e["map"], "distance": _r(e["distance"], 3), "wp_delta": _r(e["wp_delta"]),
                      "choice": e["choice"], "replay_player": replay_player(index.metas[e["demo_id"]])}
                     for e in ex.iter_rows(named=True)],
        "hindsight": {k: (_r(v, 2) if isinstance(v, float) else (bool(v) if isinstance(v, (bool, np.bool_)) else v))
                      for k, v in hs.items()},
    }
    out["items"] = rt.case_items(out)
    out["seconds"] = _r(time.perf_counter() - t_start, 3)
    if keep_frames:
        out.update(_cands=cands, _pool=pool_df, _query=query, _mine=mine, _case=case, _ref_xy=ref_xy)
    return out


def match_cases(meta: dict, player: str, index: RefIndex, *, keep_frames: bool = False) -> list[dict]:
    """Every case of one player in one demo."""
    sid = PLAYERS[player].steamid
    own = load_demo(meta, index.table)
    snaps = snapshots.load_snapshots(meta["demo_id"])
    out = []
    for case in player_cases(meta, player).iter_rows(named=True):
        r = run_case(case, snaps, own, index, sid, keep_frames=keep_frames)
        if r:
            out.append(r)
    return out


# --- Cache ---------------------------------------------------------------------------------------

def _path(demo_id: str, player: str) -> Path:
    return store.demo_dir(demo_id) / f"references_{player}.json"


def _inputs(demo_id: str, player: str, ref_ids: list[str]) -> list[Path]:
    d = store.demo_dir(demo_id)
    own = [d / snapshots.FILE, d / "ticks.parquet", d / "kills.parquet", d / f"deaths_{player}.parquet",
           d / f"engagements_{player}.parquet", d / f"moments_{player}.parquet", WINPROB_PATH]
    refs = [store.demo_dir(r) / f for r in ref_ids for f in ("ticks.parquet", snapshots.FILE)]
    return own + refs


def _ref_ids(demo_id: str, metas: list[dict] | None = None) -> list[str]:
    return sorted(m["demo_id"] for m in reference_metas(metas) if m["demo_id"] != demo_id)


def is_fresh(demo_id: str, player: str, metas: list[dict] | None = None) -> bool:
    """Cache is valid (module docstring, CACHE)."""
    f = _path(demo_id, player)
    if not f.exists():
        return False
    ids = _ref_ids(demo_id, metas)
    if _newer(_inputs(demo_id, player, ids), f.stat().st_mtime):
        return False
    try:
        head = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return head.get("references_version") == REFERENCES_VERSION and head.get("ref_demos") == ids


def build_for_match(meta: dict, player: str, index: RefIndex | None = None) -> dict:
    """Build and write references_<player>.json for one demo."""
    t0 = time.perf_counter()
    index = index or RefIndex()
    cases = match_cases(meta, player, index)
    doc = {"references_version": REFERENCES_VERSION, "demo_id": meta["demo_id"], "player": player,
           "map": _map(meta), "ref_demos": [d for d in index.ids if d != meta["demo_id"]],
           "seconds": round(time.perf_counter() - t0, 2), "cases": cases}
    _path(meta["demo_id"], player).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return doc


_build_lock = threading.Lock()


def load_references(demo_id: str, player: str) -> dict:
    """References of one match and player, from cache; built when missing or stale (slow: seconds).
    The text items are made again on every read (cheap), so a changed template never needs a rebuild."""
    from road_to_donk import review_text as rt

    if is_fresh(demo_id, player):
        doc = json.loads(_path(demo_id, player).read_text(encoding="utf-8"))
    else:
        with _build_lock:  # the match page and the replay may ask at once: build once
            if is_fresh(demo_id, player):
                doc = json.loads(_path(demo_id, player).read_text(encoding="utf-8"))
            else:
                doc = build_for_match(store.read_meta(demo_id), player)
    for c in doc["cases"]:
        c["items"] = rt.case_items(c)
    return doc


def cached_references(demo_id: str, player: str) -> tuple[dict | None, str]:
    """References of one match from a fresh cache only, never built (fast: for pages that must not
    wait). Returns (document with text items, "fresh"), or (None, "missing" | "stale")."""
    from road_to_donk import review_text as rt

    f = _path(demo_id, player)
    if not f.exists():
        return None, "missing"
    if not is_fresh(demo_id, player):
        return None, "stale"
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # being written by a build right now
        return None, "stale"
    for c in doc["cases"]:
        c["items"] = rt.case_items(c)
    return doc, "fresh"


def find_case(doc: dict, round_num: int, death_tick: int) -> dict | None:
    """The case of one death (round and death tick) in a load_references document."""
    return next((c for c in doc["cases"] if c["round"] == round_num and c["death_tick"] == death_tick), None)


def build_all(force: bool = False, demo_ids: list[str] | None = None, log=print) -> list[dict]:
    """Build the cache for every demo with a target player (other than REF_PLAYER), map by map.
    `demo_ids`: only these (prefixes allowed). Returns one stats row per built match."""
    metas = store.all_metas()
    todo = [(m, p) for m in metas for p in target_players(m)
            if demo_ids is None or any(m["demo_id"].startswith(x) for x in demo_ids)]
    todo = [(m, p) for m, p in todo if force or not is_fresh(m["demo_id"], p, metas)]
    if not todo:
        log("references: every match is current")
        return []
    index = RefIndex(metas=metas, log=log)
    stats = []
    for m, p in sorted(todo, key=lambda x: (_map(x[0]), x[0]["demo_id"])):
        index.keep_tracks(_map(m))
        doc = build_for_match(m, p, index)
        stats.append(match_stats(doc))
        log(f"{m['demo_id']} {p} {doc['map']}: {len(doc['cases'])} cases in {doc['seconds']} s")
    return stats


def match_stats(doc: dict) -> dict:
    cases = doc["cases"]
    count = lambda key, vals: {v: sum(1 for c in cases if key(c) == v) for v in vals}  # noqa: E731
    return {"demo_id": doc["demo_id"], "player": doc["player"], "map": doc["map"], "cases": len(cases),
            **count(lambda c: c["suggestion"]["status"], ("suggest", "no_clear", "not_enough")),
            **count(lambda c: c["level"], ref.LEVELS),
            "n": [c["n"] for c in cases], "seconds": doc["seconds"]}


def summary_table(stats: list[dict]) -> str:
    """Per map: cases, suggestion statuses, levels, median candidates with contact, build time per match."""
    if not stats:
        return ""
    rows = ["| Map | Matches | Cases | suggest | no_clear | not_enough | L1 | L2 | L3 | Median n | s per match |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    by_map: dict[str, list[dict]] = {}
    for s in stats:
        by_map.setdefault(s["map"], []).append(s)
    for name, ss in sorted(by_map.items()):
        tot = lambda k: sum(s[k] for s in ss)  # noqa: E731
        n = [x for s in ss for x in s["n"]]
        rows.append(f"| {name} | {len(ss)} | {tot('cases')} | {tot('suggest')} | {tot('no_clear')} | "
                    f"{tot('not_enough')} | {tot('L1')} | {tot('L2')} | {tot('L3')} | "
                    f"{np.median(n) if n else 0:.0f} | {np.mean([s['seconds'] for s in ss]):.1f} |")
    return "\n".join(rows)

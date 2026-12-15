"""References (Phase 7 G5): decision point, similar situations, choice, outcome, aggregation.

Core definitions. The per-match runner and its cache are in references_match.py
(`road-to-donk references`), the calibration sheet in references_spike.py
(`road-to-donk references --spike mirage`). Constants: config.py, block
`# --- Phase 7 G5: references ---`. Everything is rules and counts: no model.

DECISION POINT
  For a contact of the player (a death or a lost duel) at `contact_tick`: the last G1 snapshot of the
  player in [contact - DECISION_LOOKBACK_SECONDS, contact - DECISION_MIN_LEAD_SECONDS] with speed
  < HOLD_MAX_SPEED (rule "still"). The minimum lead skips the counter-strafe at the end of a peek.
  If there is none: the last snapshot at or before contact - DECISION_FALLBACK_SECONDS ("fallback"), or
  the first snapshot of the round when the contact came sooner than that ("earliest").
  The 2 Hz snapshot grid is used, not every tick, so the situation is exactly one G1 row, the same kind
  of row as the candidates.
  contact_tick of a death = the earlier of the player's first_seen_tick of the killer (ray-cast) and the
  killer's first sight of the player (killer_first_seen_tick); the death tick when neither exists.

SITUATION
  The player's snapshot at the decision point: only information the player had (see snapshots.py).

CANDIDATES
  Snapshots of every player in the reference demos with the same map, side and bomb status, that are
  "safe and not committed" like a decision point: speed < HOLD_MAX_SPEED and no own contact in the last
  REF_NO_CONTACT_SECONDS (since_contact null or >= that). Snapshots of the query's own demo are never
  candidates (`exclude_demo`).
  Distance: Euclidean on scaled features (the ghost scales):
    x, y / pos_scale; z * GHOST_Z_WEIGHT / pos_scale; clock / GHOST_TIME_SCALE;
    alive_own, alive_enemy / GHOST_ALIVE_SCALE; team_equip / GHOST_EQUIP_SCALE;
    util_he, util_flash, util_smoke, util_fire / GHOST_UTIL_SCALE;
    mates_near, enemies_known / SNAPSHOT_KNOWN_SCALE.
  Pool: the REF_POOL_K nearest with distance <= REF_MAX_DISTANCE, at most one per (demo, round,
  player) (its nearest snapshot), so one long moment does not dominate.
  Conditioned on contact: the player's cases always end in a contact (they are deaths), while most
  safe pro moments have none, and without contact every choice looks safe (Δwp ~0, ~90% survival).
  So the per-choice table and the suggestion use only candidates that HAD a contact in their choice
  window (the same contact as in CHOICE: two-way spotted flag, or death): the REF_K nearest such
  snapshots within REF_MAX_DISTANCE, one per (demo, round, player), each the nearest of that player's
  snapshots WITH contact (not its nearest snapshot overall, which may have none while a slightly later
  one does). The question becomes "how to take this fight", not "fight or no fight". The pool (nearest
  snapshot per key, with or without contact) only feeds the avoidance line (AGGREGATION). Contact in the window is precomputed per candidate
  with `contact_in_window` (equal to classify_choice finding a contact).
  Levels: L1 pos_scale = GHOST_POS_SCALE. L2 (when L1 has fewer than REF_MIN_CASES candidates with
  contact): pos_scale times REF_L2_POS_FACTOR, i.e. a wider position radius at the same max distance.
  L3 (when L2 also has fewer than REF_MIN_CASES with contact): cross-map, abstract situation. Same side
  and bomb status on any map; the features without position (no x, y, z): clock, alive_own,
  alive_enemy, team_equip, grenades, mates_near, enemies_known, same scales, same max distance, still
  conditioned on contact. When L3 has fewer than REF_MIN_CASES too, the result stays at L3 ("not_enough").
  The level used is part of the result: the texts say which one.

CHOICE (what a player did in [t0, t0 + CHOICE_HORIZON_SECONDS]; samples every REF_SAMPLE_STEP ticks)
  contact  the first sample after t0 where the player has contact (an alive enemy's spotted_mask has
           the player's bit, or the player's mask has an alive enemy's bit) or is dead. The window
           ends there; without contact it ends at the horizon.
  The first rule that matches wins:
  1 utility_first  the player's grenade count drops (a throw) in the window, at or before contact
  2 fall_back      the horizontal distance to the reference point grew by >= FALL_BACK_UNITS from t0
                   to the end of the window
  3 solo_peek      contact while moving: mean speed over [contact - REF_MOVING_WINDOW_SECONDS, contact]
                   > HOLD_MAX_SPEED; no teammate had contact within REF_MATE_CONTACT_SECONDS of the
                   contact and none was within REF_TRADE_UNITS (3D) at the contact
  4 team_peek      contact while moving, with such a teammate
  5 hold           largest horizontal displacement from the t0 position in the window < HOLD_RADIUS
  6 advance        moved toward the reference point: the horizontal distance to it shrank by
                   >= ADVANCE_UNITS from t0 to the end of the window
  7 rotate         the rest: moved >= HOLD_RADIUS sideways or elsewhere, without a peek, a fall back
                   or an advance (also every move when there is no reference point)
  6 and 7 are not in the plan's table; they split the spike's single "reposition" bucket (a move
  without a peek or a fall back), which was not actionable as a suggestion.
  Reference point: the query player's position at the query's contact tick ("the player's contact
  point"); for a decision point classified on its own, the nearest alive enemy's position at t0.
  Both are hindsight, used only to label a choice (fall_back, advance), never to pick candidates.
  L3 candidates come from other maps, where the query's contact point means nothing: they are
  classified on their own (nearest alive enemy at t0), so their choice does not depend on the query.

OUTCOME (window (t0, t0 + OUTCOME_HORIZON_SECONDS])
  wp_delta   own team win probability at the window end minus at t0, from the G2 eval-bar steps
             (a round that ends inside the window counts its result, 1 or 0)
  survived   the player did not die in the window
  kill       the player killed an enemy in the window; damage = health damage dealt to enemies
  round_won  the player's team won the round
  `outcomes` computes the same for many decision points of one demo at once (vectorised).

AGGREGATION AND SUGGESTION (over the candidates with contact, see CANDIDATES)
  Per choice: n, share, mean wp_delta with a bootstrap REF_CI interval, survival, kill and round-win
  rates; few_cases when n < REF_MIN_PER_CHOICE (shown, but such a choice is never suggested).
  Fewer than REF_MIN_CASES cases in total: "not_enough". Otherwise the best choice is the one
  with the highest mean wp_delta among choices with n >= REF_MIN_PER_CHOICE. It is suggested
  ("suggest") when the bootstrap REF_CI interval of (its mean - the mean of the player's own choice)
  lies entirely above 0; when the own choice has fewer than REF_MIN_PER_CHOICE cases, the comparison is
  against all other cases. Otherwise "no_clear" (also when the own choice is the best one).
  Avoidance line (context only, never a suggestion): over the whole pool at the level used, with and
  without contact: the share of candidates without a contact in the choice window, and their mean
  wp_delta and survival (beside the same for those with contact).
  Examples (only with a suggestion): up to REF_EXAMPLES candidates of the suggested choice that went
  well (wp_delta > 0 and survived), donk first, then by distance. Each keeps demo, round, decision
  tick and steamid, so the replay can play it as a ghost synced at the decision point.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl

from road_to_donk.config import (
    ADVANCE_UNITS, CHOICE_HORIZON_SECONDS, DECISION_FALLBACK_SECONDS, DECISION_LOOKBACK_SECONDS, DECISION_MIN_LEAD_SECONDS,
    FALL_BACK_UNITS,
    GHOST_ALIVE_SCALE, GHOST_EQUIP_SCALE, GHOST_POS_SCALE, GHOST_TIME_SCALE, GHOST_UTIL_SCALE, GHOST_Z_WEIGHT,
    HOLD_MAX_SPEED, HOLD_RADIUS, OUTCOME_HORIZON_SECONDS, RADAR_MEMORY_SECONDS,
    REF_BOOTSTRAP, REF_CI, REF_EXAMPLES, REF_HINDSIGHT_UNITS, REF_K, REF_L2_POS_FACTOR, REF_MATE_CONTACT_SECONDS,
    REF_MAX_DISTANCE, REF_MIN_CASES, REF_MIN_PER_CHOICE, REF_MOVING_WINDOW_SECONDS, REF_NO_CONTACT_SECONDS,
    REF_POOL_K, REF_SAMPLE_STEP,
    REF_TRADE_UNITS, SNAPSHOT_KNOWN_SCALE,
)

# In rule order: the first rule that matches wins (module docstring, CHOICE).
CHOICES = ("utility_first", "fall_back", "solo_peek", "team_peek", "hold", "advance", "rotate")
UTIL = ["util_he", "util_flash", "util_smoke", "util_fire"]
GROUP = ("map", "side", "bomb_planted")
GROUP_L3 = ("side", "bomb_planted")  # L3: any map
LEVELS = ("L1", "L2", "L3")
CASE_KEY = ["demo_id", "round_num", "steamid"]
SEED = 7


# --- Decision point ------------------------------------------------------------------------------

def decision_point(ticks, speeds, contact_tick: int, tick_rate: float) -> tuple[int, str] | None:
    """Index of the decision point in one player's snapshot series of one round, and its rule.

    `ticks`, `speeds`: the series sorted by tick. Rules "still", "fallback", "earliest" (module
    docstring). None when no snapshot lies before the contact.
    """
    ticks, speeds = np.asarray(ticks), np.asarray(speeds)
    lo = contact_tick - DECISION_LOOKBACK_SECONDS * tick_rate
    hi = contact_tick - DECISION_MIN_LEAD_SECONDS * tick_rate
    still = np.flatnonzero((ticks >= lo) & (ticks <= hi) & (speeds < HOLD_MAX_SPEED))
    if len(still):
        return int(still[-1]), "still"
    before = np.flatnonzero(ticks <= contact_tick - DECISION_FALLBACK_SECONDS * tick_rate)
    if len(before):
        return int(before[-1]), "fallback"
    earlier = np.flatnonzero(ticks < contact_tick)
    return (int(earlier[0]), "earliest") if len(earlier) else None


def contact_tick_of_death(death_tick: int, first_seen_tick: int | None, killer_first_seen_tick: int | None) -> int:
    """Start of the contact that ended in a death (see DECISION POINT)."""
    seen = [t for t in (first_seen_tick, killer_first_seen_tick) if t is not None]
    return int(min(seen)) if seen else int(death_tick)


# --- Candidates ----------------------------------------------------------------------------------

def safe(snaps: pl.DataFrame) -> pl.DataFrame:
    """Snapshots that are "safe and not committed": slow and without own contact for a while."""
    return snaps.filter((pl.col("speed") < HOLD_MAX_SPEED)
                        & (pl.col("since_contact").is_null() | (pl.col("since_contact") >= REF_NO_CONTACT_SECONDS)))


def _situation_cols() -> list[pl.Expr]:
    return [
        pl.col("clock") / GHOST_TIME_SCALE,
        pl.col("alive_own") / GHOST_ALIVE_SCALE, pl.col("alive_enemy") / GHOST_ALIVE_SCALE,
        pl.col("team_equip").fill_null(0) / GHOST_EQUIP_SCALE,
        *(pl.col(u) / GHOST_UTIL_SCALE for u in UTIL),
        pl.col("mates_near") / SNAPSHOT_KNOWN_SCALE, pl.col("enemies_known") / SNAPSHOT_KNOWN_SCALE,
    ]


def features(df: pl.DataFrame, pos_scale: float = GHOST_POS_SCALE) -> np.ndarray:
    """Scaled features: the Euclidean distance between two rows is the weighted distance."""
    return df.select(
        pl.col("x") / pos_scale, pl.col("y") / pos_scale, pl.col("z") * GHOST_Z_WEIGHT / pos_scale,
        *_situation_cols(),
    ).to_numpy().astype(np.float64)


def abstract_features(df: pl.DataFrame) -> np.ndarray:
    """L3 features: `features` without the position (module docstring, CANDIDATES)."""
    return df.select(_situation_cols()).to_numpy().astype(np.float64)


class Pool:
    """Candidate snapshots (already filtered with `safe`), grouped by map, side and bomb status
    (L1, L2) or by side and bomb status only (L3).

    `similar` needs a boolean column `contact`: contact in the candidate's choice window
    (`contact_in_window`).
    """

    def __init__(self, candidates: pl.DataFrame):
        self.df = candidates
        self._cache: dict = {}

    def _group(self, cols: tuple, key: tuple, pos_scale: float | None):
        ck = (cols, key, pos_scale)
        if ck not in self._cache:
            sub = self.df.filter(*(pl.col(c) == v for c, v in zip(cols, key)))
            width = 11 if pos_scale is None else 14
            f = (np.zeros((0, width)) if not sub.height
                 else abstract_features(sub) if pos_scale is None else features(sub, pos_scale))
            self._cache[ck] = (sub, f, sub["demo_id"].to_numpy() if sub.height else np.zeros(0, dtype=object))
        return self._cache[ck]

    def nearest(self, query: dict, *, k: int = REF_K, max_distance: float = REF_MAX_DISTANCE,
                pos_scale: float = GHOST_POS_SCALE, contact_only: bool = False, abstract: bool = False,
                exclude_demo: str | None = None) -> pl.DataFrame:
        """Up to k candidates within max_distance of the query snapshot, one per (demo, round, player).

        `contact_only`: only snapshots with a contact in their choice window, so each key is
        represented by its nearest snapshot with contact. `abstract`: L3 (any map, no position).
        `exclude_demo`: snapshots of this demo are left out (the query's own demo).
        """
        cols = GROUP_L3 if abstract else GROUP
        sub, f, demos = self._group(cols, tuple(query[c] for c in cols), None if abstract else pos_scale)
        if not sub.height:
            return sub.with_columns(pl.lit(None, pl.Float64).alias("distance"))
        qf = pl.DataFrame([query])
        q = abstract_features(qf) if abstract else features(qf, pos_scale)
        d = np.sqrt(((f - q) ** 2).sum(axis=1))
        ok = d <= max_distance
        if contact_only:
            ok &= sub["contact"].to_numpy().astype(bool)
        if exclude_demo is not None:
            ok &= demos != exclude_demo
        keep = np.flatnonzero(ok)
        keep = keep[np.argsort(d[keep], kind="stable")]
        return (sub[keep].with_columns(pl.Series("distance", d[keep]))
                .unique(CASE_KEY, keep="first", maintain_order=True).head(k))

    def similar(self, query: dict, *, pool_k: int = REF_POOL_K, k: int = REF_K,
                exclude_demo: str | None = None) -> tuple[pl.DataFrame, pl.DataFrame, str]:
        """(with_contact, pool, level) for a query snapshot (module docstring, CANDIDATES).

        pool: up to pool_k nearest within REF_MAX_DISTANCE, one per (demo, round, player);
        with_contact: the k nearest snapshots with a contact in the choice window, one per (demo,
        round, player), each that key's nearest snapshot with contact. L1; L2 when L1 has fewer
        than REF_MIN_CASES with contact; L3 when L2 has too (and the result stays at L3 then).
        """
        levels = (("L1", {"pos_scale": GHOST_POS_SCALE}),
                  ("L2", {"pos_scale": GHOST_POS_SCALE * REF_L2_POS_FACTOR}),
                  ("L3", {"abstract": True}))
        for level, kw in levels:
            pool = self.nearest(query, k=pool_k, exclude_demo=exclude_demo, **kw)
            hit = self.nearest(query, k=k, contact_only=True, exclude_demo=exclude_demo, **kw)
            if hit.height >= REF_MIN_CASES:
                break
        return hit, pool, level


# --- Dense track of one demo (for choices and hindsight) -----------------------------------------

@dataclass
class Track:
    """Every player of one demo at a fixed sample step; rows are samples, columns players."""

    tick_rate: float
    tk: np.ndarray  # (T,) sample ticks, sorted
    rnd: np.ndarray  # (T,) round of each sample
    players: np.ndarray  # (P,) steamids, sorted
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    speed: np.ndarray
    alive: np.ndarray
    team: np.ndarray
    util: np.ndarray  # grenades carried, all types summed
    contact: np.ndarray  # own two-way contact (see CHOICE)
    spotted: np.ndarray  # the player is on the enemy team's radar

    def col(self, steamid: int) -> int:
        i = int(np.searchsorted(self.players, np.uint64(steamid)))  # a Python int would compare as float64
        if i >= len(self.players) or self.players[i] != steamid:
            raise KeyError(steamid)
        return i

    def index(self, tick: float) -> int:
        """Latest sample at or before `tick` (the first sample when tick is earlier)."""
        return max(int(np.searchsorted(self.tk, tick, side="right")) - 1, 0)


def contact_arrays(team: np.ndarray, alive: np.ndarray, mask: np.ndarray, bit: np.ndarray):
    """(contact, spotted) per sample and player from spotted_mask, as in snapshots.py.

    spotted[t, q]: an alive enemy of q has its bit in q's mask (q is on the enemy radar).
    contact[t, p]: p is spotted, or p's bit is in the mask of an alive enemy (p saw an enemy).
    """
    team_bits = {s: np.bitwise_or.reduce(np.where(alive & (team == s), bit[None, :], np.uint64(0)), axis=1)
                 for s in (2, 3)}
    opp = np.where(team == 2, team_bits[3][:, None], np.where(team == 3, team_bits[2][:, None], np.uint64(0)))
    spotted = alive & ((mask & opp) != 0)
    saw = np.zeros_like(alive)
    for p in range(len(bit)):
        if bit[p] == 0:
            continue
        enemy = alive & (team == (5 - team[:, p:p + 1])) & (team[:, p:p + 1] > 0)
        saw[:, p] = (enemy & ((mask & bit[p]) != 0)).any(axis=1)
    return alive & (spotted | saw), spotted


TRACK_COLS = ["tick", "steamid", "round_num", "x", "y", "z", "vx", "vy", "health", "team_num", "spotted_mask", *UTIL]


def build_track(ticks: pl.DataFrame, slots: dict[int, int], tick_rate: float, step: int = REF_SAMPLE_STEP) -> Track:
    """Track from ticks (TRACK_COLS). Samples: ticks divisible by `step`. Bots (steamid 0) are left out."""
    t = ticks.filter((pl.col("steamid") > 0) & (pl.col("tick") % step == 0)).sort("tick")
    tk = np.unique(t["tick"].to_numpy())
    players = np.unique(t["steamid"].to_numpy())
    ti = np.searchsorted(tk, t["tick"].to_numpy())
    pi = np.searchsorted(players, t["steamid"].to_numpy())
    T, P = len(tk), len(players)

    def grid(col, dtype, fill):
        a = np.full((T, P), fill, dtype=dtype)
        a[ti, pi] = t[col].fill_null(fill).to_numpy().astype(dtype)
        return a

    rnd = np.zeros(T, dtype=np.int32)
    rnd[ti] = t["round_num"].to_numpy()
    team = grid("team_num", np.int8, 0)
    alive = (grid("health", np.int16, 0) > 0) & ((team == 2) | (team == 3))
    mask = grid("spotted_mask", np.uint64, 0)
    bit = np.array([np.uint64(1) << np.uint64(slots[int(s)]) if int(s) in slots else np.uint64(0) for s in players],
                   dtype=np.uint64)
    contact, spotted = contact_arrays(team, alive, mask, bit)
    util = sum(grid(u, np.int16, 0) for u in UTIL)
    return Track(tick_rate, tk, rnd, players, grid("x", np.float32, np.nan), grid("y", np.float32, np.nan),
                 grid("z", np.float32, np.nan), np.hypot(grid("vx", np.float32, 0), grid("vy", np.float32, 0)),
                 alive, team, util, contact, spotted)


# --- Choice --------------------------------------------------------------------------------------

def _window(tr: Track, i0: int, seconds: float) -> np.ndarray:
    idx = np.arange(i0, tr.index(tr.tk[i0] + seconds * tr.tick_rate) + 1)
    return idx[tr.rnd[idx] == tr.rnd[i0]]


def contact_in_window(tr: Track, steamids, ticks, horizon: float = CHOICE_HORIZON_SECONDS) -> np.ndarray:
    """For each (player, t0): a contact in the choice window, as classify_choice finds it.

    Same window as classify_choice (samples after t0's sample, up to the horizon, same round) and the
    same contact (own two-way contact, or not alive), vectorized with cumulative sums over the track.
    Raises KeyError for a player not in the track.
    """
    steamids = np.asarray(steamids, dtype=np.uint64)
    ticks = np.asarray(ticks, dtype=np.float64)
    cols = np.searchsorted(tr.players, steamids)
    if len(cols) and ((cols >= len(tr.players)) | (tr.players[np.minimum(cols, len(tr.players) - 1)] != steamids)).any():
        raise KeyError("player not in track")
    T = len(tr.tk)
    hit = tr.contact | ~tr.alive
    cum = np.vstack([np.zeros((1, hit.shape[1]), dtype=np.int64), np.cumsum(hit, axis=0, dtype=np.int64)])
    ends = np.append(np.flatnonzero(np.diff(tr.rnd) != 0), T - 1)  # last sample of each run of one round
    run_end = ends[np.searchsorted(ends, np.arange(T))]
    i0 = np.maximum(np.searchsorted(tr.tk, ticks, side="right") - 1, 0)
    ih = np.maximum(np.searchsorted(tr.tk, tr.tk[i0] + horizon * tr.tick_rate, side="right") - 1, 0)
    i1 = np.minimum(ih, run_end[i0])
    return (cum[i1 + 1, cols] - cum[i0 + 1, cols]) > 0


def nearest_enemy_xy(tr: Track, p: int, i: int) -> np.ndarray | None:
    """Horizontal position of the nearest alive enemy of column p at sample i (hindsight)."""
    e = np.flatnonzero(tr.alive[i] & (tr.team[i] == 5 - tr.team[i, p]))
    if not len(e):
        return None
    d = np.hypot(tr.x[i, e] - tr.x[i, p], tr.y[i, e] - tr.y[i, p])
    j = e[int(np.argmin(d))]
    return np.array([tr.x[i, j], tr.y[i, j]], dtype=np.float64)


def classify_choice(tr: Track, steamid: int, t0: int, ref_xy=None,
                    horizon: float = CHOICE_HORIZON_SECONDS) -> dict:
    """The choice of one player from tick t0 (rules in the module docstring) and the facts behind it.

    `ref_xy`: reference point (x, y) for fall_back; default the nearest alive enemy at t0.
    """
    p = tr.col(steamid)
    i0 = tr.index(t0)
    idx = _window(tr, i0, horizon)
    after = idx[1:]
    hit = np.flatnonzero(tr.contact[after, p] | ~tr.alive[after, p])
    ic = int(after[hit[0]]) if len(hit) else None
    end = ic if ic is not None else int(idx[-1])
    w = idx[(idx <= end) & tr.alive[idx, p]]  # samples while alive, up to the contact
    xy = np.stack([tr.x[w, p], tr.y[w, p]], axis=1).astype(np.float64)
    displacement = float(np.hypot(*(xy - xy[0]).T).max()) if len(w) else 0.0
    thrown = bool(len(w) > 1 and (np.diff(tr.util[w, p].astype(np.int32)) < 0).any())
    ref = np.asarray(ref_xy, dtype=np.float64) if ref_xy is not None else nearest_enemy_xy(tr, p, i0)
    ref_change = float(np.hypot(*(xy[-1] - ref)) - np.hypot(*(xy[0] - ref))) if ref is not None and len(w) else 0.0

    facts = {"contact_tick": int(tr.tk[ic]) if ic is not None else None, "displacement": displacement,
             "thrown": thrown, "ref_change": ref_change, "speed_at_contact": None,
             "mate_contact": None, "mate_close": None}
    moving = False
    if ic is not None and len(w):
        ia = int(w[-1])  # last sample alive (the contact sample, or just before a death)
        pw = w[tr.tk[w] >= tr.tk[ia] - REF_MOVING_WINDOW_SECONDS * tr.tick_rate]
        facts["speed_at_contact"] = float(tr.speed[pw, p].mean())
        moving = facts["speed_at_contact"] > HOLD_MAX_SPEED
        mates = np.flatnonzero(tr.alive[ia] & (tr.team[ia] == tr.team[ia, p]))
        mates = mates[mates != p]
        near = np.abs(tr.tk - tr.tk[ic]) <= REF_MATE_CONTACT_SECONDS * tr.tick_rate
        near &= tr.rnd == tr.rnd[ic]
        facts["mate_contact"] = bool(len(mates) and tr.contact[np.ix_(near, mates)].any())
        d3 = np.sqrt((tr.x[ia, mates] - tr.x[ia, p]) ** 2 + (tr.y[ia, mates] - tr.y[ia, p]) ** 2
                     + (tr.z[ia, mates] - tr.z[ia, p]) ** 2)
        facts["mate_close"] = bool(len(mates) and (d3 <= REF_TRADE_UNITS).any())

    if thrown:
        choice = "utility_first"
    elif ref_change >= FALL_BACK_UNITS:
        choice = "fall_back"
    elif moving:
        choice = "team_peek" if (facts["mate_contact"] or facts["mate_close"]) else "solo_peek"
    elif displacement < HOLD_RADIUS:
        choice = "hold"
    elif ref_change <= -ADVANCE_UNITS:
        choice = "advance"
    else:
        choice = "rotate"
    return {"choice": choice, **facts}


# --- Outcome -------------------------------------------------------------------------------------

def wp_at(step_ticks: np.ndarray, step_wp: np.ndarray, tick: float) -> float:
    """Value of a step series at `tick` (the last step at or before it; the first step if earlier)."""
    i = max(int(np.searchsorted(step_ticks, tick, side="right")) - 1, 0)
    return float(step_wp[i])


def outcome(*, steps: pl.DataFrame, kills: pl.DataFrame, damages: pl.DataFrame, steamid: int, side: str,
            t0: int, tick_rate: float, round_won: bool, horizon: float = OUTCOME_HORIZON_SECONDS) -> dict:
    """Outcome of one decision point (module docstring).

    steps: eval-bar rows of the round (tick, wp_ct), incl. the round_end row; kills / damages: rows
    of the round (tick, attacker_steamid, victim_steamid, attacker_side, victim_side[, dmg_health]).
    """
    t1 = t0 + horizon * tick_rate
    st, wp = steps["tick"].to_numpy(), steps["wp_ct"].to_numpy()
    own = (lambda v: v) if side == "CT" else (lambda v: 1.0 - v)
    in_win = (pl.col("tick") > t0) & (pl.col("tick") <= t1)
    k = kills.filter(in_win)
    enemy_hit = pl.col("attacker_side") != pl.col("victim_side")
    dmg = damages.filter(in_win & (pl.col("attacker_steamid") == steamid) & enemy_hit)
    return {
        "wp_t0": own(wp_at(st, wp, t0)),
        "wp_delta": own(wp_at(st, wp, t1)) - own(wp_at(st, wp, t0)),
        "survived": not (k["victim_steamid"] == steamid).any(),
        "kill": bool(k.filter((pl.col("attacker_steamid") == steamid) & enemy_hit).height),
        "damage": int(dmg["dmg_health"].sum()) if dmg.height else 0,
        "round_won": bool(round_won),
    }


def _ticks_in(sorted_ticks: np.ndarray, t0: np.ndarray, t1: np.ndarray) -> np.ndarray:
    """Per row: at least one of sorted_ticks lies in (t0, t1]."""
    return np.searchsorted(sorted_ticks, t1, side="right") > np.searchsorted(sorted_ticks, t0, side="right")


def wp_change(points: pl.DataFrame, *, steps: pl.DataFrame, tick_rate: float,
              horizon: float = OUTCOME_HORIZON_SECONDS) -> pl.DataFrame:
    """wp_t0 and wp_delta of `outcome` for many decision points of one demo at once.

    points: round_num, tick, side ("CT"/"T"); steps: eval-bar rows of the demo (round_num, tick, wp_ct,
    incl. round_end) in round and event order. A round without steps gets null values.
    """
    rnd = points["round_num"].to_numpy().astype(np.int64)
    t0 = points["tick"].to_numpy().astype(np.float64)
    t1 = t0 + horizon * tick_rate
    ct = (points["side"] == "CT").to_numpy()
    s_rnd = steps["round_num"].to_numpy().astype(np.int64)
    s_tk = steps["tick"].to_numpy().astype(np.float64)
    s_wp = steps["wp_ct"].to_numpy().astype(np.float64)
    wp0 = np.full(points.height, np.nan)
    wp1 = np.full(points.height, np.nan)
    for r in np.unique(rnd):
        rows = np.flatnonzero(rnd == r)
        idx = np.flatnonzero(s_rnd == r)
        if not len(idx):
            continue
        tk, wp = s_tk[idx], s_wp[idx]
        wp0[rows] = wp[np.maximum(np.searchsorted(tk, t0[rows], side="right") - 1, 0)]
        wp1[rows] = wp[np.maximum(np.searchsorted(tk, t1[rows], side="right") - 1, 0)]
    own0 = np.where(ct, wp0, 1.0 - wp0)
    own1 = np.where(ct, wp1, 1.0 - wp1)
    return points.with_columns(pl.Series("wp_t0", own0, dtype=pl.Float64).fill_nan(None),
                               pl.Series("wp_delta", own1 - own0, dtype=pl.Float64).fill_nan(None))


def fight_outcomes(points: pl.DataFrame, *, kills: pl.DataFrame, winner: dict[int, int], tick_rate: float,
                   horizon: float = OUTCOME_HORIZON_SECONDS) -> pl.DataFrame:
    """survived, kill and round_won of `outcome` for many decision points of one demo at once.

    points: round_num, tick, steamid, side; kills: rows of the demo (tick, attacker_steamid,
    victim_steamid, attacker_side, victim_side); winner: round -> winning team_num.
    """
    rnd = points["round_num"].to_numpy().astype(np.int64)
    t0 = points["tick"].to_numpy().astype(np.float64)
    t1 = t0 + horizon * tick_rate
    ct = (points["side"] == "CT").to_numpy()
    sids = points["steamid"].to_numpy().astype(np.uint64)
    k_tk = kills["tick"].to_numpy().astype(np.float64)
    k_att = kills["attacker_steamid"].fill_null(0).to_numpy().astype(np.uint64)
    k_vic = kills["victim_steamid"].fill_null(0).to_numpy().astype(np.uint64)
    enemy = (kills["attacker_side"] != kills["victim_side"]).fill_null(False).to_numpy()
    died = np.zeros(points.height, dtype=bool)
    killed = np.zeros(points.height, dtype=bool)
    for s in np.unique(sids):
        rows = np.flatnonzero(sids == s)
        died[rows] = _ticks_in(np.sort(k_tk[k_vic == s]), t0[rows], t1[rows])
        killed[rows] = _ticks_in(np.sort(k_tk[(k_att == s) & enemy]), t0[rows], t1[rows])
    won = np.array([winner.get(int(r)) == (3 if c else 2) for r, c in zip(rnd, ct)], dtype=bool)
    return points.with_columns(pl.Series("survived", ~died), pl.Series("kill", killed), pl.Series("round_won", won))


def outcomes(points: pl.DataFrame, *, steps: pl.DataFrame, kills: pl.DataFrame, winner: dict[int, int],
             tick_rate: float, horizon: float = OUTCOME_HORIZON_SECONDS) -> pl.DataFrame:
    """`outcome` (without damage) for many decision points of one demo: wp_change + fight_outcomes."""
    out = wp_change(points, steps=steps, tick_rate=tick_rate, horizon=horizon)
    return fight_outcomes(out, kills=kills, winner=winner, tick_rate=tick_rate, horizon=horizon)


# --- Aggregation ---------------------------------------------------------------------------------

def _boot_means(x: np.ndarray, rng: np.random.Generator, reps: int) -> np.ndarray:
    return x[rng.integers(0, len(x), size=(reps, len(x)))].mean(axis=1)


def bootstrap_ci(x, reps: int = REF_BOOTSTRAP, ci: float = REF_CI, seed: int = SEED) -> tuple[float, float]:
    """Two-sided bootstrap interval of the mean."""
    x = np.asarray(x, dtype=np.float64)
    if len(x) < 2:
        v = float(x.mean()) if len(x) else float("nan")
        return v, v
    m = _boot_means(x, np.random.default_rng(seed), reps)
    a = (1 - ci) / 2 * 100
    return float(np.percentile(m, a)), float(np.percentile(m, 100 - a))


def bootstrap_diff_ci(a, b, reps: int = REF_BOOTSTRAP, ci: float = REF_CI, seed: int = SEED) -> tuple[float, float]:
    """Two-sided bootstrap interval of mean(a) - mean(b), each group resampled on its own."""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    rng = np.random.default_rng(seed)
    d = _boot_means(a, rng, reps) - _boot_means(b, rng, reps)
    q = (1 - ci) / 2 * 100
    return float(np.percentile(d, q)), float(np.percentile(d, 100 - q))


def aggregate(cases: pl.DataFrame) -> pl.DataFrame:
    """Per choice: n, share, mean wp_delta and its interval, survival, kill and round-win rates.

    cases: one row per candidate with choice, wp_delta, survived, kill, round_won and is_donk.
    Ordered by n, then mean wp_delta. few_cases: n < REF_MIN_PER_CHOICE (never suggested).
    """
    if cases.is_empty():
        return pl.DataFrame(schema={"choice": pl.String, "n": pl.UInt32, "share": pl.Float64,
                                    "wp_delta": pl.Float64, "ci_lo": pl.Float64, "ci_hi": pl.Float64,
                                    "survived": pl.Float64, "kill": pl.Float64, "round_won": pl.Float64,
                                    "n_donk": pl.UInt32, "few_cases": pl.Boolean})
    agg = cases.group_by("choice").agg(
        pl.len().alias("n"), pl.col("wp_delta").mean(), pl.col("survived").mean(),
        pl.col("kill").mean(), pl.col("round_won").mean(), pl.col("is_donk").sum().cast(pl.UInt32).alias("n_donk"),
        pl.col("wp_delta").alias("_x"),
    )
    ci = [bootstrap_ci(x.to_numpy()) for x in agg["_x"]]
    return agg.with_columns(
        (pl.col("n") / cases.height).alias("share"),
        pl.Series("ci_lo", [c[0] for c in ci]), pl.Series("ci_hi", [c[1] for c in ci]),
        (pl.col("n") < REF_MIN_PER_CHOICE).alias("few_cases"),
    ).select("choice", "n", "share", "wp_delta", "ci_lo", "ci_hi", "survived", "kill", "round_won", "n_donk",
             "few_cases").sort(["n", "wp_delta"], descending=True)


def avoidance(pool: pl.DataFrame) -> dict:
    """Avoidance line from the whole pool, with and without contact (context, never a suggestion).

    pool: one row per pool candidate with contact (bool), wp_delta and survived. Returns n, n_avoided
    (no contact in the choice window), share, and mean wp_delta / survival of the avoiders and of
    those with contact (None when the group is empty).
    """
    def stats(df: pl.DataFrame) -> tuple[float | None, float | None]:
        if df.is_empty():
            return None, None
        return float(df["wp_delta"].mean()), float(df["survived"].cast(pl.Float64).mean())

    n = pool.height
    no = pool.filter(~pl.col("contact")) if n else pool
    yes = pool.filter(pl.col("contact")) if n else pool
    (wp, sv), (wp_c, sv_c) = stats(no), stats(yes)
    return {"n": n, "n_avoided": no.height, "share": no.height / n if n else None,
            "wp_delta": wp, "survived": sv, "wp_delta_contact": wp_c, "survived_contact": sv_c}


def suggest(cases: pl.DataFrame, own_choice: str) -> dict:
    """Suggestion from the candidates (rules in the module docstring).

    Returns status ("not_enough" / "no_clear" / "suggest"), the best choice, the comparison group
    ("own" or "others") and the interval of the difference in mean wp_delta.
    """
    out = {"status": "not_enough", "n": cases.height, "best": None, "against": None, "diff": None, "diff_ci": None}
    if cases.height < REF_MIN_CASES:
        return out
    out["status"] = "no_clear"
    agg = aggregate(cases).filter(pl.col("n") >= REF_MIN_PER_CHOICE).sort("wp_delta", descending=True)
    if agg.is_empty():
        return out
    best = agg["choice"][0]
    out["best"] = best
    if best == own_choice:
        out["against"] = "own"
        return out
    x = cases.filter(pl.col("choice") == best)["wp_delta"].to_numpy()
    own = cases.filter(pl.col("choice") == own_choice)["wp_delta"].to_numpy()
    if len(own) >= REF_MIN_PER_CHOICE:
        out["against"], other = "own", own
    else:
        out["against"], other = "others", cases.filter(pl.col("choice") != best)["wp_delta"].to_numpy()
    if not len(other):
        return out
    out["diff"] = float(x.mean() - other.mean())
    out["diff_ci"] = bootstrap_diff_ci(x, other)
    if out["diff_ci"][0] > 0:
        out["status"] = "suggest"
    return out


def examples(cases: pl.DataFrame, suggestion: dict, k: int = REF_EXAMPLES) -> pl.DataFrame:
    """Candidates of the suggested choice that went well, donk first, then nearest (module docstring).

    cases: candidates with contact (choice, wp_delta, survived, is_donk, distance). Empty unless the
    suggestion status is "suggest".
    """
    if suggestion["status"] != "suggest" or cases.is_empty():
        return cases.head(0)
    return (cases.filter((pl.col("choice") == suggestion["best"]) & (pl.col("wp_delta") > 0) & pl.col("survived"))
            .sort(["is_donk", "distance"], descending=[True, False]).head(k))


# --- Hindsight -----------------------------------------------------------------------------------

def hindsight(tr: Track, steamid: int, t0: int, contact_tick: int, killer: int | None = None) -> dict:
    """Facts the player did NOT have at t0 (for the separate hindsight line).

    unknown_enemies  alive enemies at t0 that the team radar did not know (not spotted by the team in
                     the last RADAR_MEMORY_SECONDS)
    unknown_near     of those, how many stood within REF_HINDSIGHT_UNITS (3D) of the player's position at
                     the contact tick, at that tick
    killer_known     the killer was on the team radar at t0; killer_last_seen_s = seconds since the team
                     radar last had the killer (None if never in this round before t0)
    """
    p = tr.col(steamid)
    i0, ic = tr.index(t0), tr.index(contact_tick)
    r = tr.rnd[i0]
    enemies = np.flatnonzero(tr.alive[i0] & (tr.team[i0] == 5 - tr.team[i0, p]))
    rows = np.flatnonzero((tr.rnd == r) & (tr.tk <= tr.tk[i0]))
    last = {}
    for e in enemies:
        seen = rows[tr.spotted[rows, e]]
        last[e] = (tr.tk[i0] - tr.tk[seen[-1]]) / tr.tick_rate if len(seen) else None
    known = {e for e, s in last.items() if s is not None and s <= RADAR_MEMORY_SECONDS}
    unknown = [e for e in enemies if e not in known]
    d = np.sqrt((tr.x[ic, unknown] - tr.x[ic, p]) ** 2 + (tr.y[ic, unknown] - tr.y[ic, p]) ** 2
                + (tr.z[ic, unknown] - tr.z[ic, p]) ** 2) if unknown else np.zeros(0)
    kcol = None
    if killer is not None and (tr.players == np.uint64(killer)).any():
        kcol = tr.col(killer)
    return {
        "enemies_alive": int(len(enemies)), "unknown_enemies": len(unknown),
        "unknown_near": int((tr.alive[ic, unknown] & (d <= REF_HINDSIGHT_UNITS)).sum()) if unknown else 0,
        "killer_known": (kcol in known) if kcol is not None else None,
        "killer_last_seen_s": last.get(kcol) if kcol is not None else None,
    }

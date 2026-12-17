"""Match stats for the Mechanics tabs (Phase 9): General, Aim, Utility, Trades, Clutches.

Definitions: docs/plans/review-tabs-plan.md, section 4.2. Everything is read from the Parquet tables
of a demo (no parse change, no demo file).

COUNTERS, NOT RATES
  `count_tables()` turns one demo into raw counters for one player (rounds, kills, shots, hits, flashes,
  clutch attempts, ...) plus a few value lists (trade times). A group row (your other matches, donk
  FACEIT, donk pro) is the sum of the counters of its demos, and `rates()` divides once: the same
  "pooled, not a mean of per-match values" rule as the mechanics table. The ray-cast columns
  (crosshair, time to damage, counter-strafe, duel win) come from the engagements, as before.

ESTIMATES
  - A shot hits when the player damaged an enemy with the same gun on the shot's tick (or the next one);
    one hit per shot (a shotgun blast or a wallbang through two players is one hit). Measured on four
    demos (FACEIT and pro): 99-100% of gun damage events match a shot this way.
  - Flashes, HE and molotovs thrown = drops of the player's grenade count while alive (a dropped grenade
    counts too); smokes thrown = smoke detonations (smokes table).

CACHE
  data/parsed/<demo_id>/stats_<player>.json: {"stats_version", "counters"}, built on first read; stale
  when STATS_VERSION changes or an input table is newer than the file.
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl

from road_to_donk import benchmark as bm
from road_to_donk import store
from road_to_donk.config import FLASH_MIN_BLIND_S, PLAYERS, SPRAY_GAP_MS, STATS_MIN_MAP_ROUNDS, TRADE_SECONDS
from road_to_donk.deaths import assign_round

# Bump when a counter's definition changes: every cache is then rebuilt on its next read.
STATS_VERSION = 1

SIDE = {2: "terrorist", 3: "counter-terrorist"}
NOT_GUNS = {"hegrenade", "flashbang", "smokegrenade", "molotov", "incgrenade", "decoy", "inferno", "knife",
            "knife_t", "c4", "planted_c4", "taser", "world", ""}
UTILITY_DAMAGE = {"hegrenade", "inferno", "molotov", "incgrenade"}
UTIL_COLS = ("util_he", "util_flash", "util_smoke", "util_fire")
TABLES = ["rounds", "kills", "damages", "shots", "blinds", "smokes", "economy"]

# Ray-cast columns, from the engagements (match_report.METRIC_COLS).
MECH_COLS = ("engaged", "xh_med_deg", "ttd_med_ms", "tts_med_ms", "pct_acc_speed", "pct_edge", "pct_duel_win")

# Group rows of the table, in order (labels: web locales `compare.<row>`).
ROWS = ("this_match", "other_matches", "donk_faceit_map", "donk_faceit", "donk_pro")


# --- One demo -----------------------------------------------------------------------------------------

def _health_dmg(df: pl.DataFrame) -> int:
    """Damage to health, capped at the health left (a 120 AWP hit on 40 HP is 40)."""
    return int(df.select((pl.col("health_pre") - pl.col("health_post")).clip(0).sum()).item() or 0)


def _alive_util(ticks: pl.DataFrame) -> pl.DataFrame:
    """The player's tick rows with the previous health and grenade counts, sorted by tick."""
    return ticks.sort("tick").with_columns(
        pl.col("health").shift(1).alias("hp_prev"),
        *[pl.col(c).cast(pl.Int16).shift(1).alias(f"{c}_prev") for c in UTIL_COLS],
    )


def count_tables(t: dict[str, pl.DataFrame], sid: int, tick_rate: float, ticks: pl.DataFrame,
                 pairs: pl.DataFrame | None = None) -> dict:
    """Counters of one player in one demo.

    t: the demo tables (TABLES). ticks: the player's rows of the ticks table (tick, health, round_num and
    UTIL_COLS). pairs: the player's ray-cast pairs (tick, enemy, ray_vis) or None when the demo has no
    analysis for the player (trade chances are then unknown).
    """
    ms = 1000.0 / tick_rate
    rounds = t["rounds"].filter(~pl.col("is_knife_round"))
    eco = t["economy"].filter(pl.col("round_num").is_in(rounds["round_num"].implode()))
    team = {int(r["round_num"]): int(r["team_num"]) for r in eco.filter(pl.col("steamid") == sid).iter_rows(named=True)}
    played = rounds.filter(pl.col("round_num").is_in(list(team)))
    in_played = pl.col("round_num").is_in(list(team))

    k = assign_round(t["kills"], rounds).filter(in_played)
    enemy_kill = pl.col("victim_side").is_not_null() & pl.col("attacker_side").is_not_null() & (
        pl.col("victim_side") != pl.col("attacker_side"))
    mine = k.filter((pl.col("attacker_steamid") == sid) & enemy_kill)
    died = k.filter(pl.col("victim_steamid") == sid)
    assists = k.filter((pl.col("assister_steamid") == sid) & (pl.col("assister_side") != pl.col("victim_side")))

    c: dict = {"rounds": played.height, "kills": mine.height, "deaths": died.height, "assists": assists.height,
               "hs_kills": int(mine["headshot"].fill_null(False).sum())}

    # --- General
    dmg = assign_round(t["damages"], rounds).filter(in_played)
    to_enemy = dmg.filter((pl.col("attacker_steamid") == sid) & (pl.col("victim_steamid") != sid)
                          & (pl.col("victim_side") != pl.col("attacker_side")))
    c["damage"] = _health_dmg(to_enemy)

    end = dict(zip(played["round_num"].to_list(), played["end_tick"].to_list()))
    kills_by_round = dict(mine.group_by("round_num").len().iter_rows())
    assist_rounds = set(assists["round_num"].to_list())
    death_rows = {int(r["round_num"]): r for r in died.sort("tick").iter_rows(named=True)}
    kast = multi = survived = 0
    for rn in team:
        d = death_rows.get(rn)
        alive_at_end = d is None or d["tick"] > end[rn]
        survived += alive_at_end
        multi += kills_by_round.get(rn, 0) >= 2
        kast += bool(kills_by_round.get(rn) or rn in assist_rounds or alive_at_end or (d and d["victim_traded"]))
    c.update(kast_rounds=kast, multikill_rounds=multi, survived_rounds=survived)

    first = k.filter(enemy_kill).sort("tick").group_by("round_num", maintain_order=True).first()
    c["open_won"] = first.filter(pl.col("attacker_steamid") == sid).height
    c["open_att"] = c["open_won"] + first.filter(pl.col("victim_steamid") == sid).height

    # --- Aim: shots matched to damage on enemies
    shots = (assign_round(t["shots"].filter(pl.col("steamid") == sid), rounds).filter(in_played)
             .with_columns(pl.col("weapon").str.strip_prefix("weapon_"))
             .filter(~pl.col("weapon").is_in(NOT_GUNS))
             .unique(["tick", "weapon"]).sort("tick"))
    hits = (to_enemy.filter(~pl.col("weapon").is_in(NOT_GUNS))
            .group_by("tick", "weapon").agg((pl.col("hitgroup_name") == "head").any().alias("head")).sort("tick")
            .join_asof(shots.select(pl.col("tick").alias("shot_tick"), "weapon"), left_on="tick", right_on="shot_tick",
                       by="weapon", strategy="backward", tolerance=1, check_sortedness=False)
            .drop_nulls("shot_tick")
            .group_by("shot_tick", "weapon").agg(pl.col("head").any()))
    shots = (shots.with_columns(((pl.col("tick") - pl.col("tick").shift(1).over("round_num")) * ms).alias("gap_ms"))
             .with_columns((pl.col("gap_ms").is_null() | (pl.col("gap_ms") > SPRAY_GAP_MS)).alias("first_bullet"))
             .join(hits.rename({"shot_tick": "tick"}), on=["tick", "weapon"], how="left")
             .with_columns(pl.col("head").is_not_null().alias("hit")))
    fb = shots.filter("first_bullet")
    c.update(shots=shots.height, hits=int(shots["hit"].sum()), head_hits=int(shots["head"].fill_null(False).sum()),
             first_shots=fb.height, first_hits=int(fb["hit"].sum()),
             spray_shots=shots.height - fb.height, spray_hits=int(shots["hit"].sum()) - int(fb["hit"].sum()))

    # --- Utility
    u = _alive_util(ticks).filter(pl.col("round_num").is_in(list(team)) & (pl.col("health") > 0) & (pl.col("hp_prev") > 0))
    thrown = {col: int(u.select((pl.col(f"{col}_prev") - pl.col(col)).clip(0).sum()).item() or 0) for col in UTIL_COLS}
    c.update(flashes=thrown["util_flash"], he_thrown=thrown["util_he"], fire_thrown=thrown["util_fire"])
    sm = t["smokes"].filter(pl.col("thrower_steamid") == sid).rename({"start_tick": "tick"})
    c["smokes"] = assign_round(sm, rounds).filter(in_played).height

    b = assign_round(t["blinds"].filter((pl.col("attacker_steamid") == sid) & (pl.col("victim_steamid") != sid)),
                     rounds).filter(in_played & (pl.col("duration") >= FLASH_MIN_BLIND_S))
    be = b.filter(pl.col("victim_side") != pl.col("attacker_side"))
    c.update(enemies_flashed=be.height, enemy_blind_s=round(float(be["duration"].sum()), 3),
             team_flashed=b.height - be.height,
             flash_assists=k.filter((pl.col("assister_steamid") == sid) & pl.col("assist_flash").fill_null(False)
                                    & (pl.col("assister_side") != pl.col("victim_side"))).height,
             util_damage=_health_dmg(to_enemy.filter(pl.col("weapon").is_in(UTILITY_DAMAGE))))
    held = 0
    for d in death_rows.values():
        before = ticks.filter((pl.col("tick") < d["tick"]) & (pl.col("health") > 0)).sort("tick").tail(1)
        held += int(before.select(pl.sum_horizontal(*[pl.col(x).cast(pl.Int16) for x in UTIL_COLS])).item()) if before.height else 0
    c["util_at_death"] = held

    # --- Trades
    tk = mine.filter(pl.col("is_trade").fill_null(False))
    c["trade_kills"] = tk.height
    c["trade_ms"] = [round(float(x) * ms) for x in (tk["tick"] - tk["traded_death_tick"]).drop_nulls().to_list()]
    c["deaths_traded"] = int(died["victim_traded"].fill_null(False).sum())
    c.update(_trade_chances(k, sid, team, death_rows, pairs, tick_rate))

    # --- Clutches
    c.update(_clutches(k, eco, sid, team, end, mine, rounds))
    return c


def _trade_chances(k: pl.DataFrame, sid: int, team: dict[int, int], death_rows: dict, pairs: pl.DataFrame | None,
                   tick_rate: float) -> dict:
    """A teammate is killed by enemy X while the player is alive, and the player sees X (ray-cast) within
    TRADE_SECONDS: a chance; won when the player kills X within the same window."""
    if pairs is None:
        return {"trade_chances": None, "trade_chances_won": None}
    window = TRADE_SECONDS * tick_rate
    seen = pairs.filter(pl.col("ray_vis")).select("tick", "enemy")
    chances = won = 0
    for r in k.filter(pl.col("victim_steamid") != sid).iter_rows(named=True):
        rn = r["round_num"]
        if rn not in team or r["victim_side"] != SIDE.get(team[rn]) or r["attacker_side"] in (None, r["victim_side"]):
            continue
        x, td = r["attacker_steamid"], r["tick"]
        mine_dead = death_rows.get(rn)
        if mine_dead is not None and mine_dead["tick"] <= td:
            continue
        if seen.filter((pl.col("enemy") == x) & (pl.col("tick") > td) & (pl.col("tick") <= td + window)).is_empty():
            continue
        chances += 1
        won += not k.filter((pl.col("attacker_steamid") == sid) & (pl.col("victim_steamid") == x)
                            & (pl.col("tick") > td) & (pl.col("tick") <= td + window)).is_empty()
    return {"trade_chances": chances, "trade_chances_won": won}


def _clutches(k: pl.DataFrame, eco: pl.DataFrame, sid: int, team: dict[int, int], end: dict[int, int],
              mine: pl.DataFrame, rounds: pl.DataFrame) -> dict:
    """1vX: the player is the last one alive on the team (after a teammate's death) with X enemies alive."""
    out = {f"clutch_{b}_{w}": 0 for b in ("1", "2", "3p") for w in ("att", "won")}
    out.update(clutch_kills=0, clutch_saved=0)
    winner = dict(zip(rounds["round_num"].to_list(), rounds["winner"].to_list()))
    sizes = {(int(rn), int(tn)): n for rn, tn, n in eco.group_by("round_num", "team_num").len().iter_rows()}
    for rn, tn in team.items():
        own_side, alive = SIDE[tn], {SIDE[2]: sizes.get((rn, 2), 0), SIDE[3]: sizes.get((rn, 3), 0)}
        enemy_side = SIDE[5 - tn]
        if alive[own_side] < 2:
            continue
        start = enemies = None
        me_dead_at = None
        for r in k.filter((pl.col("round_num") == rn) & (pl.col("tick") <= end[rn])).sort("tick").iter_rows(named=True):
            if r["victim_side"] in alive:
                alive[r["victim_side"]] -= 1
            if r["victim_steamid"] == sid:
                me_dead_at = r["tick"]
                break
            if start is None and alive[own_side] == 1 and alive[enemy_side] > 0:
                start, enemies = r["tick"], alive[enemy_side]
        if start is None:
            continue
        b = "1" if enemies == 1 else "2" if enemies == 2 else "3p"
        won = winner.get(rn) == tn
        out[f"clutch_{b}_att"] += 1
        out[f"clutch_{b}_won"] += won
        out["clutch_kills"] += mine.filter((pl.col("round_num") == rn) & (pl.col("tick") > start)
                                           & (pl.col("tick") <= end[rn])).height
        out["clutch_saved"] += (not won) and me_dead_at is None
    return out


# --- Cache ----------------------------------------------------------------------------------------------

def _path(demo_id: str, player: str) -> Path:
    return store.demo_dir(demo_id) / f"stats_{player}.json"


def _inputs(demo_id: str, player: str) -> list[Path]:
    d = store.demo_dir(demo_id)
    return [d / f"{n}.parquet" for n in [*TABLES, "ticks", f"pairs_{player}"]]


def is_fresh(demo_id: str, player: str) -> bool:
    f = _path(demo_id, player)
    if not f.exists():
        return False
    mt = f.stat().st_mtime
    if any(p.exists() and p.stat().st_mtime > mt for p in _inputs(demo_id, player)):
        return False
    try:
        return json.loads(f.read_text(encoding="utf-8")).get("stats_version") == STATS_VERSION
    except ValueError:
        return False


def compute(demo_id: str, player: str) -> dict:
    meta = store.read_meta(demo_id)
    if meta is None:
        raise ValueError(f"unknown demo {demo_id}")
    sid = PLAYERS[player].steamid
    d = store.demo_dir(demo_id)
    t = store.read_demo_tables(demo_id, TABLES)
    ticks = pl.read_parquet(d / "ticks.parquet", columns=["tick", "steamid", "health", "round_num", *UTIL_COLS]) \
        .filter(pl.col("steamid") == sid).drop("steamid")
    p = d / f"pairs_{player}.parquet"
    pairs = pl.read_parquet(p, columns=["tick", "enemy", "ray_vis"]) if p.exists() else None
    return count_tables(t, sid, float(meta["tick_rate"]), ticks, pairs)


def load_counters(demo_id: str, player: str) -> dict:
    """Counters of one demo and player, from the cache; built on the first read or when stale."""
    f = _path(demo_id, player)
    if is_fresh(demo_id, player):
        return json.loads(f.read_text(encoding="utf-8"))["counters"]
    c = compute(demo_id, player)
    f.write_text(json.dumps({"stats_version": STATS_VERSION, "counters": c}), encoding="utf-8")
    return c


# --- Groups and rates -------------------------------------------------------------------------------------

def pool(counters: list[dict]) -> dict:
    """Sum of counters (lists concatenated). A counter unknown in every demo stays None; unknown in some
    demos is summed over the others."""
    out: dict = {}
    for c in counters:
        for key, v in c.items():
            if isinstance(v, list):
                out[key] = out.get(key, []) + v
            elif v is not None:
                out[key] = (out.get(key) or 0) + v
            else:
                out.setdefault(key, None)
    return out


def _div(a, b, scale: float = 1.0, digits: int = 2) -> float | None:
    return None if a is None or not b else round(a / b * scale, digits)


def _median(xs: list[float]) -> float | None:
    return float(pl.Series(xs).median()) if xs else None


def rates(c: dict) -> dict:
    """The table values of pooled counters (docs/plans/review-tabs-plan.md 4.2)."""
    r, pct = c.get("rounds", 0), 100.0
    clutch_att = sum(c.get(f"clutch_{b}_att", 0) for b in ("1", "2", "3p"))
    clutch_won = sum(c.get(f"clutch_{b}_won", 0) for b in ("1", "2", "3p"))
    out = {
        "rounds": r, "kills": c.get("kills", 0), "deaths": c.get("deaths", 0), "assists": c.get("assists", 0),
        # General
        "kpr": _div(c.get("kills"), r), "dpr": _div(c.get("deaths"), r), "kd": _div(c.get("kills"), c.get("deaths")),
        "adr": _div(c.get("damage"), r, digits=1), "kast_pct": _div(c.get("kast_rounds"), r, pct, 1),
        "hs_kill_pct": _div(c.get("hs_kills"), c.get("kills"), pct, 1),
        "multikill_pct": _div(c.get("multikill_rounds"), r, pct, 1),
        "open_att": c.get("open_att", 0), "open_won": c.get("open_won", 0),
        "open_win_pct": _div(c.get("open_won"), c.get("open_att"), pct, 1),
        "open_att_pct": _div(c.get("open_att"), r, pct, 1),
        "survived_pct": _div(c.get("survived_rounds"), r, pct, 1),
        # Aim
        "acc_pct": _div(c.get("hits"), c.get("shots"), pct, 1),
        "first_acc_pct": _div(c.get("first_hits"), c.get("first_shots"), pct, 1),
        "spray_acc_pct": _div(c.get("spray_hits"), c.get("spray_shots"), pct, 1),
        "head_acc_pct": _div(c.get("head_hits"), c.get("hits"), pct, 1),
        # Utility
        "flashes": c.get("flashes", 0), "flashes_pr": _div(c.get("flashes"), r), "enemies_per_flash": _div(c.get("enemies_flashed"), c.get("flashes")),
        "blind_s_per_flash": _div(c.get("enemy_blind_s"), c.get("flashes")),
        "team_per_flash": _div(c.get("team_flashed"), c.get("flashes")),
        "flash_assists_pr": _div(c.get("flash_assists"), r),
        "util_dmg_pr": _div(c.get("util_damage"), r, digits=1),
        "smokes_pr": _div(c.get("smokes"), r), "he_pr": _div(c.get("he_thrown"), r), "fire_pr": _div(c.get("fire_thrown"), r),
        "util_at_death": _div(c.get("util_at_death"), c.get("deaths")),
        # Trades
        "trade_kills_pr": _div(c.get("trade_kills"), r), "trade_ms": _median(c.get("trade_ms", [])),
        "traded_death_pct": _div(c.get("deaths_traded"), c.get("deaths"), pct, 1),
        "trade_chances": c.get("trade_chances"), "trade_chances_won": c.get("trade_chances_won"),
        "trade_chance_pct": _div(c.get("trade_chances_won"), c.get("trade_chances"), pct, 1),
        # Clutches
        "clutch_att": clutch_att, "clutch_won": clutch_won, "clutch_pct": _div(clutch_won, clutch_att, pct, 1),
        "clutch_kills_per": _div(c.get("clutch_kills"), clutch_att), "clutch_saved": c.get("clutch_saved", 0),
    }
    for b in ("1", "2", "3p"):
        out[f"clutch_{b}_att"], out[f"clutch_{b}_won"] = c.get(f"clutch_{b}_att", 0), c.get(f"clutch_{b}_won", 0)
    return out


def _mechanics(eng: pl.DataFrame) -> dict:
    """Ray-cast columns of a group (the mechanics table's definitions)."""
    e = eng.filter("engaged")
    if e.is_empty():
        return {"engaged": 0} | dict.fromkeys(MECH_COLS[1:])
    return e.select(bm.mechanics_aggs()).select(MECH_COLS).row(0, named=True)


def groups(demo_id: str, player: str) -> dict[str, list[tuple[str, str]]]:
    """(demo_id, player) pairs of every row in ROWS for a match; empty groups stay empty."""
    X = store.load_matches()
    this = X.filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player))
    if this.is_empty():
        raise ValueError(f"{demo_id} is not a match of {player}")
    map_name = this["map"][0]
    donk = X.filter(pl.col("player") == "donk")
    pairs = lambda df: [(r["demo_id"], r["player"]) for r in df.iter_rows(named=True)]  # noqa: E731
    return {
        "this_match": pairs(this),
        "other_matches": pairs(X.filter((pl.col("player") == player) & (pl.col("demo_id") != demo_id))),
        "donk_faceit_map": pairs(donk.filter((pl.col("source") == "faceit") & (pl.col("map") == map_name))),
        "donk_faceit": pairs(donk.filter(pl.col("source") == "faceit")),
        "donk_pro": pairs(donk.filter(pl.col("source") == "pro")),
    }


def match_stats(demo_id: str, player: str) -> dict:
    """The table rows of a match: {"map", "compare_row", "rows": [{"row", "matches", ...rates, ...ray-cast}]}.

    compare_row: the donk row the UI colours this match against (donk FACEIT on this map when it has at
    least STATS_MIN_MAP_ROUNDS rounds, else donk FACEIT on all maps).
    """
    from road_to_donk import views

    g = groups(demo_id, player)
    E = views.engagements()
    rows = []
    for key in ROWS:
        members = [m for m in g[key] if m[0] != demo_id or key == "this_match"]
        if not members:
            continue
        ids = {d for d, _ in members}
        who = {p for _, p in members}
        eng = E.filter(pl.col("demo_id").is_in(list(ids)) & pl.col("player").is_in(list(who)))
        rows.append({"row": key, "matches": len(members),
                     **rates(pool([load_counters(d, p) for d, p in members])), **_mechanics(eng)})
    by = {r["row"]: r for r in rows}
    fm = by.get("donk_faceit_map")
    compare_row = "donk_faceit_map" if fm and fm["rounds"] >= STATS_MIN_MAP_ROUNDS else (
        "donk_faceit" if "donk_faceit" in by else None)
    return {"map": store.load_matches().filter(pl.col("demo_id") == demo_id)["map"][0],
            "compare_row": compare_row, "rows": rows}

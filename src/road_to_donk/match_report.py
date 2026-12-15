"""Report satu match: metrik vs kamu sendiri vs donk, dan daftar kematian bertag.

`road-to-donk report --match <demo_id|latest>` -> output/match/<demo_id>.md
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import polars as pl

from road_to_donk import benchmark as bm
from road_to_donk import death_cost, moments, store
from road_to_donk.config import APP_URL, JUMP_BEFORE_SECONDS, OUTPUT_DIR, PLAYERS, REF_PLAYER
from road_to_donk.deaths import TAGS, assign_round

METRIC_COLS = ["engaged", "xh_med_deg", "ttd_med_ms", "tts_med_ms", "pct_acc_speed", "pct_edge", "pct_duel_win"]
TAG_LABEL = {
    "lost_first_sight": "lihat duluan tapi kalah",
    "moving_shot": "menembak sambil bergerak",
    "seen_from_edge": "musuh dari samping / tak terlihat",
    "crossfire": "crossfire",
    "flashed": "kena flash",
    "not_traded": "tidak di-trade",
}
FLASH_BY = {"enemy": "musuh", "team": "rekan", "self": "sendiri"}


def resolve_demo(demo_id: str, player: str) -> str:
    X = store.load_matches().filter(pl.col("player") == player)
    if X.is_empty():
        raise ValueError(f"belum ada match {player} yang diproses")
    if demo_id == "latest":
        return X.sort("match_no")["demo_id"][-1]
    hit = X.filter(pl.col("demo_id").str.starts_with(demo_id))
    if hit.height != 1:
        raise ValueError(f"demo '{demo_id}' tidak ditemukan untuk {player} (cocok: {hit['demo_id'].to_list()})")
    return hit["demo_id"][0]


COMPARE_ROWS = ("this_match", "other_matches", "donk_faceit", "donk_faceit_map")
COMPARE_LABEL = {  # Indonesian labels: Markdown report, AI coach input, Streamlit
    "this_match": "Match ini",
    "other_matches": "Kamu, semua match lain",
    "donk_faceit": "donk FACEIT",
    "donk_faceit_map": "donk FACEIT di {map}",
}


def compare(A: pl.DataFrame, demo_id: str, player: str, map_name: str) -> pl.DataFrame:
    """Mechanics of this match vs the player's other matches vs donk FACEIT (all maps, this map).

    One row per comparison that has engaged engagements; `row` is a key from COMPARE_ROWS.
    """
    rows = [
        ("this_match", A.filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player))),
        ("other_matches", A.filter((pl.col("demo_id") != demo_id) & (pl.col("player") == player))),
        ("donk_faceit", A.filter(pl.col("group") == "donk FACEIT")),
        ("donk_faceit_map", A.filter((pl.col("group") == "donk FACEIT") & (pl.col("map") == map_name))),
    ]
    out = []
    for key, df in rows:
        e = df.filter("engaged")
        if e.is_empty():
            continue
        out.append(e.select(bm.mechanics_aggs()).select(METRIC_COLS).with_columns(pl.lit(key).alias("row")))
    return pl.concat(out).select("row", *METRIC_COLS)


def compare_label(row: str, map_name: str) -> str:
    return COMPARE_LABEL[row].format(map=map_name)


def tag_compare(D: pl.DataFrame, demo_id: str, player: str) -> pl.DataFrame:
    """Per death tag: count in this match and % of deaths by enemies, vs the player's other matches and donk FACEIT."""
    E = D.filter(pl.col("kill_type") == "enemy")
    this = E.filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player))
    rest = E.filter((pl.col("demo_id") != demo_id) & (pl.col("player") == player))
    donk = E.filter(pl.col("group") == "donk FACEIT")
    return pl.DataFrame({
        "tag": list(TAGS),
        "n_this": [int(this[t].fill_null(False).sum()) for t in TAGS],
        "deaths_this": [this.height] * len(TAGS),
        "pct_this": [round(this[t].mean() * 100) if this.height else None for t in TAGS],
        "pct_other_matches": [round(rest[t].mean() * 100) if rest.height else None for t in TAGS],
        "pct_donk_faceit": [round(donk[t].mean() * 100) if donk.height else None for t in TAGS],
    })


def tag_compare_text(rows: list[dict]) -> list[dict]:
    """tag_compare rows with Indonesian columns and labels (Markdown report, AI coach input)."""
    return [{
        "tag": r["tag"], "arti": TAG_LABEL[r["tag"]], "match_ini": f"{r['n_this']}/{r['deaths_this']}",
        "pct_match_ini": r["pct_this"], "pct_kamu_biasanya": r["pct_other_matches"],
        "pct_donk_faceit": r["pct_donk_faceit"],
    } for r in rows]


def death_facts(r: dict, tr: float) -> dict:
    """The numbers behind one death's tags, as data. A key is present only when it applies.

    saw_first_s       the player saw the killer this many seconds before the killer saw the player
                      (lost_first_sight)
    seen_first_s      otherwise: the killer saw the player this many seconds first
    killer_never_seen seen_from_edge, the killer was never seen by the player
    killer_watched_s  with killer_never_seen: the killer had seen the player this long before the death
    killer_at_edge    seen_from_edge, the killer was first seen at the screen edge
    last_shot_speed, last_shot_weapon
                      moving_shot: speed (u/s) and weapon of the last shot before the death
    crossfire_viewers crossfire: enemies that saw the player in the window before the death
    flashed_by        flashed: enemy | team | self
    teammates_alive   not_traded: teammates still alive at the death
    after_round_end   the death came after the round was decided
    """
    f: dict = {}
    seen, killer_seen = r.get("first_seen_tick"), r.get("killer_first_seen_tick")
    if r.get("lost_first_sight"):
        f["saw_first_s"] = round((killer_seen - seen) / tr, 2)
    elif seen is not None and killer_seen is not None and killer_seen < seen:
        f["seen_first_s"] = round((seen - killer_seen) / tr, 2)
    if r.get("seen_from_edge"):
        if r.get("engagement_id") is None:
            f["killer_never_seen"] = True
            if killer_seen is not None:
                f["killer_watched_s"] = round((r["death_tick"] - killer_seen) / tr, 1)
        else:
            f["killer_at_edge"] = True
    if r.get("moving_shot"):
        speed = r.get("last_shot_speed")
        f["last_shot_speed"] = None if speed is None else round(speed)
        f["last_shot_weapon"] = r.get("last_shot_weapon")
    if r.get("crossfire"):
        f["crossfire_viewers"] = r.get("crossfire_viewers")
    if r.get("flashed"):
        f["flashed_by"] = r.get("flashed_by")
    if r.get("not_traded"):
        f["teammates_alive"] = r.get("teammates_alive")
    if r.get("after_round_end"):
        f["after_round_end"] = True
    return f


def note_text(f: dict, kill_type: str | None) -> str:
    """Indonesian one-line note for a death, from death_facts (Markdown report, AI coach input, Streamlit)."""
    notes = []
    if "saw_first_s" in f:
        notes.append(f"kamu lihat {f['saw_first_s']:.2f} dtk lebih dulu")
    elif "seen_first_s" in f:
        notes.append(f"dia lihat kamu {f['seen_first_s']:.2f} dtk lebih dulu")
    if f.get("killer_never_seen"):
        s = "pembunuh tidak pernah terlihat"
        if "killer_watched_s" in f:
            s += f" (dia melihatmu {f['killer_watched_s']:.1f} dtk)"
        notes.append(s)
    elif f.get("killer_at_edge"):
        notes.append("pembunuh muncul di tepi layar")
    if "last_shot_speed" in f:
        notes.append(f"tembakan terakhir {f['last_shot_speed']:.0f} u/s ({f['last_shot_weapon']})")
    if "crossfire_viewers" in f:
        notes.append(f"{f['crossfire_viewers']} musuh melihatmu")
    if "flashed_by" in f:
        notes.append(f"kena flash {FLASH_BY.get(f['flashed_by'], f['flashed_by'])}")
    if "teammates_alive" in f:
        notes.append(f"tidak di-trade ({f['teammates_alive']} rekan hidup)")
    if kill_type != "enemy":
        notes.append(kill_type or "")
    if f.get("after_round_end"):
        notes.append("setelah ronde selesai")
    if not notes and kill_type == "enemy":
        notes.append("kalah duel tanpa tag (cek aim/posisi di demo)")
    return "; ".join(n for n in notes if n)


def summary_text(s: dict) -> dict:
    """match_summary with Indonesian labels and death notes: the shape the Markdown report and the
    AI coach input use. Kept identical so cached coach reviews stay valid: deaths in `rank`
    (priority) order, without death_tick (labels API), the win probability keys (G9a) and the
    labels and references (G9b)."""
    drop = {"death_tick", *death_cost.COST_KEYS, *death_cost.REVIEW_KEYS}
    return s | {
        "mechanics": [{"pembanding": compare_label(m["row"], s["map"]), **{k: v for k, v in m.items() if k != "row"}}
                      for m in s["mechanics"]],
        "death_tags": tag_compare_text(s["death_tags"]),
        "death_list": [{("note" if k == "facts" else k): (note_text(v, d["kill_type"]) if k == "facts" else v)
                        for k, v in d.items() if k not in drop}
                       for d in sorted(s["death_list"], key=lambda d: d["rank"])],
    }


RefMode = Literal["build", "cache", "skip"]


def reference_cases(demo_id: str, player: str, mode: RefMode = "build") -> tuple[list[dict], str | None, str]:
    """The G5 cases of a match: (cases, error, state).

    mode  build: from the cache, built when missing or stale (seconds); a failed build gives no cases,
                 the error text and state "error", it never breaks the match review.
          cache: from a fresh cache only, never built (references_match.cached_references); state
                 "missing" or "stale" when there is none, so the page can fetch GET /api/references.
          skip:  no cases, state "skipped".
    state "fresh" when the cases were read (or built); "none" for the reference player (donk), who has
    no reference cases.
    """
    from road_to_donk import references_match

    if player == REF_PLAYER:
        return [], None, "none"
    if mode == "skip":
        return [], None, "skipped"
    if mode == "cache":
        doc, state = references_match.cached_references(demo_id, player)
        return (doc["cases"] if doc else []), None, state
    try:
        return references_match.load_references(demo_id, player)["cases"], None, "fresh"
    except Exception as e:  # noqa: BLE001  (no reference demos, a broken cache: report, keep the page)
        return [], f"{type(e).__name__}: {e}", "error"


def death_review(demo_id: str, player: str, deaths: list[dict],
                 references: RefMode = "build") -> tuple[list[dict], str | None, str]:
    """Deaths with their G3 label and short G5 reference (death_cost.add_review), why the references
    are missing if a build failed, and the references state (reference_cases)."""
    meta = store.read_meta(demo_id)
    m = moments.load_moments(demo_id, player).filter(pl.col("type") == "death")
    rows = m.select("round_num", "tick", "moment_idx", "label").to_dicts()
    cases, error, state = reference_cases(demo_id, player, references)
    return death_cost.add_review(deaths, rows, cases, meta["map_name"].removeprefix("de_")), error, state


def with_references(s: dict, references: RefMode = "cache") -> dict:
    """A match_summary(review=True, references="skip") with each death's short reference filled in
    (`references` as in reference_cases), and references_error / references_state set. Labels and
    the death summary do not depend on the references, so only `reference` changes."""
    cases, error, state = reference_cases(s["demo_id"], s["player"], references)
    by_death = {(int(c["round"]), int(c["death_tick"])): c for c in cases}
    map_name = store.read_meta(s["demo_id"])["map_name"].removeprefix("de_")
    deaths = [d | {"reference": death_cost.death_reference(c, map_name)
                   if (c := by_death.get((int(d["round"]), int(d["death_tick"])))) else None}
              for d in s["death_list"]]
    return s | {"death_list": deaths, "references_error": error, "references_state": state}


def match_summary(demo_id: str, player: str = "jkowi", *, review: bool = False, references: RefMode = "build") -> dict:
    """One match as plain data (dict/list/numbers, English keys, no display text).

    Source of the API, the Markdown report and the AI coach (the last two via summary_text).
    Every number here is computed by code; the readers only display or translate it.
    `death_list` is ordered by win probability lost (death_cost.py); `rank` is the priority order
    the AI coach input uses, `cost_rank` the position in this list.
    `review` (API, Markdown report; never the AI coach input): each death also gets its G3 label and
    its short G5 reference (death_cost G9b), the death summary counts labels and avoidable deaths,
    `references_error` says why references are missing (null when they are not) and
    `references_state` where they came from (reference_cases; `references` picks build / cache / skip).
    """
    demo_id = resolve_demo(demo_id, player)
    meta = store.read_meta(demo_id)
    tr = meta["tick_rate"]
    X = store.load_matches()
    m = X.filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player)).row(0, named=True)
    A = bm.with_group(store.load_combined())
    D = bm.with_group(store.load_deaths())
    sid = PLAYERS[player].steamid

    tables = store.read_demo_tables(demo_id, ["kills", "rounds"])
    k = assign_round(tables["kills"], tables["rounds"])
    kills = k.filter((pl.col("attacker_steamid") == sid) & (pl.col("victim_side") != pl.col("attacker_side"))).height
    my_d = D.filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player))

    wp = death_cost.player_death_wp(demo_id, sid, my_d.select("round_num", "death_tick"))
    cost = {(c["round_num"], c["death_tick"]): c for c in wp.iter_rows(named=True)}
    deaths = []
    for i, r in enumerate(my_d.sort(["priority", "round_num"], descending=[True, False]).iter_rows(named=True), 1):
        mm, ss = divmod(int(r["time_in_round_s"]), 60)
        deaths.append({
            "rank": i, "round": r["round_num"], "time": f"{mm}:{ss:02d}", "side": r["side"],
            "killer": r["killer"], "killer_weapon": r["killer_weapon"], "headshot": r["headshot"],
            "kill_type": r["kill_type"], "tags": list(r["tags"]), "priority": r["priority"],
            "facts": death_facts(r, tr), "goto_tick": r["goto_tick"], "death_tick": r["death_tick"],
            **{k: cost.get((r["round_num"], r["death_tick"]), {}).get(k) for k in death_cost.WP_KEYS},
        })
    deaths = death_cost.order_by_cost(deaths)
    refs_error, refs_state = None, None
    if review:
        deaths, refs_error, refs_state = death_review(demo_id, player, deaths, references)

    out = {
        "demo_id": demo_id,
        "player": player,
        "map": m["map"],
        "source": m["source"],
        "match_no": m["match_no"],
        "playdemo": Path(meta["path"]).stem,
        "rounds_won": m["rounds_won"],
        "rounds_lost": m["rounds_lost"],
        "kills": kills,
        "deaths": my_d.height,
        "mechanics": compare(A, demo_id, player, m["map"]).to_dicts(),
        "death_tags": tag_compare(D, demo_id, player).to_dicts(),
        "death_list": deaths,
        "death_summary": death_cost.summarize(deaths),
    }
    if review:
        out["references_error"] = refs_error
        out["references_state"] = refs_state
    return out


def replay_url(demo_id: str, round_num: int, tick: int, player: str) -> str:
    """Link to the app's radar replay of one round, starting at `tick` (as the review page links)."""
    q = f"t={int(tick)}" + ("" if player == "jkowi" else f"&player={player}")
    return f"{APP_URL}/replay/{demo_id}/{round_num}?{q}"


def decision_start(d: dict, tick_rate: float) -> int | None:
    """Where a replay link to a death's decision point starts: JUMP_BEFORE_SECONDS before it, like
    every jump in the replay; None without a reference."""
    ref = d.get("reference")
    return None if ref is None else int(ref["decision_tick"] - JUMP_BEFORE_SECONDS * tick_rate)


def reference_text(d: dict, lang: str = "id") -> str:
    """The short G5 reference of a death as text (review_text.short_items rendered), '-' without one."""
    from road_to_donk import review_text as rt

    ref = d.get("reference")
    return " ".join(rt.render(i, lang) for i in ref["text"]) if ref else "-"


def build_match_report(demo_id: str, player: str = "jkowi", out: Path = OUTPUT_DIR / "match") -> Path:
    raw = match_summary(demo_id, player, review=True)
    s = summary_text(raw)
    tr = store.read_meta(raw["demo_id"])["tick_rate"]

    def decision_link(d: dict) -> str:
        t = decision_start(d, tr)
        return "-" if t is None else f"[replay]({replay_url(raw['demo_id'], d['round'], t, player)})"

    rows = [  # cost order (raw), not the coach's priority order (s)
        {"#": d["cost_rank"], "ronde": d["round"], "waktu": d["time"],
         "pembunuh": (f"{d['killer']} ({d['killer_weapon']}{', HS' if d['headshot'] else ''})"
                      if d["killer"] else f"({d['killer_weapon']})"),
         "label": d.get("label") or "-",
         "tag": ", ".join(d["tags"]) or "-", "peluang menang": death_cost.before_after(d),
         "catatan": note_text(d["facts"], d["kill_type"]), "rujukan pro": reference_text(d),
         "titik keputusan": decision_link(d), "tonton": f"`demo_gototick {d['goto_tick']}`"}
        for d in raw["death_list"]
    ]
    death_tbl = pl.DataFrame(rows) if rows else pl.DataFrame({"info": ["tidak ada kematian"]})

    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{s['demo_id']}.md"
    path.write_text(
        f"# Review match {s['demo_id']}: {s['map']} ({s['source']})\n\n"
        f"Skor tim {player}: **{s['rounds_won']}-{s['rounds_lost']}** · K/D **{s['kills']}/{s['deaths']}** · "
        f"match ke-{s['match_no']} (urutan perkiraan)\n\n"
        "## Mekanik vs kamu sendiri vs donk (set engaged)\n\n"
        "xh = crosshair error saat musuh pertama terlihat (derajat, appear crosshair), ttd = time-to-damage, "
        "tts = time-to-first-shot (ms), acc = % tembakan pertama di kecepatan akurat, edge = % musuh muncul "
        "di tepi layar, duel_win = % engagement yang dimenangkan.\n\n"
        + bm.md(pl.DataFrame(s["mechanics"])) +
        "\n\n## Penyebab kematian\n\n" + bm.md(pl.DataFrame(s["death_tags"])) +
        "\n\n" + death_cost.death_summary_md(raw) +
        "\n## Kematian, urut peluang menang yang hilang\n\n"
        f"Buka demo di CS2 (`playdemo {s['playdemo']}`), lalu salin perintah di kolom *tonton* "
        "ke console (mulai 5 detik sebelum mati). *waktu* = detik sejak freeze time selesai. "
        "*label* = label momen kematian (G3). *rujukan pro* = yang biasanya berhasil di situasi serupa "
        "pro/donk (G5), bukan jawaban pasti: pro punya komunikasi dan suara yang tidak ada di demo. "
        "*titik keputusan* = replay di aplikasi, mulai sedikit sebelum titik keputusan "
        "(`road-to-donk dashboard`).\n\n" + bm.md(death_tbl) + "\n",
        encoding="utf-8",
    )
    with path.open("a", encoding="utf-8") as f:  # Phase 7 G3: labelled moments per round
        f.write("\n" + moments.report_section(s["demo_id"], player))
    return path

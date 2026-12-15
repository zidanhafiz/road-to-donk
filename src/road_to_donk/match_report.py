"""Report satu match: metrik vs kamu sendiri vs donk, dan daftar kematian bertag.

`road-to-donk report --match <demo_id|latest>` -> output/match/<demo_id>.md
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from road_to_donk import benchmark as bm
from road_to_donk import store
from road_to_donk.config import OUTPUT_DIR, PLAYERS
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


def compare(A: pl.DataFrame, demo_id: str, player: str, map_name: str) -> pl.DataFrame:
    rows = [
        ("Match ini", A.filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player))),
        ("Kamu, semua match lain", A.filter((pl.col("demo_id") != demo_id) & (pl.col("player") == player))),
        ("donk FACEIT", A.filter(pl.col("group") == "donk FACEIT")),
        (f"donk FACEIT di {map_name}", A.filter((pl.col("group") == "donk FACEIT") & (pl.col("map") == map_name))),
    ]
    out = []
    for label, df in rows:
        e = df.filter("engaged")
        if e.is_empty():
            continue
        out.append(e.select(bm.mechanics_aggs()).select(METRIC_COLS).with_columns(pl.lit(label).alias("pembanding")))
    return pl.concat(out).select("pembanding", *METRIC_COLS)


def tag_compare(D: pl.DataFrame, demo_id: str, player: str) -> pl.DataFrame:
    E = D.filter(pl.col("kill_type") == "enemy")
    this = E.filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player))
    rest = E.filter((pl.col("demo_id") != demo_id) & (pl.col("player") == player))
    donk = E.filter(pl.col("group") == "donk FACEIT")
    return pl.DataFrame({
        "tag": list(TAGS),
        "arti": [TAG_LABEL[t] for t in TAGS],
        "match_ini": [f"{int(this[t].fill_null(False).sum())}/{this.height}" for t in TAGS],
        "pct_match_ini": [round(this[t].mean() * 100) if this.height else None for t in TAGS],
        "pct_kamu_biasanya": [round(rest[t].mean() * 100) if rest.height else None for t in TAGS],
        "pct_donk_faceit": [round(donk[t].mean() * 100) if donk.height else None for t in TAGS],
    })


def death_note(r: dict, tr: float) -> str:
    notes = []
    if r.get("lost_first_sight"):
        notes.append(f"kamu lihat {(r['killer_first_seen_tick'] - r['first_seen_tick']) / tr:.2f} dtk lebih dulu")
    elif r.get("first_seen_tick") is not None and r.get("killer_first_seen_tick") is not None \
            and r["killer_first_seen_tick"] < r["first_seen_tick"]:
        notes.append(f"dia lihat kamu {(r['first_seen_tick'] - r['killer_first_seen_tick']) / tr:.2f} dtk lebih dulu")
    if r.get("seen_from_edge"):
        if r.get("engagement_id") is None:
            s = "pembunuh tidak pernah terlihat"
            if r.get("killer_first_seen_tick") is not None:
                s += f" (dia melihatmu {(r['death_tick'] - r['killer_first_seen_tick']) / tr:.1f} dtk)"
            notes.append(s)
        else:
            notes.append("pembunuh muncul di tepi layar")
    if r.get("moving_shot"):
        notes.append(f"tembakan terakhir {r['last_shot_speed']:.0f} u/s ({r['last_shot_weapon']})")
    if r.get("crossfire"):
        notes.append(f"{r['crossfire_viewers']} musuh melihatmu")
    if r.get("flashed"):
        notes.append(f"kena flash {FLASH_BY.get(r['flashed_by'], r['flashed_by'])}")
    if r.get("not_traded"):
        notes.append(f"tidak di-trade ({r['teammates_alive']} rekan hidup)")
    if r.get("kill_type") != "enemy":
        notes.append(r.get("kill_type") or "")
    if r.get("after_round_end"):
        notes.append("setelah ronde selesai")
    if not notes and r.get("kill_type") == "enemy":
        notes.append("kalah duel tanpa tag (cek aim/posisi di demo)")
    return "; ".join(n for n in notes if n)


def match_summary(demo_id: str, player: str = "jkowi") -> dict:
    """Ringkasan satu match sebagai data biasa (dict/list/angka), sumber report Markdown dan AI coach.

    Semua angka di sini dihitung kode; report dan coach hanya menampilkan/menerjemahkannya.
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

    deaths = []
    for i, r in enumerate(my_d.sort(["priority", "round_num"], descending=[True, False]).iter_rows(named=True), 1):
        mm, ss = divmod(int(r["time_in_round_s"]), 60)
        deaths.append({
            "rank": i, "round": r["round_num"], "time": f"{mm}:{ss:02d}", "side": r["side"],
            "killer": r["killer"], "killer_weapon": r["killer_weapon"], "headshot": r["headshot"],
            "kill_type": r["kill_type"], "tags": list(r["tags"]), "priority": r["priority"],
            "note": death_note(r, tr), "goto_tick": r["goto_tick"],
        })

    return {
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
    }


def build_match_report(demo_id: str, player: str = "jkowi", out: Path = OUTPUT_DIR / "match") -> Path:
    s = match_summary(demo_id, player)
    rows = [
        {"#": d["rank"], "ronde": d["round"], "waktu": d["time"],
         "pembunuh": (f"{d['killer']} ({d['killer_weapon']}{', HS' if d['headshot'] else ''})"
                      if d["killer"] else f"({d['killer_weapon']})"),
         "tag": ", ".join(d["tags"]) or "-", "prioritas": d["priority"],
         "catatan": d["note"], "tonton": f"`demo_gototick {d['goto_tick']}`"}
        for d in s["death_list"]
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
        "\n\n## Kematian, urut prioritas\n\n"
        f"Buka demo di CS2 (`playdemo {s['playdemo']}`), lalu salin perintah di kolom *tonton* "
        "ke console (mulai 5 detik sebelum mati). *waktu* = detik sejak freeze time selesai.\n\n" + bm.md(death_tbl) + "\n",
        encoding="utf-8",
    )
    return path

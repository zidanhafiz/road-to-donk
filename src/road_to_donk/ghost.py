"""Ghost donk: engagement donk yang situasinya paling mirip dengan engagement pemain lain.

KONTEKS ENGAGEMENT (semua di first_seen_tick)
  Hanya info yang diketahui pemain saat musuh pertama terlihat:
  px, py, pz      posisi pemain sendiri
  ex, ey, ez      posisi musuh yang baru terlihat (diketahui justru karena terlihat)
  round_time      detik sejak freeze end (jam ronde di HUD)
  mates_alive     rekan setim yang hidup, termasuk diri sendiri (HUD)
  enemies_alive   musuh yang hidup (HUD)
  weapon_class    kelas senjata pemain di engagement ini (rifle/sniper/pistol/smg/heavy/other)
  team_equip      rata-rata nilai equipment tim sendiri saat freeze end ($): jenis buy tim
                  (pistol/eco/force/full), terlihat di fase beli
  bomb_planted    1 bila bom sudah ditanam di ronde ini sebelum first-seen (diumumkan game)
  util_he, util_flash, util_smoke, util_fire
                  granat yang dibawa pemain sendiri (flash 0-2, lainnya 0-1; fire = molotov/incendiary)
  p_place, e_place  nama callout posisi pemain/musuh (awpy.callouts); hanya untuk tampilan,
                  tidak ikut jarak. Null bila posisi di luar semua volume callout (~20%).
  Tidak dipakai: posisi musuh lain yang belum terlihat, HP musuh, ekonomi musuh, dan granat
  rekan setim (pemain hanya bisa menebak atau tahu sebagian).

JARAK
  Kandidat hanya engagement donk di map, side, dan status bom yang sama, dengan engaged = True.
  Status bom filter, bukan suku jarak: dengan penalti 2 sebanyak 43% engagement post-plant
  dipasangkan dengan situasi pre-plant; sebagai filter jarak median post-plant tetap 3,1.
  d^2 = (|dp| / POS)^2 + (|de| / POS)^2 + (d_round_time / TIME)^2
        + (d_mates / ALIVE)^2 + (d_enemies / ALIVE)^2 + W^2
        + (d_team_equip / EQUIP)^2 + (|d_granat| / UTIL)^2
  W = 0 bila kelas senjata sama, PISTOL bila tepat satu di antaranya pistol, selain itu WEAPON.
  |dp| dan |de| jarak 3D dengan selisih z dikali Z_WEIGHT. Konstanta di config.GHOST_*.
  Pembacaan: d = 1 kira-kira "beda 300 unit posisi" atau "beda 20 detik jam ronde".

Demo FACEIT dan pro sama-sama dipakai sebagai kandidat (keputusan 15 Des 2026); kolom
`source` tetap ada supaya bisa difilter.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

import numpy as np
import polars as pl
from awpy.callouts import Callouts

from road_to_donk import store
from road_to_donk.config import PLAYERS
from road_to_donk.config import (
    GHOST_ALIVE_SCALE, GHOST_CONTEXT_VERSION, GHOST_EQUIP_SCALE, GHOST_K, GHOST_UTIL_SCALE,
    GHOST_PISTOL_PENALTY, GHOST_POS_SCALE,
    GHOST_TIME_SCALE, GHOST_WEAPON_PENALTY, GHOST_Z_WEIGHT,
)

UTIL = ["util_he", "util_flash", "util_smoke", "util_fire"]
FEATURES = ["px", "py", "pz", "ex", "ey", "ez", "round_time", "mates_alive", "enemies_alive", "team_equip", *UTIL]
GROUP = ["map", "side", "bomb_planted"]  # kandidat harus sama persis di kolom-kolom ini
GHOST_PLAYER = "donk"


@cache
def _callouts(map_name: str) -> Callouts | None:
    try:
        c = Callouts(map_name)
        c.place_name((0.0, 0.0, 0.0))  # memicu pemuatan; gagal di sini bila map tidak ada
        return c
    except (KeyError, FileNotFoundError):
        return None


def place_names(map_name: str, xyz: list[tuple[float, float, float]]) -> list[str | None]:
    c = _callouts(map_name)
    return [c.place_name(p) for p in xyz] if c else [None] * len(xyz)


def build_context(demo_id: str, player: str, tick_rate: float, map_name: str) -> pl.DataFrame:
    """Satu baris konteks per engagement pemain di satu demo (dari tabel yang sudah disimpan)."""
    d = store.demo_dir(demo_id)
    eng = pl.read_parquet(d / f"engagements_{player}.parquet").select(
        "engagement_id", "demo_id", "source", "map", "player", "side", "round_num",
        "first_seen_tick", "end_tick", pl.col("opponent_steamid").cast(pl.UInt64), "weapon_class",
        "engaged", "outcome",
    )
    if eng.is_empty():
        return eng
    pairs = pl.read_parquet(
        d / f"pairs_{player}.parquet", columns=["tick", "enemy", "t_team", "tx", "ty", "tz", "ex", "ey", "ez"]
    ).with_columns(pl.col("enemy").cast(pl.UInt64))
    eng = eng.join(
        pairs.rename({"tick": "first_seen_tick", "enemy": "opponent_steamid",
                      "tx": "px", "ty": "py", "tz": "pz"}),
        on=["first_seen_tick", "opponent_steamid"], how="left",
    )
    seen_ticks = eng["first_seen_tick"].unique().implode()
    seen = (
        pl.read_parquet(d / "ticks.parquet", columns=["tick", "steamid", "team_num", "health", *UTIL])
        .filter(pl.col("tick").is_in(seen_ticks))
    )
    alive = seen.filter(pl.col("health") > 0).group_by("tick", "team_num").len()
    own_util = seen.filter(pl.col("steamid") == PLAYERS[player].steamid).select(
        pl.col("tick").alias("first_seen_tick"), *UTIL)
    eng = eng.join(own_util, on="first_seen_tick", how="left")
    eng = (
        eng.join(alive.rename({"tick": "first_seen_tick", "team_num": "t_team", "len": "mates_alive"}),
                 on=["first_seen_tick", "t_team"], how="left")
        .with_columns((5 - pl.col("t_team")).alias("e_team"))  # 2 (T) <-> 3 (CT)
        .join(alive.rename({"tick": "first_seen_tick", "team_num": "e_team", "len": "enemies_alive"}),
              on=["first_seen_tick", "e_team"], how="left")
    )
    equip = (
        pl.read_parquet(d / "economy.parquet")
        .group_by("round_num", pl.col("team_num").alias("t_team"))
        .agg(pl.col("equip_freeze").mean().alias("team_equip"))
        .with_columns(pl.col("t_team").cast(eng.schema["t_team"]))
    )
    plants = pl.read_parquet(d / "bomb.parquet").group_by("round_num").agg(pl.col("tick").min().alias("plant_tick"))
    eng = (
        eng.join(equip, on=["round_num", "t_team"], how="left")
        .join(plants, on="round_num", how="left")
        .with_columns((pl.col("plant_tick") <= pl.col("first_seen_tick")).fill_null(False).cast(pl.Int8)
                      .alias("bomb_planted"))
        .drop("plant_tick")
    )
    freeze = pl.read_parquet(d / "rounds.parquet", columns=["round_num", "freeze_end_tick"])
    eng = (
        eng.join(freeze, on="round_num", how="left")
        .with_columns(
            ((pl.col("first_seen_tick") - pl.col("freeze_end_tick")) / tick_rate).alias("round_time"),
            pl.col("mates_alive").fill_null(0).cast(pl.Int32), pl.col("enemies_alive").fill_null(0).cast(pl.Int32),
            pl.lit(GHOST_CONTEXT_VERSION).alias("context_version"),
        )
        .drop("t_team", "e_team", "freeze_end_tick")
    )
    return eng.with_columns(
        pl.Series("p_place", place_names(map_name, eng.select("px", "py", "pz").rows()), dtype=pl.String),
        pl.Series("e_place", place_names(map_name, eng.select("ex", "ey", "ez").rows()), dtype=pl.String),
    )


def load_context(players: list[str] | None = None) -> pl.DataFrame:
    """Konteks semua engagement (versi pipeline terkini), dari cache per demo bila masih berlaku."""
    out = []
    for m in store.all_metas():
        if not store.is_current(m):
            continue
        for player in m.get("players_done", []):
            if players and player not in players:
                continue
            f = store.demo_dir(m["demo_id"]) / f"context_{player}.parquet"
            ctx = pl.read_parquet(f) if f.exists() else None
            if ctx is None or (ctx.height and ctx["context_version"][0] != GHOST_CONTEXT_VERSION):
                ctx = build_context(m["demo_id"], player, m["tick_rate"], m["map_name"])
                ctx.write_parquet(f)
            out.append(ctx)
    return pl.concat(out, how="diagonal_relaxed") if out else pl.DataFrame()


def _matrix(df: pl.DataFrame) -> np.ndarray:
    return df.select(FEATURES).to_numpy().astype(np.float64)


def weapon_penalty(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Matriks penalti kelas senjata (len a x len b)."""
    diff = a[:, None] != b[None, :]
    one_pistol = (a[:, None] == "pistol") != (b[None, :] == "pistol")
    return np.where(one_pistol, GHOST_PISTOL_PENALTY, np.where(diff, GHOST_WEAPON_PENALTY, 0.0))


def distances(q: np.ndarray, q_weapon: np.ndarray, c: np.ndarray, c_weapon: np.ndarray) -> np.ndarray:
    """Matriks jarak (len q x len c) sesuai definisi di docstring modul."""
    zw = np.array([1.0, 1.0, GHOST_Z_WEIGHT])

    def pos(a, b):
        return np.linalg.norm((a[:, None, :] - b[None, :, :]) * zw, axis=2) / GHOST_POS_SCALE

    d2 = (
        pos(q[:, 0:3], c[:, 0:3]) ** 2
        + pos(q[:, 3:6], c[:, 3:6]) ** 2
        + ((q[:, None, 6] - c[None, :, 6]) / GHOST_TIME_SCALE) ** 2
        + ((q[:, None, 7] - c[None, :, 7]) / GHOST_ALIVE_SCALE) ** 2
        + ((q[:, None, 8] - c[None, :, 8]) / GHOST_ALIVE_SCALE) ** 2
        + weapon_penalty(q_weapon, c_weapon) ** 2
        + ((q[:, None, 9] - c[None, :, 9]) / GHOST_EQUIP_SCALE) ** 2
        + (np.linalg.norm(q[:, None, 10:14] - c[None, :, 10:14], axis=2) / GHOST_UTIL_SCALE) ** 2
    )
    return np.sqrt(d2)


def nearest(query: pl.DataFrame, candidates: pl.DataFrame, k: int = GHOST_K) -> pl.DataFrame:
    """k kandidat terdekat untuk setiap baris query, dicari per GROUP (map, side, status bom).

    Kolom hasil: query_id, rank (1 = paling mirip), ghost_id, distance.
    """
    rows = []
    for keys, q in query.group_by(GROUP):
        c = candidates.filter(*(pl.col(col) == v for col, v in zip(GROUP, keys)))
        if c.is_empty() or q.is_empty():
            continue
        dist = distances(_matrix(q), q["weapon_class"].to_numpy(), _matrix(c), c["weapon_class"].to_numpy())
        kk = min(k, c.height)
        idx = np.argsort(dist, axis=1)[:, :kk]
        cid = c["engagement_id"].to_numpy()
        for i, qid in enumerate(q["engagement_id"].to_list()):
            for r, j in enumerate(idx[i]):
                rows.append((qid, r + 1, cid[j], float(dist[i, j])))
    return pl.DataFrame(rows, schema=["query_id", "rank", "ghost_id", "distance"], orient="row")


def ghost_table(player: str = "jkowi", demo_id: str | None = None, k: int = GHOST_K,
                sources: tuple[str, ...] = ("faceit", "pro")) -> pl.DataFrame:
    """Engagement `player` (engaged) beserta k engagement donk terdekat dan hasilnya."""
    ctx = load_context([player, GHOST_PLAYER])
    q = ctx.filter((pl.col("player") == player) & pl.col("engaged"))
    if demo_id:
        q = q.filter(pl.col("demo_id") == demo_id)
    c = ctx.filter((pl.col("player") == GHOST_PLAYER) & pl.col("engaged") & pl.col("source").is_in(sources))
    nn = nearest(q, c, k)
    if nn.is_empty():
        return nn
    M = pl.read_parquet(store.DATA_DIR / "metrics.parquet", columns=["engagement_id", "ttd_ms"])
    qcols = q.join(M, on="engagement_id", how="left").select(
        pl.col("engagement_id").alias("query_id"), "demo_id", "map", "side", "round_num", "round_time",
        "first_seen_tick",
        "mates_alive", "enemies_alive", "weapon_class", "team_equip", "bomb_planted", *UTIL,
        "p_place", "e_place", "outcome", "ttd_ms",
    )
    gcols = c.join(M, on="engagement_id", how="left").select(
        pl.col("engagement_id").alias("ghost_id"), pl.col("demo_id").alias("ghost_demo"),
        pl.col("source").alias("ghost_source"), pl.col("round_num").alias("ghost_round"),
        pl.col("first_seen_tick").alias("ghost_tick"), pl.col("round_time").alias("ghost_round_time"),
        pl.col("p_place").alias("ghost_p_place"), pl.col("e_place").alias("ghost_e_place"),
        pl.col("weapon_class").alias("ghost_weapon_class"),
        pl.col("team_equip").alias("ghost_team_equip"), pl.col("bomb_planted").alias("ghost_bomb_planted"),
        *(pl.col(u).alias(f"ghost_{u}") for u in UTIL),
        pl.col("outcome").alias("ghost_outcome"), pl.col("ttd_ms").alias("ghost_ttd_ms"),
    )
    return nn.join(qcols, on="query_id", how="left").join(gcols, on="ghost_id", how="left")


# --- Output ---------------------------------------------------------------------------

def _fmt_place(place: str | None) -> str:
    return place or "?"


def fmt_situation(equip: float | None, bomb: int | None) -> str:
    """Mis. "tim $4.300, post-plant": jenis buy tim sendiri dan status bom."""
    out = "tim ?" if equip is None else f"tim ${equip:,.0f}".replace(",", ".")
    return out + (", post-plant" if bomb else "")


def fmt_util(row: dict, prefix: str = "") -> str:
    """Granat yang dibawa, mis. "util S F2 M" (Smoke, Flash x2, HE, Molotov) atau "tanpa util"."""
    n = {k: row.get(f"{prefix}{k}") or 0 for k in UTIL}
    parts = [f"{letter}{n[k] if n[k] > 1 else ''}" for k, letter in
             (("util_smoke", "S"), ("util_flash", "F"), ("util_he", "H"), ("util_fire", "M")) if n[k] > 0]
    return "util " + " ".join(parts) if parts else "tanpa util"


def _fmt_ttd(ms: float | None) -> str:
    return "-" if ms is None else f"{ms:.0f} ms"


def summary_by_map(g: pl.DataFrame) -> pl.DataFrame:
    """Per map: win rate pemain vs win rate donk di k situasi paling mirip, dan jarak median."""
    top = g.filter(pl.col("rank") == 1)
    mine = top.group_by("map").agg(
        pl.len().alias("engagement"), (pl.col("outcome") == "win").mean().alias("win_kamu"),
        pl.col("distance").median().alias("jarak_median"),
    )
    donk = g.group_by("map").agg((pl.col("ghost_outcome") == "win").mean().alias("win_donk_mirip"))
    return (
        mine.join(donk, on="map")
        .with_columns(pl.col("win_kamu", "win_donk_mirip", "jarak_median").round(2))
        .select("map", "engagement", "win_kamu", "win_donk_mirip", "jarak_median")
        .sort("map")
    )


def write_report(demo_id: str, player: str = "jkowi", k: int = GHOST_K,
                 out: Path | None = None) -> Path:
    """output/ghost/<demo_id>.md: tiap engagement pemain dengan k engagement donk paling mirip."""
    from road_to_donk.config import OUTPUT_DIR

    out = out or OUTPUT_DIR / "ghost"
    g = ghost_table(player, demo_id=demo_id, k=k)
    lines = [f"# Ghost donk: {demo_id}", ""]
    if g.is_empty():
        lines.append(f"Tidak ada engagement {player} yang punya pembanding donk di map ini.")
    else:
        s = summary_by_map(g).row(0, named=True)
        lines += [
            f"Map {s['map']}, {s['engagement']} engagement {player} (engaged). Kamu menang "
            f"{s['win_kamu']:.0%}; di {k} situasi paling mirip untuk tiap engagement, donk menang "
            f"{s['win_donk_mirip']:.0%}. Jarak median ke yang paling mirip: {s['jarak_median']}.",
            "",
            "Jarak 1 kira-kira = beda 300 unit posisi atau 20 detik jam ronde (definisi di `ghost.py`). "
            "Konteks hanya memakai info yang kamu ketahui saat musuh pertama terlihat. "
            "Tonton di CS2: `playdemo <demo>` lalu `demo_gototick <tick>`.",
            "",
        ]
        for (qid,), grp in g.sort("round_num", "round_time", "rank").group_by("query_id", maintain_order=True):
            q = grp.row(0, named=True)
            lines.append(
                f"## R{q['round_num']} {q['round_time']:.0f}s {q['side']}: {_fmt_place(q['p_place'])} -> "
                f"musuh di {_fmt_place(q['e_place'])} ({q['mates_alive']}v{q['enemies_alive']}, {q['weapon_class']}, "
                f"{fmt_situation(q['team_equip'], q['bomb_planted'])}, {fmt_util(q)})"
            )
            lines.append(f"Kamu: **{q['outcome']}**, time-to-damage {_fmt_ttd(q['ttd_ms'])}")
            lines.append("")
            for r in grp.iter_rows(named=True):
                lines.append(
                    f"{r['rank']}. jarak {r['distance']:.2f}: donk ({r['ghost_source']}) "
                    f"{_fmt_place(r['ghost_p_place'])} -> {_fmt_place(r['ghost_e_place'])}, "
                    f"{r['ghost_round_time']:.0f}s, {r['ghost_weapon_class']}, "
                    f"{fmt_situation(r['ghost_team_equip'], r['ghost_bomb_planted'])}, {fmt_util(r, 'ghost_')}: "
                    f"**{r['ghost_outcome']}**, "
                    f"ttd {_fmt_ttd(r['ghost_ttd_ms'])} (`{r['ghost_demo']}` R{r['ghost_round']}, tick {r['ghost_tick']})"
                )
            lines.append("")
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{demo_id}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path

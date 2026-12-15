"""Definisi engagement tunggal yang dipakai semua tabel dan report.

ENGAGEMENT
  Satu rentang kontak visual antara pemain target T dan satu musuh E dalam satu ronde.
  Kontak visual = `ray_vis` (lihat visibility.py): kepala atau dada E tidak terhalang map
  atau smoke dari mata T DAN titik itu ada di dalam FOV T. Tick kontak yang berjeda lebih
  dari GAP_SECONDS memulai engagement baru. Flag spotted server TIDAK membentuk engagement;
  ia hanya dicatat sebagai pembanding (`first_spot_tick`).

  first_seen_tick = start_tick = tick kontak pertama (titik nol semua metrik waktu).
  Jendela event   = [start_tick, end_tick + GAP]: damage, tembakan, dan kill di sini
                    dihitung milik engagement ini.

KOLOM PENTING
  appear_type   "crosshair" bila |d_yaw| crosshair ke kepala E saat first-seen <= APPEAR_EDGE_DEG,
                selain itu "edge" (E muncul di tepi layar).
  weapon        senjata tembakan pertama ke E; bila tidak ada, senjata damage pertama
  weapon_class  rifle / sniper / pistol / smg / heavy / other (config.WEAPON_CLASS)
  engaged       T menembak ke E (tembakan teratribusi) atau memberi damage ke E. Ini set
                analisis utama untuk metrik mekanik.
  outcome       "win"  T membunuh E di jendela (sebelum E membunuh T)
                "loss" E membunuh T di jendela (sebelum T membunuh E)
                "trade" keduanya di tick yang sama; "none" tidak ada yang mati.

ATRIBUSI TEMBAKAN
  Tiap tembakan senjata T diberikan ke musuh `ray_vis` dengan crosshair error terkecil,
  memakai keadaan 1 tick SEBELUM tembakan (pada one-tap musuh sudah mati di tick tembakan
  sehingga barisnya hilang).
"""

from __future__ import annotations

import numpy as np
import polars as pl

from road_to_donk.config import APPEAR_EDGE_DEG, GAP_SECONDS, NON_GUN, UTILITY_WEAPONS, WEAPON_CLASS
from road_to_donk.geometry import angular_error

KEY = ["round_num", "enemy", "seg"]


def gap_ticks(tick_rate: float) -> int:
    return int(round(GAP_SECONDS * tick_rate))


def with_angles(pairs: pl.DataFrame) -> pl.DataFrame:
    """Tambah xh_err/xh_dyaw/xh_dpitch (crosshair -> kepala musuh) dan speed horizontal T."""
    if pairs.is_empty():
        return pairs.with_columns(
            *(pl.lit(None, pl.Float64).alias(c) for c in ("xh_err", "xh_dyaw", "xh_dpitch", "speed"))
        )
    eye = pairs.select("tx", "ty", pl.col("tz") + pl.col("t_view")).to_numpy().astype(np.float64)
    head = pairs.select("ex", "ey", pl.col("ez") + pl.col("e_view")).to_numpy().astype(np.float64)
    theta, d_yaw, d_pitch = angular_error(pairs["pitch"].to_numpy(), pairs["yaw"].to_numpy(), eye, head)
    return pairs.with_columns(
        pl.Series("xh_err", theta), pl.Series("xh_dyaw", d_yaw), pl.Series("xh_dpitch", d_pitch),
        (pl.col("t_vx") ** 2 + pl.col("t_vy") ** 2).sqrt().alias("speed"),
    )


def segment_contacts(vis: pl.DataFrame, gap: int) -> pl.DataFrame:
    """Kelompokkan tick ray_vis per (ronde, musuh) menjadi segmen; jeda > gap memutus."""
    c = vis.sort("round_num", "enemy", "tick")
    c = c.with_columns(
        (pl.col("tick").diff().over("round_num", "enemy").fill_null(gap + 1) > gap)
        .cum_sum()
        .over("round_num", "enemy")
        .cast(pl.Int32)
        .alias("seg")
    )
    return c.group_by(KEY).agg(
        pl.col("tick").min().alias("start_tick"),
        pl.col("tick").max().alias("end_tick"),
        pl.len().alias("contact_ticks"),
    )


def _first_in_window(eng: pl.DataFrame, events: pl.DataFrame, name: str, gap: int, lo_pad: int = 0) -> pl.DataFrame:
    """Tick event pertama per engagement di [start - lo_pad, end + gap]. events: tick, enemy.

    Batas bawah tidak pernah masuk ke jendela engagement sebelumnya dengan musuh yang sama.
    """
    w = eng.select(*KEY, "start_tick", "end_tick").sort(KEY).with_columns(
        pl.max_horizontal(
            pl.col("start_tick") - lo_pad,
            pl.col("end_tick").shift(1).over("round_num", "enemy") + gap + 1,
        ).alias("_lo")
    )
    j = w.join(events, on="enemy")
    j = j.filter((pl.col("tick") >= pl.col("_lo")) & (pl.col("tick") <= pl.col("end_tick") + gap))
    return j.group_by(KEY).agg(pl.col("tick").min().alias(name))


def build_engagements(
    pairs: pl.DataFrame,
    kills: pl.DataFrame,
    damages: pl.DataFrame,
    shots: pl.DataFrame,
    *,
    target_steamid: int,
    tick_rate: float,
) -> pl.DataFrame:
    gap = gap_ticks(tick_rate)
    vis = with_angles(pairs.filter("ray_vis"))
    eng = segment_contacts(vis, gap)

    # Keadaan saat first-seen
    seen = vis.select(
        pl.col("tick").alias("start_tick"), "enemy",
        pl.col("t_team"), "xh_err", "xh_dyaw", "xh_dpitch", "dist",
        pl.col("t_scoped").alias("scoped_at_seen"), pl.col("speed").alias("speed_at_seen"),
        (pl.col("t_flash") > 0).alias("flashed_at_seen"),
    )
    eng = eng.join(seen, on=["start_tick", "enemy"], how="left")

    # Flag spotted sebagai pembanding: boleh menyala sebelum ray-cast (lo_pad = gap)
    spot = pairs.filter("spotted").select("tick", "enemy")
    eng = eng.join(_first_in_window(eng, spot, "first_spot_tick", gap, lo_pad=gap), on=KEY, how="left")

    # Damage senjata (tanpa utility)
    dmg = damages.filter(~pl.col("weapon").is_in(UTILITY_WEAPONS))
    given_w = dmg.filter(pl.col("attacker_steamid") == target_steamid).select(
        "tick", pl.col("victim_steamid").alias("enemy"), pl.col("weapon").str.replace("weapon_", "").alias("dmg_weapon")
    )
    given = given_w.select("tick", "enemy")
    taken = dmg.filter(pl.col("victim_steamid") == target_steamid).select("tick", pl.col("attacker_steamid").alias("enemy"))
    eng = eng.join(_first_in_window(eng, given, "first_dmg_given_tick", gap), on=KEY, how="left")
    eng = eng.join(
        given_w.rename({"tick": "first_dmg_given_tick"}).unique(["first_dmg_given_tick", "enemy"], keep="first"),
        on=["first_dmg_given_tick", "enemy"], how="left",
    )
    eng = eng.join(_first_in_window(eng, taken, "first_dmg_taken_tick", gap), on=KEY, how="left")

    # Kill di jendela
    kill = kills.filter(pl.col("attacker_steamid") == target_steamid).select("tick", pl.col("victim_steamid").alias("enemy"))
    death = kills.filter(pl.col("victim_steamid") == target_steamid).select("tick", pl.col("attacker_steamid").alias("enemy"))
    eng = eng.join(_first_in_window(eng, kill, "kill_tick", gap), on=KEY, how="left")
    eng = eng.join(_first_in_window(eng, death, "death_tick", gap), on=KEY, how="left")

    # Atribusi tembakan
    gun = shots.filter((pl.col("steamid") == target_steamid) & ~pl.col("weapon").str.contains(NON_GUN)).select(
        "tick", pl.col("weapon").str.replace("weapon_", "").alias("weapon")
    )
    pre = vis.select((pl.col("tick") + 1).alias("tick"), "enemy", "xh_err", "speed")
    assigned = gun.join(pre, on="tick").sort("xh_err").group_by("tick", maintain_order=True).first()
    j = eng.select(*KEY, "start_tick", "end_tick").join(assigned, on="enemy")
    j = j.filter((pl.col("tick") >= pl.col("start_tick")) & (pl.col("tick") <= pl.col("end_tick") + gap))
    first_shot = j.sort("tick").group_by(KEY).agg(
        pl.col("tick").first().alias("first_shot_tick"),
        pl.col("weapon").first().alias("weapon"),
        pl.col("speed").first().alias("speed_first_shot"),
        pl.col("xh_err").first().alias("xh_err_at_shot"),
        pl.len().alias("shots"),
    )
    eng = eng.join(first_shot, on=KEY, how="left").with_columns(
        pl.col("shots").fill_null(0),
        # tanpa tembakan teratribusi: senjata diambil dari damage pertama
        pl.coalesce("weapon", "dmg_weapon").alias("weapon"),
    ).drop("dmg_weapon")

    return eng.with_columns(
        pl.when(pl.col("t_team") == 3).then(pl.lit("CT")).otherwise(pl.lit("T")).alias("side"),
        pl.when(pl.col("xh_dyaw").abs() <= APPEAR_EDGE_DEG)
        .then(pl.lit("crosshair"))
        .otherwise(pl.lit("edge"))
        .alias("appear_type"),
        pl.col("weapon").replace_strict(WEAPON_CLASS, default="other").alias("weapon_class"),
        (pl.col("first_shot_tick").is_not_null() | pl.col("first_dmg_given_tick").is_not_null()).alias("engaged"),
        pl.when(pl.col("kill_tick").is_not_null() & (pl.col("death_tick").is_null() | (pl.col("kill_tick") < pl.col("death_tick"))))
        .then(pl.lit("win"))
        .when(pl.col("death_tick").is_not_null() & (pl.col("kill_tick").is_null() | (pl.col("death_tick") < pl.col("kill_tick"))))
        .then(pl.lit("loss"))
        .when(pl.col("kill_tick").is_not_null())
        .then(pl.lit("trade"))
        .otherwise(pl.lit("none"))
        .alias("outcome"),
        pl.col("start_tick").alias("first_seen_tick"),
    ).drop("t_team").sort("round_num", "first_seen_tick", "enemy")


def label(eng: pl.DataFrame, *, demo_id: str, source: str, map_name: str, player: str,
          player_steamid: int, roster: dict[int, str]) -> pl.DataFrame:
    """Tambah identitas: engagement_id, demo, sumber, map, pemain, nama lawan."""
    return eng.with_columns(
        pl.format("{}:{}:r{}:{}:{}", pl.lit(demo_id), pl.lit(player), pl.col("round_num"),
                  pl.col("enemy"), pl.col("seg")).alias("engagement_id"),
        pl.lit(demo_id).alias("demo_id"),
        pl.lit(source).alias("source"),
        pl.lit(map_name.removeprefix("de_")).alias("map"),
        pl.lit(player).alias("player"),
        pl.lit(player_steamid, pl.UInt64).alias("player_steamid"),
        pl.col("enemy").alias("opponent_steamid"),
        pl.col("enemy").replace_strict({k: v for k, v in roster.items()}, default=None, return_dtype=pl.String)
        .alias("opponent"),
    ).drop("enemy").select(
        "engagement_id", "demo_id", "source", "map", "player", "player_steamid", "round_num", "side",
        "opponent", "opponent_steamid", "seg", "first_seen_tick", "start_tick", "end_tick",
        pl.exclude(
            "engagement_id", "demo_id", "source", "map", "player", "player_steamid", "round_num", "side",
            "opponent", "opponent_steamid", "seg", "first_seen_tick", "start_tick", "end_tick",
        ),
    )

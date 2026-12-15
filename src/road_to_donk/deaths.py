"""Death review: setiap kematian pemain target diberi tag berbasis aturan.

Satu baris per kematian di ronde live (warmup tidak dihitung). Tag hanya diberikan untuk
kematian oleh musuh (`kill_type = enemy`); bunuh diri, team kill, dan world tidak diberi tag.
Satu kematian boleh punya beberapa tag. Ambang ada di config.py.

TAG
  moving_shot       Tembakan terakhir pemain dalam LAST_SHOT_SECONDS sebelum mati dilepas pada
                    kecepatan > ACCURATE_SPEED_FRAC x kecepatan maks senjata.
  seen_from_edge    Pemain tidak pernah melihat pembunuhnya (tidak ada engagement dengan pembunuh
                    yang jendelanya memuat tick mati), atau pembunuh pertama terlihat di tepi FOV
                    (appear_type = edge).
  not_traded        Tidak ada rekan setim yang membunuh si pembunuh dalam TRADE_SECONDS setelah mati,
                    padahal masih ada rekan hidup saat pemain mati (teammates_alive > 0). Mati
                    sebagai pemain terakhir tidak dihitung.
  lost_first_sight  Pemain melihat pembunuh lebih dulu (first_seen pemain < tick pertama pembunuh
                    melihat pemain di kontak yang sama) tapi tetap mati.
  flashed           Pemain sedang terkena flash (event blind awpy: tick .. tick + durasi) saat mati.
  crossfire         >= CROSSFIRE_MIN_VIEWERS musuh berbeda melihat pemain (ray-cast + FOV milik
                    musuh) dalam CROSSFIRE_SECONDS sebelum mati.

PRIORITY
  priority = sum of the tag weights (DEATH_TAG_WEIGHTS): the mistakes the player can most easily fix
  alone (lost_first_sight, moving_shot) weigh most. It orders deaths only in the AI coach input
  (`rank`); the match report and the Review match page order them by win probability lost
  (death_cost.py, Phase 7 G9a).

Pembunuh bot (steamid 0) tidak punya data visibility, sehingga seen_from_edge,
lost_first_sight, dan crossfire bernilai null untuk kematian itu.
"""

from __future__ import annotations

import polars as pl

from road_to_donk.config import (
    ACCURATE_SPEED_FRAC,
    CROSSFIRE_MIN_VIEWERS,
    CROSSFIRE_SECONDS,
    DEATH_TAG_WEIGHTS,
    LAST_SHOT_SECONDS,
    MAX_SPEED,
    NON_GUN,
    REWIND_SECONDS,
    TRADE_SECONDS,
)
from road_to_donk.engagement import gap_ticks

TAGS = tuple(DEATH_TAG_WEIGHTS)
SIDE = {"counter-terrorist": "CT", "terrorist": "T"}


def assign_round(events: pl.DataFrame, rounds: pl.DataFrame) -> pl.DataFrame:
    """round_num untuk event di [start_tick, official_end_tick]; event di luar ronde dibuang."""
    r = rounds.filter(~pl.col("is_knife_round")).select(
        "round_num", pl.col("start_tick").alias("_s"), pl.col("official_end_tick").alias("_oe"),
        "freeze_end_tick", "end_tick",
    )
    out = events.sort("tick").join_asof(r.sort("_s"), left_on="tick", right_on="_s", strategy="backward")
    return out.filter(pl.col("tick") <= pl.col("_oe")).drop("_s", "_oe")


def _contact_start(seen_by: pl.DataFrame, gap: int) -> pl.DataFrame:
    """Segmen kontak tiap (ronde, viewer) dari seen_by: start, end."""
    c = seen_by.sort("round_num", "viewer", "tick").with_columns(
        (pl.col("tick").diff().over("round_num", "viewer").fill_null(gap + 1) > gap)
        .cum_sum().over("round_num", "viewer").alias("_seg")
    )
    return c.group_by("round_num", "viewer", "_seg").agg(
        pl.col("tick").min().alias("v_start"), pl.col("tick").max().alias("v_end")
    )


def build_deaths(
    *,
    player_steamid: int,
    kills: pl.DataFrame,
    ticks: pl.DataFrame,
    shots: pl.DataFrame,
    blinds: pl.DataFrame,
    rounds: pl.DataFrame,
    eng: pl.DataFrame,
    seen_by: pl.DataFrame,
    tick_rate: float,
) -> pl.DataFrame:
    tr = tick_rate
    gap = gap_ticks(tr)
    d = kills.filter(pl.col("victim_steamid") == player_steamid).select(
        "tick",
        pl.col("attacker_steamid").alias("killer_steamid"),
        pl.col("attacker_name").alias("killer"),
        pl.col("attacker_side"),
        pl.col("victim_side"),
        pl.col("weapon").alias("killer_weapon"),
        "headshot",
    )
    d = assign_round(d, rounds)
    if d.is_empty():
        return _empty()
    d = d.with_columns(
        pl.when(pl.col("killer").is_null()).then(pl.lit("world"))
        .when(pl.col("killer_steamid") == player_steamid).then(pl.lit("suicide"))
        .when(pl.col("attacker_side") == pl.col("victim_side")).then(pl.lit("teamkill"))
        .otherwise(pl.lit("enemy")).alias("kill_type"),
        pl.col("victim_side").replace_strict(SIDE, default=None).alias("side"),
        (pl.col("killer_steamid") == 0).alias("killer_is_bot"),
        (pl.col("tick") > pl.col("end_tick")).alias("after_round_end"),
        ((pl.col("tick") - pl.col("freeze_end_tick")) / tr).alias("time_in_round_s"),
        pl.max_horizontal(pl.col("freeze_end_tick"), pl.col("tick") - int(REWIND_SECONDS * tr)).alias("goto_tick"),
    )

    # Engagement pemain dengan pembunuh yang jendelanya memuat tick mati
    e = eng.filter(pl.col("death_tick").is_not_null()).select(
        pl.col("death_tick").alias("tick"), pl.col("opponent_steamid").alias("killer_steamid"),
        "engagement_id", "first_seen_tick", "appear_type", pl.col("engaged").alias("engaged_killer"),
    ).unique(["tick", "killer_steamid"], keep="first")
    d = d.join(e, on=["tick", "killer_steamid"], how="left")

    # Kapan pembunuh pertama melihat pemain di kontak yang memuat tick mati
    seg = _contact_start(seen_by, gap).rename({"viewer": "killer_steamid"})
    ks = d.select("tick", "round_num", "killer_steamid").join(seg, on=["round_num", "killer_steamid"])
    ks = ks.filter((pl.col("v_start") <= pl.col("tick")) & (pl.col("tick") <= pl.col("v_end") + gap))
    ks = ks.group_by("tick").agg(pl.col("v_start").max().alias("killer_first_seen_tick"))
    d = d.join(ks, on="tick", how="left")

    # Crossfire: musuh berbeda yang melihat pemain dalam jendela sebelum mati
    cf = d.select("tick").join(seen_by.rename({"tick": "v_tick"}), how="cross").filter(
        (pl.col("v_tick") >= pl.col("tick") - int(CROSSFIRE_SECONDS * tr)) & (pl.col("v_tick") <= pl.col("tick"))
    ).group_by("tick").agg(pl.col("viewer").n_unique().alias("crossfire_viewers"))
    d = d.join(cf, on="tick", how="left").with_columns(pl.col("crossfire_viewers").fill_null(0))

    # Tembakan terakhir pemain sebelum mati + kecepatannya
    me = ticks.filter(pl.col("steamid") == player_steamid).select(
        "tick", ((pl.col("vx") ** 2 + pl.col("vy") ** 2).sqrt()).alias("speed")
    )
    gun = shots.filter((pl.col("steamid") == player_steamid) & ~pl.col("weapon").str.contains(NON_GUN)).select(
        pl.col("tick").alias("s_tick"), pl.col("weapon").str.replace("weapon_", "").alias("last_shot_weapon")
    )
    ls = d.select("tick").join(gun, how="cross").filter(
        (pl.col("s_tick") <= pl.col("tick")) & (pl.col("s_tick") >= pl.col("tick") - int(LAST_SHOT_SECONDS * tr))
    ).sort("s_tick").group_by("tick").agg(pl.col("s_tick").last().alias("last_shot_tick"), pl.col("last_shot_weapon").last())
    ls = ls.join(me.rename({"tick": "last_shot_tick", "speed": "last_shot_speed"}), on="last_shot_tick", how="left")
    d = d.join(ls, on="tick", how="left")

    # Flash
    fl = blinds.filter(pl.col("victim_steamid") == player_steamid).select(
        pl.col("tick").alias("b_tick"), "duration",
        pl.when(pl.col("attacker_steamid") == player_steamid).then(pl.lit("self"))
        .when(pl.col("attacker_side") == pl.col("victim_side")).then(pl.lit("team"))
        .otherwise(pl.lit("enemy")).alias("flashed_by"),
    )
    fl = d.select("tick").join(fl, how="cross").filter(
        (pl.col("b_tick") <= pl.col("tick")) & (pl.col("tick") <= pl.col("b_tick") + pl.col("duration") * tr)
    ).sort("b_tick").group_by("tick").agg(pl.col("flashed_by").last())
    d = d.join(fl, on="tick", how="left")

    # Rekan hidup 1 tick sebelum mati (bot rekan dihitung)
    my_team = ticks.filter(pl.col("steamid") == player_steamid).select("tick", pl.col("team_num").alias("my_team"))
    mates = (
        d.select((pl.col("tick") - 1).alias("t1"), "tick")
        .join(my_team.rename({"tick": "t1"}), on="t1")
        .join(ticks.filter((pl.col("health") > 0) & (pl.col("steamid") != player_steamid))
              .select(pl.col("tick").alias("t1"), "team_num"), on="t1")
        .filter(pl.col("team_num") == pl.col("my_team"))
        .group_by("tick").agg(pl.len().alias("teammates_alive"))
    )
    d = d.join(mates, on="tick", how="left").with_columns(pl.col("teammates_alive").fill_null(0))

    # Trade: rekan pemain membunuh si pembunuh setelah pemain mati
    tk = kills.select(
        pl.col("tick").alias("t_tick"), pl.col("victim_steamid").alias("killer_steamid"),
        pl.col("victim_name").alias("killer"), pl.col("attacker_side").alias("trader_side"),
    )
    tr_ = d.select("tick", "killer_steamid", "killer", "victim_side").join(tk, on=["killer_steamid", "killer"]).filter(
        (pl.col("t_tick") > pl.col("tick")) & (pl.col("t_tick") <= pl.col("tick") + int(TRADE_SECONDS * tr))
        & (pl.col("trader_side") == pl.col("victim_side"))
    ).group_by("tick").agg(pl.col("t_tick").min().alias("traded_tick"))
    d = d.join(tr_, on="tick", how="left")

    enemy = pl.col("kill_type") == "enemy"
    bot = pl.col("killer_is_bot")
    max_speed = pl.col("last_shot_weapon").replace_strict(MAX_SPEED, default=None, return_dtype=pl.Float64)
    d = d.with_columns(
        (enemy & (pl.col("last_shot_speed") > ACCURATE_SPEED_FRAC * max_speed).fill_null(False)).alias("moving_shot"),
        pl.when(bot).then(None).otherwise(
            enemy & (pl.col("engagement_id").is_null() | (pl.col("appear_type") == "edge"))
        ).alias("seen_from_edge"),
        (enemy & pl.col("traded_tick").is_null() & (pl.col("teammates_alive") > 0)).alias("not_traded"),
        pl.when(bot).then(None).otherwise(
            enemy & (pl.col("first_seen_tick") < pl.col("killer_first_seen_tick")).fill_null(False)
        ).alias("lost_first_sight"),
        (enemy & pl.col("flashed_by").is_not_null()).alias("flashed"),
        pl.when(bot).then(None).otherwise(
            enemy & (pl.col("crossfire_viewers") >= CROSSFIRE_MIN_VIEWERS)
        ).alias("crossfire"),
    )
    d = d.with_columns(
        pl.concat_list([pl.when(pl.col(t)).then(pl.lit(t)) for t in TAGS]).list.drop_nulls().alias("tags"),
        pl.sum_horizontal([pl.col(t).fill_null(False).cast(pl.Int32) * w for t, w in DEATH_TAG_WEIGHTS.items()])
        .alias("priority"),
    )
    return d.drop("attacker_side", "victim_side", "end_tick").rename({"tick": "death_tick"}).sort("death_tick")


def label(d: pl.DataFrame, *, demo_id: str, source: str, map_name: str, player: str) -> pl.DataFrame:
    return d.with_columns(
        pl.format("{}:{}:{}", pl.lit(demo_id), pl.lit(player), pl.col("death_tick")).alias("death_id"),
        pl.lit(demo_id).alias("demo_id"),
        pl.lit(source).alias("source"),
        pl.lit(map_name.removeprefix("de_")).alias("map"),
        pl.lit(player).alias("player"),
    ).select("death_id", "demo_id", "source", "map", "player", pl.exclude("death_id", "demo_id", "source", "map", "player"))


def _empty() -> pl.DataFrame:
    return pl.DataFrame(schema={"death_tick": pl.Int32, "round_num": pl.Int32, "tags": pl.List(pl.String),
                                "priority": pl.Int32, **{t: pl.Boolean for t in TAGS}})

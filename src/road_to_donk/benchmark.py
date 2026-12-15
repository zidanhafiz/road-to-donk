"""Benchmark jkowi vs donk: agregasi bersama untuk report gabungan dan report per match.

Kelompok perbandingan = pemain x sumber: "jkowi", "donk FACEIT", "donk pro".
Semua agregasi metrik mekanik memakai set `engaged`; crosshair error hanya appear crosshair.
"""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl

from road_to_donk.deaths import TAGS

GROUP_ORDER = ("jkowi", "donk FACEIT", "donk pro")


@dataclass(frozen=True)
class Filters:
    map: str | None = None
    weapon: str | None = None  # weapon_class
    appear: str | None = None  # appear_type

    def apply(self, df: pl.DataFrame) -> pl.DataFrame:
        if self.map:
            df = df.filter(pl.col("map") == self.map.removeprefix("de_"))
        if self.weapon:
            df = df.filter(pl.col("weapon_class") == self.weapon)
        if self.appear:
            df = df.filter(pl.col("appear_type") == self.appear)
        return df

    def describe(self) -> str:
        parts = [f"{k}={v}" for k, v in (("map", self.map), ("senjata", self.weapon), ("appear", self.appear)) if v]
        return ", ".join(parts) if parts else "tanpa filter"


def with_group(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(
        pl.when(pl.col("player") == "donk")
        .then(pl.concat_str(pl.lit("donk "), pl.when(pl.col("source") == "pro").then(pl.lit("pro")).otherwise(pl.lit("FACEIT"))))
        .otherwise(pl.col("player"))
        .alias("group")
    )


def order(df: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    rank = {g: i for i, g in enumerate(GROUP_ORDER)}
    return df.with_columns(pl.col("group").replace_strict(rank, default=99).alias("_o")).sort(["_o", *by[1:]]).drop("_o")


def mechanics_aggs() -> list[pl.Expr]:
    xh = pl.col("crosshair_err_deg")
    return [
        pl.len().alias("engaged"),
        xh.drop_nulls().len().alias("n_xh"),
        xh.median().round(1).alias("xh_med_deg"),
        xh.quantile(0.75).round(1).alias("xh_p75_deg"),
        (xh.drop_nulls() < 5).mean().mul(100).round(0).alias("pct_xh_lt5"),
        pl.col("ttd_ms").drop_nulls().len().alias("n_ttd"),
        pl.col("ttd_ms").median().round(0).alias("ttd_med_ms"),
        pl.col("tts_ms").drop_nulls().len().alias("n_tts"),
        pl.col("tts_ms").median().round(0).alias("tts_med_ms"),
        pl.col("speed_first_shot").median().round(0).alias("speed_shot_med"),
        pl.col("accurate_speed").drop_nulls().len().alias("n_acc"),
        pl.col("accurate_speed").mean().mul(100).round(0).alias("pct_acc_speed"),
        (pl.col("appear_type") == "edge").mean().mul(100).round(0).alias("pct_edge"),
        (pl.col("outcome") == "win").mean().mul(100).round(0).alias("pct_duel_win"),
    ]


def mechanics(A: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    """Metrik mekanik pada set engaged, per kelompok `by` (kolom pertama = group)."""
    return order(A.filter("engaged").group_by(by).agg(mechanics_aggs()), by)


def overview(A: pl.DataFrame, D: pl.DataFrame) -> pl.DataFrame:
    eng = A.group_by("group").agg(
        pl.col("demo_id").n_unique().alias("demo"),
        pl.len().alias("engagement"),
        pl.col("engaged").sum().alias("engaged"),
        (pl.col("appear_type") == "edge").mean().mul(100).round(0).alias("pct_edge_semua"),
        (pl.col("outcome") == "win").filter("engaged").mean().mul(100).round(0).alias("pct_duel_win"),
    )
    dth = D.group_by("group").agg(pl.len().alias("kematian"))
    return order(eng.join(dth, on="group", how="left"), ["group"])


def death_rates(D: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    """% kematian oleh musuh yang punya tiap tag. Tag null (pembunuh bot) tidak dihitung."""
    E = D.filter(pl.col("kill_type") == "enemy")
    return order(E.group_by(by).agg(
        pl.len().alias("kematian"),
        *[pl.col(t).mean().mul(100).round(0).alias(f"pct_{t}") for t in TAGS],
        pl.col("priority").mean().round(1).alias("priority_rata2"),
    ), by)


def trend(A: pl.DataFrame, D: pl.DataFrame, matches: pl.DataFrame, player: str = "jkowi") -> pl.DataFrame:
    """Satu baris per match pemain, urut match_no (perkiraan urutan waktu)."""
    m = matches.filter(pl.col("player") == player).select(
        "match_no", "demo_id", "map", pl.format("{}-{}", "rounds_won", "rounds_lost").alias("skor")
    )
    mech = A.filter((pl.col("player") == player) & pl.col("engaged")).group_by("demo_id").agg(
        pl.len().alias("engaged"),
        pl.col("crosshair_err_deg").median().round(1).alias("xh_med_deg"),
        pl.col("ttd_ms").median().round(0).alias("ttd_med_ms"),
        pl.col("accurate_speed").mean().mul(100).round(0).alias("pct_acc_speed"),
        (pl.col("outcome") == "win").mean().mul(100).round(0).alias("pct_duel_win"),
    )
    dth = D.filter((pl.col("player") == player) & (pl.col("kill_type") == "enemy")).group_by("demo_id").agg(
        pl.len().alias("kematian"),
        *[pl.col(t).sum().alias(t) for t in ("lost_first_sight", "moving_shot", "seen_from_edge")],
    )
    return m.join(mech, on="demo_id", how="left").join(dth, on="demo_id", how="left").sort("match_no")


def spotted(A: pl.DataFrame) -> pl.DataFrame:
    x = pl.col("spot_minus_seen_ms")
    return order(A.filter(x.is_not_null()).group_by("group").agg(
        pl.len().alias("n_ada_spotted"),
        x.quantile(0.25).alias("p25_ms"), x.median().alias("med_ms"), x.quantile(0.75).alias("p75_ms"),
        (x > 0).mean().mul(100).round(0).alias("pct_spotted_lebih_telat"),
    ), ["group"])


def md(df: pl.DataFrame) -> str:
    """Tabel Markdown sederhana."""
    def fmt(v):
        if v is None:
            return ""
        if isinstance(v, float):
            return f"{v:g}"
        if isinstance(v, list):
            return ", ".join(map(str, v))
        return str(v)

    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in df.iter_rows()]
    return "\n".join(lines)

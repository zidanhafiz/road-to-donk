"""Halaman Progres: Elo dan metrik per match dari waktu ke waktu, dengan garis donk."""

from __future__ import annotations

import altair as alt
import polars as pl
import streamlit as st

from road_to_donk.dashboard import common as c
from road_to_donk.deaths import TAGS

METRICS = {
    "Time-to-damage (ms)": ("ttd_ms", "lebih kecil lebih baik"),
    "Tembakan pertama akurat (%)": ("acc_pct", "lebih besar lebih baik"),
    "Crosshair error (°)": ("xh_deg", "lebih kecil lebih baik"),
    "Menang duel (%)": ("duel_win_pct", "lebih besar lebih baik"),
    "K/D": ("kd", "lebih besar lebih baik"),
}


def _line(df: pl.DataFrame, col: str, ref: float | None, title: str) -> alt.Chart:
    data = df.select("match_no", "tanggal", "map", "skor", pl.col(col).alias("v")).drop_nulls("v").to_dicts()
    x = alt.X("match_no:O", title="match ke-", axis=alt.Axis(labelAngle=0))
    tip = [alt.Tooltip("match_no:O", title="match"), "tanggal:N", "map:N", "skor:N",
           alt.Tooltip("v:Q", title=title, format=".1f")]
    line = alt.Chart(alt.Data(values=data)).mark_line(color=c.COLORS["jkowi"], strokeWidth=2).encode(
        x=x, y=alt.Y("v:Q", title=title, scale=alt.Scale(zero=False)))
    pts = alt.Chart(alt.Data(values=data)).mark_circle(size=120, color=c.COLORS["jkowi"], stroke="white",
                                                       strokeWidth=2, opacity=1).encode(x=x, y="v:Q", tooltip=tip)
    layers = [line, pts]
    if ref is not None:
        r = alt.Chart(alt.Data(values=[{"r": ref, "label": f"donk FACEIT {ref:.1f}"}]))
        layers.append(r.mark_rule(color=c.COLORS["donk FACEIT"], strokeDash=[6, 4], strokeWidth=2).encode(y="r:Q"))
        layers.append(r.mark_text(align="left", dx=4, dy=-8, color="#191919").encode(
            y="r:Q", text="label:N", x=alt.value(0)))
    return alt.layer(*layers).properties(height=320)


def render() -> None:
    st.title("Progres")
    if not c.require_data():
        return
    M = c.match_table().sort("match_no").with_columns(
        pl.format("{}-{}", "rounds_won", "rounds_lost").alias("skor"),
        (pl.col("kills") / pl.col("deaths")).round(2).alias("kd"),
    )
    D = c.deaths()

    st.subheader("Elo FACEIT")
    elo = c.elo()
    if len(elo) >= 2:
        data = [{"at": e["at"], "elo": e["elo"], "level": e["level"]} for e in elo]
        st.altair_chart(alt.Chart(alt.Data(values=data)).mark_line(
            point=alt.OverlayMarkDef(size=90, filled=True), color=c.COLORS["jkowi"], strokeWidth=2).encode(
            x=alt.X("at:T", title=None), y=alt.Y("elo:Q", scale=alt.Scale(zero=False), title="Elo"),
            tooltip=["at:T", "elo:Q", "level:Q"]).properties(height=260), width="stretch")
    elif elo:
        st.metric("Elo sekarang", elo[-1]["elo"], help="Grafik muncul setelah ada 2 snapshot (sync berikutnya)")
    else:
        st.info("Elo butuh FACEIT_API_KEY di `.env` dan tombol **Sync FACEIT** di halaman Ingest. "
                "Data API tidak menyimpan Elo per match, jadi grafik Elo terbentuk dari snapshot setiap sync.")

    st.subheader("Metrik per match")
    name = st.radio("Metrik", list(METRICS), horizontal=True, label_visibility="collapsed")
    col, hint = METRICS[name]
    st.altair_chart(_line(M, col, c.donk_reference()[col], name), width="stretch")
    note = "" if M["date_known"].all() else " Urutan match sebagian masih perkiraan (sync FACEIT untuk tanggal asli)."
    st.caption(f"{hint}. Garis putus-putus = donk di FACEIT. Satu match ±30 duel, jadi naik-turun per match wajar.{note}")

    st.subheader("Penyebab kematian per match")
    tag = st.selectbox("Tag", TAGS, format_func=c.tag_label)
    E = D.filter((pl.col("player") == c.PLAYER) & (pl.col("kill_type") == "enemy"))
    per = E.group_by("demo_id").agg((pl.col(tag).fill_null(False).mean() * 100).alias("pct"))
    T = M.join(per, on="demo_id", how="left")
    donk_pct = D.filter((pl.col("group") == "donk FACEIT") & (pl.col("kill_type") == "enemy"))[tag].mean()
    st.altair_chart(_line(T, "pct", donk_pct * 100 if donk_pct is not None else None,
                          f"% kematian: {c.tag_label(tag)}"), width="stretch")

"""Halaman vs donk: benchmark dengan filter map, senjata, dan cara musuh muncul."""

from __future__ import annotations

import altair as alt
import polars as pl
import streamlit as st

from road_to_donk import benchmark as bm
from road_to_donk.dashboard import common as c
from road_to_donk.deaths import TAGS

PANELS = [
    ("xh_med_deg", "Crosshair error (°)", "lebih kecil lebih baik"),
    ("ttd_med_ms", "Time-to-damage (ms)", "lebih kecil lebih baik"),
    ("pct_acc_speed", "Tembakan pertama akurat (%)", "lebih besar lebih baik"),
    ("pct_duel_win", "Menang duel (%)", "lebih besar lebih baik"),
]


def _bars(T: pl.DataFrame, col: str, title: str) -> alt.Chart:
    data = T.select("group", pl.col(col).alias("v"), "engaged").with_columns(
        pl.col("group").replace_strict(c.LABELS).alias("label")).to_dicts()
    scale = alt.Scale(domain=[c.LABELS[g] for g in c.COLORS], range=list(c.COLORS.values()))
    base = alt.Chart(alt.Data(values=data)).encode(y=alt.Y("label:N", title=None, sort=list(c.LABELS.values())))
    bars = base.mark_bar(cornerRadiusEnd=4, height=22).encode(
        x=alt.X("v:Q", title=title), color=alt.Color("label:N", scale=scale, legend=None),
        tooltip=[alt.Tooltip("label:N", title="kelompok"), alt.Tooltip("v:Q", title=title),
                 alt.Tooltip("engaged:Q", title="duel (n)")])
    text = base.mark_text(align="left", dx=4, color="#191919").encode(x="v:Q", text=alt.Text("v:Q", format=".0f"))
    return (bars + text).properties(height=130)


def render() -> None:
    st.title("Saya vs donk")
    if not c.require_data():
        return
    v = c.data_version()
    A, D = c.engagements(v), c.deaths(v)
    f1, f2, f3 = st.columns(3)
    maps = ["semua"] + sorted(A["map"].unique().to_list())
    mp = f1.selectbox("Map", maps)
    wp = f2.selectbox("Senjata", ["semua", "rifle", "sniper", "pistol", "smg", "heavy"])
    ap = f3.selectbox("Musuh muncul", ["semua", "crosshair", "edge"],
                      format_func={"semua": "semua", "crosshair": "dekat crosshair", "edge": "dari samping"}.get)
    flt = bm.Filters(map=None if mp == "semua" else mp, weapon=None if wp == "semua" else wp,
                     appear=None if ap == "semua" else ap)
    F = flt.apply(A)
    T = bm.mechanics(F, ["group"])
    if T.is_empty():
        st.info("Tidak ada duel untuk filter ini.")
        return

    cols = st.columns(2)
    for i, (col, title, hint) in enumerate(PANELS):
        with cols[i % 2]:
            st.markdown(f"**{title}** · {hint}")
            st.altair_chart(_bars(T, col, title), width="stretch")
    st.caption("Median pada duel (pemain menembak atau memberi damage). n per kelompok ada di tabel.")
    st.dataframe(T, hide_index=True, width="stretch")

    st.subheader("Penyebab kematian")
    Dm = D.filter(pl.col("map") == flt.map) if flt.map else D
    R = bm.death_rates(Dm, ["group"])
    long = R.unpivot(index=["group", "kematian"], on=[f"pct_{t}" for t in TAGS], variable_name="tag", value_name="pct") \
        .with_columns(pl.col("tag").str.replace("pct_", "").replace_strict(c.TAG_ID).alias("tag"),
                      pl.col("group").replace_strict(c.LABELS).alias("label"))
    scale = alt.Scale(domain=[c.LABELS[g] for g in c.COLORS], range=list(c.COLORS.values()))
    st.altair_chart(alt.Chart(alt.Data(values=long.to_dicts())).mark_bar(cornerRadiusEnd=4).encode(
        y=alt.Y("label:N", title=None, axis=None, sort=list(c.LABELS.values())),
        x=alt.X("pct:Q", title="% kematian oleh musuh"),
        color=alt.Color("label:N", scale=scale, legend=alt.Legend(orient="top", title=None)),
        row=alt.Row("tag:N", title=None, header=alt.Header(labelAngle=0, labelAlign="left"),
                    sort=[c.TAG_ID[t] for t in TAGS]),
        tooltip=[alt.Tooltip("label:N", title="kelompok"), "tag:N", alt.Tooltip("pct:Q", format=".0f"),
                 alt.Tooltip("kematian:Q", title="n kematian")],
    ).properties(height=60), width="content")
    if flt.weapon or flt.appear:
        st.caption("Filter senjata dan cara muncul hanya berlaku untuk metrik mekanik, bukan penyebab kematian.")

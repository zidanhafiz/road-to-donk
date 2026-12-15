"""Halaman detail match: metrik vs kamu & donk, timeline ronde, kematian bertag."""

from __future__ import annotations

from pathlib import Path

import altair as alt
import polars as pl
import streamlit as st

from road_to_donk import store
from road_to_donk.dashboard import coach_section
from road_to_donk.dashboard import common as c
from road_to_donk.match_report import compare, compare_label, death_note, tag_compare


def _timeline(R: pl.DataFrame) -> alt.Chart:
    base = alt.Chart(alt.Data(values=R.with_columns(
        pl.when(pl.col("hasil") == "Menang").then(pl.lit("M")).otherwise(pl.lit("K")).alias("hk"),
        pl.when(pl.col("mati")).then(pl.lit("mati")).otherwise(pl.lit("")).alias("m"),
        (pl.col("kill").cast(pl.String) + pl.lit("K")).alias("kk"),
    ).to_dicts())).encode(x=alt.X("round_num:O", title="ronde", axis=alt.Axis(labelAngle=0)))
    tip = [alt.Tooltip("round_num:O", title="ronde"), alt.Tooltip("sisi:N"), alt.Tooltip("hasil:N"),
           alt.Tooltip("kill:Q"), alt.Tooltip("tag:N", title="tag kematian"),
           alt.Tooltip("duel_menang:Q", title="duel menang"), alt.Tooltip("duel:Q", title="duel")]
    rect = base.mark_rect(cornerRadius=4, stroke="white", strokeWidth=2).encode(
        y=alt.value(0), y2=alt.value(34),
        color=alt.Color("hasil:N", scale=alt.Scale(domain=["Menang", "Kalah"], range=[c.GOOD, c.CRITICAL]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=tip,
    )
    hk = base.mark_text(color="white", fontWeight="bold", fontSize=13).encode(y=alt.value(17), text="hk:N")
    kk = base.mark_text(fontSize=12, color="#191919").encode(y=alt.value(50), text="kk:N", tooltip=tip)
    mm = base.mark_text(fontSize=11, color="#666666").encode(y=alt.value(66), text="m:N", tooltip=tip)
    return (rect + hk + kk + mm).properties(height=78)


def render() -> None:
    st.title("Review match")
    if not c.require_data():
        return
    demo_id = c.select_match("match_select")
    if not demo_id:
        return
    player = c.PLAYER
    meta = store.read_meta(demo_id)
    tr = meta["tick_rate"]
    M = c.match_table().filter(pl.col("demo_id") == demo_id).row(0, named=True)
    A, D = c.engagements(), c.deaths()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Skor", f"{M['rounds_won']}-{M['rounds_lost']}", help=M["hasil"])
    k2.metric("K/D", f"{M['kills']}/{M['deaths']}")
    k3.metric("Menang duel", f"{M['duel_win_pct']:.0f}%" if M["duel_win_pct"] is not None else "-")
    k4.metric("Time-to-damage", f"{M['ttd_ms']:.0f} ms" if M["ttd_ms"] is not None else "-")
    if M.get("faceit_url"):
        st.markdown(f"[Buka match room FACEIT]({M['faceit_url']})")

    coach_section.render(demo_id, player)

    st.subheader("Mekanik: match ini vs kamu biasanya vs donk")
    cmp = compare(A, demo_id, player, M["map"])
    cmp = cmp.with_columns(pl.col("row").map_elements(lambda r: compare_label(r, M["map"]), return_dtype=pl.String)) \
        .rename({"row": "pembanding",
        "engaged": "duel", "xh_med_deg": "crosshair °", "ttd_med_ms": "TTD ms", "tts_med_ms": "tembak pertama ms",
        "pct_acc_speed": "akurat %", "pct_edge": "musuh dari samping %", "pct_duel_win": "menang duel %"})
    st.dataframe(cmp, hide_index=True, width="stretch")
    st.caption("Median pada duel (kamu menembak atau memberi damage). Crosshair ° hanya musuh yang muncul dekat crosshair.")

    st.subheader("Ronde")
    R = c.round_table(demo_id, player)
    st.altair_chart(_timeline(R), width="stretch")
    c1, c2 = st.columns([3, 1])
    rnd = c1.selectbox("Tonton ronde di radar", R["round_num"].to_list(),
                       format_func=lambda r: f"Ronde {r}", key="round_pick")
    if c2.button("Buka radar replay", width="stretch"):
        row = R.filter(pl.col("round_num") == rnd).row(0, named=True)
        st.session_state["replay"] = {"demo_id": demo_id, "player": player, "round": rnd, "tick": row["freeze_end_tick"]}
        st.switch_page(st.session_state["_pages"]["replay"])

    st.subheader("Penyebab kematian")
    tc = tag_compare(D, demo_id, player).select(
        pl.col("tag").replace_strict(c.TAG_ID).alias("arti"),
        pl.format("{}/{}", "n_this", "deaths_this").alias("match ini"),
        pl.col("pct_this").alias("% match ini"),
        pl.col("pct_other_matches").alias("% kamu biasanya"),
        pl.col("pct_donk_faceit").alias("% donk FACEIT"),
    )
    st.dataframe(tc, hide_index=True, width="stretch")

    st.subheader("Kematian, urut prioritas")
    st.caption(f"Di CS2: `playdemo {Path(meta['path']).stem}`, lalu salin perintah `demo_gototick` (5 detik sebelum mati).")
    my = D.filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player)).sort(
        ["priority", "round_num"], descending=[True, False])
    for i, r in enumerate(my.iter_rows(named=True), 1):
        with st.container(border=True):
            a, b, cc = st.columns([3, 5, 2])
            mm, ss = divmod(int(r["time_in_round_s"]), 60)
            killer = f"{r['killer']} ({r['killer_weapon']}{', HS' if r['headshot'] else ''})" if r["killer"] \
                else f"({r['killer_weapon']})"
            a.markdown(f"**#{i} · Ronde {r['round_num']} · {mm}:{ss:02d}**  \n{killer}")
            tags = ", ".join(c.tag_label(t) for t in r["tags"]) or "tanpa tag"
            b.markdown(f"**{tags}**  \n{death_note(r, tr)}")
            b.code(f"demo_gototick {r['goto_tick']}", language=None)
            if cc.button("Radar", key=f"radar_{r['death_tick']}", width="stretch"):
                st.session_state["replay"] = {"demo_id": demo_id, "player": player, "round": r["round_num"],
                                              "tick": r["goto_tick"]}
                st.switch_page(st.session_state["_pages"]["replay"])

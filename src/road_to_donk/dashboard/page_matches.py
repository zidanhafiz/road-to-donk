"""Halaman Match: daftar match jkowi + peringatan demo yang belum diunduh."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import polars as pl
import streamlit as st

from road_to_donk import faceit
from road_to_donk.dashboard import common as c


def _missing_demos(M: pl.DataFrame) -> list[dict]:
    """Match di riwayat FACEIT (sync terakhir) yang demonya belum ada di data, < 30 hari."""
    have = set(M["faceit_match_id"].drop_nulls().to_list()) if "faceit_match_id" in M.columns else set()
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    out = []
    for h in faceit.history():
        if h["match_id"] in have or not h.get("started_at"):
            continue
        if datetime.fromisoformat(h["started_at"]) >= cutoff:
            out.append(h)
    return out


def render() -> None:
    st.title("Match saya")
    if not c.require_data():
        return
    v = c.data_version()
    M = c.match_table(v)
    A = c.engagements(v)
    donk = A.filter((pl.col("group") == "donk FACEIT") & pl.col("engaged"))

    elo = c.elo()
    last5 = M.head(5)["demo_id"].to_list()
    mine5 = A.filter(pl.col("demo_id").is_in(last5) & (pl.col("player") == c.PLAYER) & pl.col("engaged"))
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Match dianalisis", M.height)
    if elo:
        prev = elo[-2]["elo"] if len(elo) > 1 else None
        k2.metric("Elo FACEIT", elo[-1]["elo"], delta=(elo[-1]["elo"] - prev) if prev else None,
                  help=f"Snapshot terakhir {elo[-1]['at'][:16]} (level {elo[-1]['level']})")
    else:
        k2.metric("Elo FACEIT", "-", help="Isi FACEIT_API_KEY di .env lalu Sync FACEIT di halaman Ingest")
    ttd5, ttd_d = mine5["ttd_ms"].median(), donk["ttd_ms"].median()
    k3.metric("Time-to-damage, 5 match terakhir", f"{ttd5:.0f} ms" if ttd5 else "-",
              delta=f"{ttd5 - ttd_d:+.0f} ms vs donk" if ttd5 else None, delta_color="inverse")
    acc5, acc_d = mine5["accurate_speed"].mean(), donk["accurate_speed"].mean()
    k4.metric("Tembakan pertama akurat, 5 match terakhir", f"{acc5 * 100:.0f}%" if acc5 is not None else "-",
              delta=f"{(acc5 - acc_d) * 100:+.0f} poin vs donk" if acc5 is not None else None)

    miss = _missing_demos(M)
    if miss:
        st.warning(f"{len(miss)} match FACEIT 30 hari terakhir belum ada demonya. Demo FACEIT hilang setelah 30 hari.")
        st.markdown("\n".join(f"- {h['started_at'][:16].replace('T', ' ')} · [{h['match_id']}]({h['faceit_url']})"
                              for h in miss[:10]))
    if not M["date_known"].all():
        st.caption("Tanggal bertanda ~ = perkiraan dari waktu unduh demo. Sync FACEIT (halaman Ingest) untuk tanggal asli.")

    show = M.select(
        pl.col("match_no").alias("#"), "tanggal", "map",
        pl.format("{}-{}", "rounds_won", "rounds_lost").alias("skor"), "hasil",
        pl.format("{}/{}", "kills", "deaths").alias("K/D"),
        pl.col("engaged").alias("duel"),
        pl.col("duel_win_pct").alias("menang duel %"),
        pl.col("xh_deg").alias("crosshair °"),
        pl.col("ttd_ms").alias("TTD ms"),
        pl.col("acc_pct").alias("akurat %"),
        pl.col("top_tag").replace_strict(c.TAG_ID, default=None).alias("penyebab mati utama"),
        "demo_id",
    )
    st.caption("Klik satu baris untuk membuka review match.")
    ev = st.dataframe(show, hide_index=True, width="stretch",
                      on_select="rerun", selection_mode="single-row", key="match_list")
    rows = ev.selection.rows if ev and ev.selection else []
    if rows:
        st.session_state["demo_id"] = show["demo_id"][rows[0]]
        st.switch_page(st.session_state["_pages"]["match"])

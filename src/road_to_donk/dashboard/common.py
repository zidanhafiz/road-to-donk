"""Streamlit helpers shared by the dashboard pages: colors, labels, match picker.

Data loading lives in `road_to_donk.views` (no Streamlit, shared with the API); it is re-exported
here so pages can keep using `c.match_table()` etc.
"""

from __future__ import annotations

import polars as pl
import streamlit as st

from road_to_donk import faceit, views
from road_to_donk.views import (  # noqa: F401  (re-exported for the pages)
    PLAYER,
    data_version,
    deaths,
    donk_reference,
    engagements,
    ghost_rows,
    has_data,
    kills_per_match,
    missing_demos,
)

RESULT_ID = {"win": "Menang", "loss": "Kalah", "draw": "Seri"}

# Fixed dataviz category slots (same as the report charts)
COLORS = {"jkowi": "#257de0", "donk FACEIT": "#f47230", "donk pro": "#00b894"}
LABELS = {"jkowi": "jkowi (saya)", "donk FACEIT": "donk (FACEIT)", "donk pro": "donk (turnamen)"}
GOOD, CRITICAL = "#0aac23", "#dc3c3d"  # status: won / lost (always paired with a text label)
TAG_ID = {
    "lost_first_sight": "Lihat duluan, kalah duel",
    "moving_shot": "Menembak sambil bergerak",
    "seen_from_edge": "Musuh dari samping / tak terlihat",
    "crossfire": "Kena crossfire",
    "flashed": "Sedang kena flash",
    "not_traded": "Tidak di-trade",
}


def match_table(player: str = PLAYER) -> pl.DataFrame:
    """views.match_table plus Indonesian display columns: hasil, tanggal (~ = estimated date)."""
    return views.match_table(player).with_columns(
        pl.col("result").replace_strict(RESULT_ID).alias("hasil"),
        pl.when(pl.col("date_known")).then(pl.col("date")).otherwise(pl.lit("~") + pl.col("date")).alias("tanggal"),
    )


def round_table(demo_id: str, player: str = PLAYER) -> pl.DataFrame:
    """views.round_table with the Indonesian column names the Review match timeline uses."""
    return views.round_table(demo_id, player).select(
        "round_num", "winner", "freeze_end_tick", "end_tick", "team",
        pl.col("kills").alias("kill"), pl.col("died").alias("mati"), pl.col("tags").list.join(", ").alias("tag"),
        "death_tick", "goto_tick", pl.col("duels").alias("duel"), pl.col("duels_won").alias("duel_menang"),
        pl.col("side").alias("sisi"), pl.col("result").replace_strict(RESULT_ID).alias("hasil"),
    )


def elo() -> list[dict]:
    return faceit.elo_history()


def require_data() -> bool:
    if not has_data():
        st.info("Belum ada data. Buka halaman **Ingest demo** untuk memproses demo di folder `demos/`.")
        return False
    return True


def tag_label(t: str | None) -> str:
    return TAG_ID.get(t, t or "-")


def select_match(key: str, player: str = PLAYER) -> str | None:
    """Match selectbox; defaults to the match picked on another page (session_state['demo_id'])."""
    M = match_table(player)
    if M.is_empty():
        st.info("Belum ada match.")
        return None
    ids = M["demo_id"].to_list()
    labels = {r["demo_id"]: f"#{r['match_no']} · {r['tanggal']} · {r['map']} · {r['rounds_won']}-{r['rounds_lost']} "
              f"({r['hasil']}) · {r['demo_id']}" for r in M.iter_rows(named=True)}
    cur = st.session_state.get("demo_id")
    idx = ids.index(cur) if cur in ids else 0
    demo_id = st.selectbox("Match", ids, index=idx, format_func=labels.get, key=key)
    st.session_state["demo_id"] = demo_id
    return demo_id

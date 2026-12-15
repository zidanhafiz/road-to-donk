"""Loader data ber-cache dan helper bersama untuk halaman dashboard."""

from __future__ import annotations

import polars as pl
import streamlit as st

from road_to_donk import benchmark as bm
from road_to_donk import faceit, store
from road_to_donk.config import DATA_DIR, PLAYERS
from road_to_donk.deaths import TAGS, assign_round

# Slot kategori dataviz tetap (sama dengan grafik report)
COLORS = {"jkowi": "#257de0", "donk FACEIT": "#f47230", "donk pro": "#00b894"}
LABELS = {"jkowi": "jkowi (saya)", "donk FACEIT": "donk (FACEIT)", "donk pro": "donk (turnamen)"}
GOOD, CRITICAL = "#0aac23", "#dc3c3d"  # status: menang / kalah (selalu dengan label teks)
TAG_ID = {
    "lost_first_sight": "Lihat duluan, kalah duel",
    "moving_shot": "Menembak sambil bergerak",
    "seen_from_edge": "Musuh dari samping / tak terlihat",
    "crossfire": "Kena crossfire",
    "flashed": "Sedang kena flash",
    "not_traded": "Tidak di-trade",
}
PLAYER = "jkowi"


def data_version() -> tuple:
    """Kunci cache: berubah setiap kali ingest atau sync menulis ulang data gabungan."""
    files = ["engagements.parquet", "deaths.parquet", "matches.parquet", "faceit/matches.json", "faceit/elo.json"]
    return tuple((DATA_DIR / f).stat().st_mtime if (DATA_DIR / f).exists() else 0 for f in files)


def has_data() -> bool:
    return (DATA_DIR / "engagements.parquet").exists() and (DATA_DIR / "matches.parquet").exists()


@st.cache_data(show_spinner=False)
def engagements(_v: tuple) -> pl.DataFrame:
    return bm.with_group(store.load_combined())


@st.cache_data(show_spinner=False)
def deaths(_v: tuple) -> pl.DataFrame:
    return bm.with_group(store.load_deaths())


@st.cache_data(show_spinner=False)
def kills_per_match(_v: tuple) -> pl.DataFrame:
    """Kill ke musuh di ronde live, per (demo, pemain), dari event kill."""
    rows = []
    for m in store.load_matches().iter_rows(named=True):
        sid = PLAYERS[m["player"]].steamid
        t = store.read_demo_tables(m["demo_id"], ["kills", "rounds"])
        k = assign_round(t["kills"], t["rounds"])
        rows.append({"demo_id": m["demo_id"], "player": m["player"], "kills": k.filter(
            (pl.col("attacker_steamid") == sid) & (pl.col("victim_side") != pl.col("attacker_side"))).height})
    return pl.DataFrame(rows)


@st.cache_data(show_spinner=False)
def match_table(_v: tuple, player: str = PLAYER) -> pl.DataFrame:
    """Satu baris per match pemain: hasil, K/D, metrik kunci, tag dominan."""
    X = store.load_matches().filter(pl.col("player") == player)
    A = engagements(_v).filter(pl.col("player") == player)
    D = deaths(_v).filter(pl.col("player") == player)
    kills = kills_per_match(_v).filter(pl.col("player") == player).drop("player")
    mech = A.filter("engaged").group_by("demo_id").agg(
        pl.len().alias("engaged"),
        pl.col("crosshair_err_deg").median().round(1).alias("xh_deg"),
        pl.col("ttd_ms").median().round(0).alias("ttd_ms"),
        pl.col("accurate_speed").mean().mul(100).round(0).alias("acc_pct"),
        (pl.col("outcome") == "win").mean().mul(100).round(0).alias("duel_win_pct"),
    )
    E = D.filter(pl.col("kill_type") == "enemy")
    tagsum = E.group_by("demo_id").agg(*[pl.col(t).fill_null(False).sum().alias(t) for t in TAGS])
    dom = tagsum.unpivot(index="demo_id", variable_name="tag", value_name="n").filter(
        (pl.col("n") > 0) & (pl.col("tag") != "not_traded")
    ).sort("n", descending=True).group_by("demo_id", maintain_order=True).first()
    d = D.group_by("demo_id").agg(pl.len().alias("deaths"))
    return (
        X.join(kills, on="demo_id", how="left")
        .join(d, on="demo_id", how="left")
        .join(mech, on="demo_id", how="left")
        .join(dom.select("demo_id", pl.col("tag").alias("top_tag"), pl.col("n").alias("top_tag_n")), on="demo_id", how="left")
        .with_columns(
            pl.when(pl.col("rounds_won") > pl.col("rounds_lost")).then(pl.lit("Menang"))
            .when(pl.col("rounds_won") < pl.col("rounds_lost")).then(pl.lit("Kalah"))
            .otherwise(pl.lit("Seri")).alias("hasil"),
            pl.coalesce(pl.col("started_at").str.slice(0, 10),
                        pl.lit("~") + pl.col("file_time").str.slice(0, 10)).alias("tanggal"),
        )
        .sort("match_no", descending=True)
    )


@st.cache_data(show_spinner=False)
def demo_meta(demo_id: str, _v: tuple) -> dict:
    return store.read_meta(demo_id)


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
    """Selectbox match; default = match yang dipilih di halaman lain (session_state['demo_id'])."""
    M = match_table(data_version(), player)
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

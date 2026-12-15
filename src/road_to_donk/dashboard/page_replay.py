"""Halaman radar replay 2D per ronde."""

from __future__ import annotations

import polars as pl
import streamlit as st

from road_to_donk import store
from road_to_donk.dashboard import common as c
from road_to_donk.dashboard.replay import build_payload, render_html


@st.cache_data(show_spinner="Menyiapkan replay...", max_entries=8)
def _html(demo_id: str, round_num: int, player: str, start: int | None, _v: tuple) -> str:
    return render_html(build_payload(demo_id, round_num, player, start))


def render() -> None:
    st.title("Radar replay")
    if not c.require_data():
        return
    v = c.data_version()
    X = store.load_matches()
    target = st.session_state.get("replay") or {}

    players = sorted(X["player"].unique().to_list(), key=lambda p: p != c.PLAYER)
    a, b, cc = st.columns([1, 4, 1])
    player = a.selectbox("Pemain", players, index=players.index(target.get("player", c.PLAYER))
                         if target.get("player", c.PLAYER) in players else 0)
    Xp = X.filter(pl.col("player") == player).sort("match_no", descending=True)
    ids = Xp["demo_id"].to_list()
    labels = {r["demo_id"]: f"#{r['match_no']} · {r['map']} · {r['rounds_won']}-{r['rounds_lost']} · {r['source']} · {r['demo_id']}"
              for r in Xp.iter_rows(named=True)}
    want = target.get("demo_id") or st.session_state.get("demo_id")
    demo_id = b.selectbox("Match", ids, index=ids.index(want) if want in ids else 0, format_func=labels.get)
    rounds = pl.read_parquet(store.demo_dir(demo_id) / "rounds.parquet").filter(~pl.col("is_knife_round"))
    rlist = rounds["round_num"].to_list()
    want_r = target.get("round") if target.get("demo_id") == demo_id else None
    rnd = cc.selectbox("Ronde", rlist, index=rlist.index(want_r) if want_r in rlist else 0)
    start = target.get("tick") if target.get("demo_id") == demo_id and target.get("round") == rnd else None

    D = c.deaths(v).filter((pl.col("demo_id") == demo_id) & (pl.col("player") == player) & (pl.col("round_num") == rnd))
    for r in D.iter_rows(named=True):
        tags = ", ".join(c.tag_label(t) for t in r["tags"]) or "tanpa tag"
        st.caption(f"{player} mati di ronde ini oleh {r['killer'] or r['killer_weapon']}: {tags}")

    st.iframe(_html(demo_id, rnd, player, start, v), height=900 if _two_level(demo_id) else 1060)
    st.caption("Spasi = putar/jeda, ← → = 5 detik. Klik penanda timeline untuk lompat ke 3 detik sebelum kill. "
               "Bot tidak ditampilkan. Posisi diambil 16×/detik dan dihaluskan.")


def _two_level(demo_id: str) -> bool:
    return (store.read_meta(demo_id) or {}).get("map_name") in {"de_nuke", "de_train", "de_vertigo"}

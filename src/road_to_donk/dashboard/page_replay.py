"""Halaman radar replay 2D per ronde."""

from __future__ import annotations

import polars as pl
import streamlit as st

from road_to_donk import ghost as gh
from road_to_donk import store
from road_to_donk.config import GHOST_LOOSE_DISTANCE
from road_to_donk.dashboard import common as c
from road_to_donk.dashboard.replay import build_payload, render_html


@st.cache_data(show_spinner="Menyiapkan replay...", max_entries=8)
def _html(demo_id: str, round_num: int, player: str, start: int | None, ghost_key: tuple | None,
          _ghost: dict | None, _v: tuple) -> str:
    # ghost_key (query_id, rank) menjadi kunci cache; _ghost berisi barisnya
    return render_html(build_payload(demo_id, round_num, player, start, ghost=_ghost))


@st.cache_data(show_spinner="Mencari situasi donk yang mirip...", max_entries=16)
def _ghost_rows(demo_id: str, player: str, _v: tuple) -> list[dict]:
    g = gh.ghost_table(player, demo_id=demo_id)
    return g.sort("round_num", "first_seen_tick", "rank").to_dicts() if g.height else []


def _ghost_picker(demo_id: str, player: str, rnd: int, v: tuple) -> dict | None:
    """Pilih engagement pemain di ronde ini dan salah satu engagement donk yang paling mirip."""
    if player == gh.GHOST_PLAYER:
        return None
    rows = [r for r in _ghost_rows(demo_id, player, v) if r["round_num"] == rnd]
    if not rows:
        st.caption("Ghost donk: tidak ada engagement di ronde ini yang punya pembanding donk.")
        return None
    queries = list(dict.fromkeys(r["query_id"] for r in rows))
    first = {r["query_id"]: r for r in rows if r["rank"] == 1}

    def qlabel(q):
        if q is None:
            return "tanpa ghost"
        r = first[q]
        return (f"{r['round_time']:.0f}s · {r['p_place'] or '?'} → musuh di {r['e_place'] or '?'} · "
                f"{r['mates_alive']}v{r['enemies_alive']} {r['weapon_class']} · "
                f"{gh.fmt_situation(r['team_equip'], r['bomb_planted'])} · {gh.fmt_util(r)} · kamu: {r['outcome']}")

    a, b = st.columns([3, 2])
    q = a.selectbox("Ghost donk untuk engagement", [None, *queries], format_func=qlabel, key=f"ghostq-{demo_id}-{rnd}")
    if q is None:
        return None
    opts = [r for r in rows if r["query_id"] == q]
    pick = b.radio("Situasi donk", opts, horizontal=True, key=f"ghostr-{q}",
                   format_func=lambda r: f"#{r['rank']} {r['ghost_outcome']} (jarak {r['distance']:.1f}, "
                                         f"{gh.fmt_situation(r['ghost_team_equip'], r['ghost_bomb_planted'])}, "
                                         f"{gh.fmt_util(r, 'ghost_')})")
    if pick["distance"] > GHOST_LOOSE_DISTANCE:
        st.caption(f"Jarak {pick['distance']:.1f}: situasi donk ini cukup berbeda (posisi, waktu, jumlah hidup, "
                   "senjata, ekonomi tim, atau granat). Anggap sebagai gambaran kasar, bukan pembanding langsung.")
    return pick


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

    ghost = _ghost_picker(demo_id, player, rnd, v)
    if ghost:  # mulai 3 detik sebelum titik sinkron
        start = max(0, ghost["first_seen_tick"] - int(3 * (store.read_meta(demo_id) or {}).get("tick_rate", 64)))
    key = (ghost["query_id"], ghost["rank"]) if ghost else None
    st.iframe(_html(demo_id, rnd, player, start, key, ghost, v), height=940 if _two_level(demo_id) else 1100)
    st.caption("Spasi = putar/jeda, ← → = 5 detik. Klik penanda timeline untuk lompat ke 3 detik sebelum kill. "
               "Bot tidak ditampilkan. Posisi diambil 16×/detik dan dihaluskan. Ghost donk berasal dari demo lain, "
               "digeser waktunya supaya saat donk pertama melihat musuhnya sama dengan saat kamu melihat musuhmu.")


def _two_level(demo_id: str) -> bool:
    return (store.read_meta(demo_id) or {}).get("map_name") in {"de_nuke", "de_train", "de_vertigo"}

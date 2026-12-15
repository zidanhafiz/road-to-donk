"""Bagian "Review AI coach" di halaman Review match.

Menampilkan review tersimpan (data/coach/) bila ada. Membuat review baru memanggil Claude API
(berbayar), jadi hanya terjadi lewat tombol; review yang sudah ada dibuat ulang hanya setelah
konfirmasi eksplisit.
"""

from __future__ import annotations

import streamlit as st

from road_to_donk import coach
from road_to_donk.config import COACH_COST_HINT, COACH_KEY_ENV, COACH_MODEL

COST = COACH_COST_HINT.get(COACH_MODEL, "berbayar")


def _generate(demo_id: str, player: str, force: bool) -> None:
    with st.spinner(f"Claude ({COACH_MODEL}) sedang menulis review, biasanya 20–60 detik..."):
        try:
            out = coach.review(demo_id, player=player, force=force)
        except Exception as e:  # tampilkan di halaman, jangan jatuhkan dashboard
            st.error(f"Gagal membuat review: {type(e).__name__}: {e}")
            return
    coach.write_md(out)
    st.rerun()


def _show(out: dict, demo_id: str, player: str) -> None:
    r = out["review"]
    deaths = {d["rank"]: d for d in out["input"]["deaths"]}
    if not out["passed"]:
        st.warning("Review ini tidak lolos cek angka/rujukan setelah 2 percobaan. Masalah:\n\n"
                   + "\n".join(f"- {p}" for p in out["attempts"][-1]["problems"]))
    st.markdown(r["summary"])

    st.markdown("**3 kesalahan terbesar**")
    for i, k in enumerate(r["mistakes"], 1):
        ref = ", ".join(f"#{n}" for n in k["death_ranks"])
        st.markdown(f"{i}. **{k['title']}**{f' (kematian {ref})' if ref else ''}. {k['explanation']}")

    st.markdown("**Tonton ulang**")
    for i, m in enumerate(r["moments"]):
        d = deaths.get(m["death_rank"], {})
        with st.container(border=True):
            a, b, cc = st.columns([2, 6, 2])
            a.markdown(f"**#{m['death_rank']} · Ronde {m['round']} · {d.get('time', '?')}**")
            b.markdown(m["what_to_watch"])
            b.code(f"demo_gototick {m['goto_tick']}", language=None)
            if cc.button("Radar", key=f"coach_radar_{i}", width="stretch"):
                st.session_state["replay"] = {"demo_id": demo_id, "player": player, "round": m["round"],
                                              "tick": m["goto_tick"]}
                st.switch_page(st.session_state["_pages"]["replay"])

    st.markdown("**Latihan minggu ini**")
    for d in r["drills"]:
        st.markdown(f"- **{d['name']}** (untuk: {d['for_mistake']}). {d['how']}")

    served = {a.get("served_by") for a in out["attempts"]} - {None, out["model"]}
    tok_in = sum(a["input_tokens"] for a in out["attempts"])
    tok_out = sum(a["output_tokens"] for a in out["attempts"])
    fallback = f" (fallback ke {', '.join(served)})" if served else ""
    st.caption(f"{out['model']}{fallback}, "
               f"{len(out['attempts'])} percobaan, {tok_in}/{tok_out} token, {out['created_at']}. "
               "Semua angka dicek otomatis terhadap data match; angka ms adalah perkiraan sisi server.")


def render(demo_id: str, player: str) -> None:
    st.subheader("Review AI coach")

    out = coach.load_cached(demo_id)
    if out is None:
        if not coach.has_key():
            st.info(f"Isi `{COACH_KEY_ENV}` (API key Anthropic) di file `.env` untuk memakai AI coach.")
            return
        st.caption("Claude membaca angka match ini (tanpa nickname pemain lain) dan menulis 3 kesalahan "
                   "terbesar, momen untuk ditonton ulang, dan latihan minggu ini.")
        if st.button(f"Buat review AI ({COST})", type="primary", key="coach_generate"):
            _generate(demo_id, player, force=False)
        return

    if coach.is_stale(out):
        st.caption("Review ini dibuat dengan versi prompt/input lama. Buat ulang untuk versi terbaru.")
    _show(out, demo_id, player)
    if coach.has_key():
        with st.expander("Buat ulang review"):
            ok = st.checkbox(f"Ya, buat ulang (berbayar, {COST}); review sekarang akan diganti",
                             key=f"coach_confirm_{demo_id}")
            if st.button("Buat ulang", disabled=not ok, key="coach_regenerate"):
                _generate(demo_id, player, force=True)

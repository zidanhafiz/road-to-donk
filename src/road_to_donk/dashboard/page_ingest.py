"""Halaman Ingest: proses demo baru, unggah demo, dan sync FACEIT, tanpa terminal."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from road_to_donk import faceit, pipeline, store
from road_to_donk.config import DEMOS_DIR, PIPELINE_VERSION
from road_to_donk.parse import demo_id_from_path


def _pending() -> list[Path]:
    done = {m["demo_id"] for m in store.all_metas() if m.get("pipeline_version") == PIPELINE_VERSION}
    return [p for p in pipeline.discover(DEMOS_DIR) if demo_id_from_path(p) not in done]


def _run(paths: list[Path]) -> None:
    with st.status(f"Memproses {len(paths)} demo...", expanded=True) as status:
        failed = 0
        for p in paths:
            try:
                st.write(pipeline.ingest(p, log=st.write))
            except Exception as e:  # tampilkan, lanjut ke demo berikutnya
                failed += 1
                st.error(f"{p.name}: {type(e).__name__}: {e}")
        store.rebuild_combined()
        st.cache_data.clear()
        status.update(label=f"Selesai: {len(paths) - failed} berhasil, {failed} gagal",
                      state="error" if failed else "complete")


def render() -> None:
    st.title("Ingest demo")
    st.markdown("Unduh demo dari match room FACEIT ke folder `demos/` (demo turnamen ke `demos/pro/`), "
                "lalu proses di sini. `.dem.zst` diekstrak otomatis.")

    pend = _pending()
    if pend:
        st.write(f"**{len(pend)} demo baru** di `demos/`:")
        st.code("\n".join(str(p) for p in pend), language=None)
        if st.button("Proses demo baru", type="primary"):
            _run(pend)
            if st.session_state.get("_pages"):
                st.session_state.pop("demo_id", None)
                st.page_link(st.session_state["_pages"]["match"], label="Buka review match terbaru", icon="➡️")
    else:
        st.success("Semua demo di `demos/` sudah diproses.")

    st.subheader("Unggah demo")
    up = st.file_uploader("File .dem atau .dem.zst", type=["dem", "zst"], accept_multiple_files=True)
    pro = st.checkbox("Demo turnamen (simpan di demos/pro/)")
    if up and st.button("Simpan dan proses"):
        target = DEMOS_DIR / "pro" if pro else DEMOS_DIR
        target.mkdir(parents=True, exist_ok=True)
        saved = []
        for f in up:
            dst = target / Path(f.name).name
            dst.write_bytes(f.getbuffer())
            saved.append(dst)
        _run(saved)

    st.subheader("FACEIT")
    if faceit.api_key():
        st.write("Ambil tanggal & skor match, snapshot Elo, dan daftar match yang demonya belum diunduh.")
        if st.button("Sync FACEIT"):
            with st.spinner("Menghubungi FACEIT Data API..."):
                msg = faceit.sync([m.get("path", "") for m in store.all_metas()])
            store.rebuild_combined()
            st.cache_data.clear()
            st.info(msg)
    else:
        st.info("Opsional: buat server-side API key di developers.faceit.com, lalu tulis `FACEIT_API_KEY=...` "
                "di file `.env` di root proyek. Setelah itu tombol Sync FACEIT muncul di sini.")

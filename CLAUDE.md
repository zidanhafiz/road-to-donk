# road-to-donk

Tool analisis demo CS2 pribadi untuk Zidan (FACEIT `jkowi`): membandingkan permainannya dengan donk (`donk666`) dan memberi review per match. Bagian dari challenge konten FACEIT level 3 → 10.

## Baca dulu
- `docs/roadmap.md`: konteks, phase, rencana kerja, dan log keputusan. **Sumber utama untuk tahu apa yang sedang dikerjakan.**
- `docs/research-brief.md`: riset sumber data, biaya, risiko visibility, dan hasil spike.
- `docs/plans/migration-plan.md`: rencana Phase 6, migrasi dashboard Streamlit ke aplikasi web lokal FastAPI + React.
- `docs/plans/improvement-plan.md`: rencana Phase 7, Game Review di replay 2D (eval bar, momen berlabel, teks coaching per ronde, saran dari situasi serupa donk/pro) dan death summary.

## Stack
- Python 3.12 + uv, pytest. Entry point CLI: `road-to-donk import|ingest|list|report|coach|ghost|dashboard` (`cli.py`).
- awpy 3.7 (parser demo, ray-cast visibility), zstandard (demo `.dem.zst`), Polars + NumPy.
- Penyimpanan: Parquet + `meta.json` per demo di `data/` (tanpa database).
- Output: matplotlib (grafik 16:9), dashboard Streamlit lokal (`dashboard/`) dengan radar replay canvas HTML sendiri.
- AI coach: Anthropic SDK, structured output Pydantic (`coach.py`). FACEIT Data API opsional dan sedang ditunda (`faceit.py`).

## Arsitektur
Pipeline batch, semua pembaca memakai file hasilnya:
`pipeline.ingest`: dekompresi → `parse` → `visibility` → `engagement` → `metrics`/`deaths` → `store` (Parquet).
Pembaca: `report`/`match_report`/`benchmark`/`charts` (→ `output/`), `dashboard/`, `coach`.
Konstanta definisi ada di `config.py`. Bila definisi berubah, naikkan `PIPELINE_VERSION` supaya demo lama diproses ulang.

## Aturan
- Jangan commit demo (`demos/`, `*.dem*`) atau `data/`. Keduanya sudah di `.gitignore`.
- "Musuh terlihat" = ray-cast + FOV, bukan flag spotted.
- Fitur konteks hanya boleh memakai info yang diketahui pemain saat itu.
- Kerjakan bertahap, tunjukkan hasil tiap langkah, commit kecil per tugas.
- Perubahan definisi metrik atau engagement dicatat di log keputusan `docs/roadmap.md`.
- Dokumen rencana baru (per phase atau fitur besar) ditaruh di `docs/plans/` dan ditautkan dari `docs/roadmap.md` serta bagian "Baca dulu" di atas.
- API key (`LLM_API_KEY`, `FACEIT_API_KEY`) hanya di `.env`, tidak di-commit.
- Bahasa: docstring dan komentar kode **bahasa Inggris saja**. Kode baru atau yang diubah langsung Inggris; saat menerjemahkan docstring definisi, arti harus tetap sama persis. Dokumen di `docs/` dan file ini tetap Bahasa Indonesia. Teks UI dua bahasa (Inggris default, Indonesia opsi).
- AI coach tidak boleh mengarang angka: semua angka di review harus ada di input (ditegakkan `check_review`).

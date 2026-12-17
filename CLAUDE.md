# road-to-donk

Tool analisis demo CS2 pribadi untuk Zidan (FACEIT `jkowi`): membandingkan permainannya dengan donk (`donk666`) dan memberi review per match. Bagian dari challenge konten FACEIT level 3 → 10.

## Baca dulu
- `docs/roadmap.md`: konteks, phase, rencana kerja, dan log keputusan. **Sumber utama untuk tahu apa yang sedang dikerjakan.**
- `docs/research-brief.md`: riset sumber data, biaya, risiko visibility, dan hasil spike.
- `docs/plans/migration-plan.md`: rencana dan hasil Phase 6, migrasi dashboard Streamlit ke aplikasi web lokal FastAPI + React.
- `docs/plans/ui-polish-plan.md`: keputusan desain UI aplikasi web (tema gelap, token, komponen bersama `web/src/ui/`), dari analisis Leetify.
- `docs/plans/improvement-plan.md`: rencana Phase 7, Game Review di replay 2D (eval bar, momen berlabel, teks coaching per ronde, saran dari situasi serupa donk/pro) dan death summary.
- `docs/plans/daily-app-plan.md`: rencana Phase 8, aplikasi harian: demo mentah dihapus setelah dianalisis (versi dipecah parse/analisis), bagian Penyimpanan, launcher tanpa terminal.
- `docs/plans/review-tabs-plan.md`: rencana Phase 9, halaman Review match jadi tab, statistik mekanik General/Aim/Utility/Trades/Clutches vs donk (`match_stats.py`), satu review AI gabungan yang ringkas.

## Stack
- Python 3.12 + uv, pytest. Entry point CLI: `road-to-donk import|ingest|analyze|list|report|coach|ai|ghost|winprob|snapshots|moments|references|preaim|dashboard|install-shortcut` (`cli.py`); `dashboard` menjalankan aplikasi web. Pemakaian harian lewat ikon desktop: `launcher.py` (dijalankan `pythonw`) menyalakan server tersembunyi (`dashboard --idle-exit 300`, berhenti sendiri saat tidak ada halaman/job) dan membuka jendela app Edge; manifest PWA di `web/public/`.
- awpy 3.7 (parser demo, ray-cast visibility), zstandard (demo `.dem.zst`), Polars + NumPy.
- Penyimpanan: Parquet + `meta.json` per demo di `data/` (tanpa database).
- Output: matplotlib (grafik 16:9) dan aplikasi web lokal: API FastAPI (`api/`, 127.0.0.1:8502) yang juga menyajikan frontend React (`web/`: Vite, React, TypeScript strict, TanStack Query, react-i18next, Recharts, lucide-react, font Inter + Rajdhani self-hosted, radar replay canvas sendiri, tampilan OBS `/obs/*`). Halaman memakai komponen dan token bersama (`web/src/ui/`, `web/src/styles/tokens.css`). Build frontend ke `src/road_to_donk/api/static/` (tidak di-commit).
- Review AI: Anthropic SDK, structured output Pydantic (`review_ai.py`; Phase 9: satu review singkat per match menggantikan AI coach `coach.py`, yang kini hanya CLI). FACEIT Data API opsional dan sedang ditunda (`faceit.py`).

## Arsitektur
Pipeline batch, semua pembaca memakai file hasilnya:
`pipeline.ingest`: dekompresi → `parse` (+ `snapshots`, state semua pemain 2 Hz) → `visibility` → `engagement` → `metrics`/`deaths` → `store` (Parquet).
Pembaca: `report`/`match_report`/`benchmark`/`charts` (→ `output/`), `views`/`replay` → `api/` → `web/`, `match_stats` (statistik tab Mekanik: penghitung per demo, cache `stats_<player>.json`), `coach` (CLI saja), `winprob` (tabel peluang menang, `data/models/`), `moments` (momen berlabel per ronde, cache per demo), `death_cost` (kematian urut peluang menang hilang), `references`/`references_match` (rujukan pro G5, cache per match), `preaim` (peta pre-aim donk G6), `review_text` (teks review G7: kunci + parameter, kata-kata di `web/src/locales/review/`), `review_ai` (AI opsional G8, default mati; review match ringkas + jelaskan ronde, batas panjang `AI_MAX_CHARS`; pengaturan di `data/settings.json`). Label manual (G0) dan tanggal match yang diisi manual di `labels/` (di-commit, `labels.py`, `match_dates.py`).
Job berat (ingest, analyze, import, sync FACEIT) lewat antrean `jobs.py`; ingest dan analyze satu proses anak per demo.
Demo mentah dihapus setelah ingest berhasil (`rawfiles.py`; Phase 8): `data/parsed/<demo_id>/` adalah satu-satunya salinan. Kartu Penyimpanan di halaman Ingest: `api/routes/storage.py`. Server untuk launcher: `appinfo.py` (sidik jari kode di `/api/health`), `api/activity.py` (idle exit, `POST /api/ping`), `POST /api/server/stop`.
Tipe TypeScript dibuat dari spec OpenAPI (`web/src/api/openapi.json`); test gagal bila spec atau tipe tertinggal.
Konstanta definisi ada di `config.py`. Dua versi: `ANALYSIS_VERSION` (pairs, engagement, metrik, kematian; dibuat ulang dari Parquet oleh `analyze`, tanpa file demo) dan `PARSE_VERSION` (tabel hasil parse; butuh file demo). Bila definisi berubah, naikkan versi yang sesuai supaya demo lama diproses ulang.

## Aturan
- Jangan commit demo (`demos/`, `*.dem*`) atau `data/`. Keduanya sudah di `.gitignore`.
- Setelah ingest, kode tidak boleh membaca file demo lagi: semua fitur memakai Parquet di `data/parsed/`. Fitur baru yang butuh data dari demo = perubahan parse (aditif, naikkan `PARSE_VERSION`).
- "Musuh terlihat" = ray-cast + FOV, bukan flag spotted.
- Perubahan parse wajib aditif: kolom/tabel baru saja, jangan hapus atau ubah arti kolom yang ada (file demo dihapus setelah ingest; `tests/fixtures/parse_schema_v7.json` menjaga ini). Kode analisis memperlakukan kolom/tabel yang tidak ada sebagai "tidak diketahui".
- Fitur konteks hanya boleh memakai info yang diketahui pemain saat itu.
- Kerjakan bertahap, tunjukkan hasil tiap langkah, commit kecil per tugas.
- Perubahan definisi metrik atau engagement dicatat di log keputusan `docs/roadmap.md`.
- Dokumen rencana baru (per phase atau fitur besar) ditaruh di `docs/plans/` dan ditautkan dari `docs/roadmap.md` serta bagian "Baca dulu" di atas.
- API key (`LLM_API_KEY`, `FACEIT_API_KEY`) hanya di `.env`, tidak di-commit.
- Bahasa: docstring dan komentar kode **bahasa Inggris saja**. Kode baru atau yang diubah langsung Inggris; saat menerjemahkan docstring definisi, arti harus tetap sama persis. Dokumen di `docs/` dan file ini tetap Bahasa Indonesia. Teks UI dua bahasa (Inggris default, Indonesia opsi).
- Review AI tidak boleh mengarang angka: semua angka di review harus ada di input (ditegakkan `review_ai.check_review`/`check_round`, dan `coach.check_review` untuk CLI coach).

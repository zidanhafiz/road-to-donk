# Phase 6: migrasi ke aplikasi web lokal (FastAPI + React)

_Disusun 15 Des 2026, diperbarui hari yang sama setelah dicek terhadap kode (keamanan endpoint, teks Indonesia di data API, fitur Ingest yang belum terpetakan, cache API). Rencana kerja untuk Claude Code. Keputusan ringkasnya ada di log keputusan `docs/roadmap.md`; dokumen ini berisi alasan, arsitektur target, dan tahapan._

## 1. Keputusan

**road-to-donk menjadi aplikasi web lokal yang di-host sendiri: backend FastAPI (Python) dan frontend React, jalan di `localhost`, dipasang dengan `git clone` + `uv`.** Bukan aplikasi desktop dan bukan SaaS.

Dasar keputusan (jawaban Zidan, 15 Des 2026):

| Pertanyaan | Jawaban | Akibat |
|---|---|---|
| Siapa penggunanya? | Sekarang hanya Zidan. Nanti mungkin publik: siapa saja bisa clone dan memakai sendiri | Self-hosted per orang. Tidak perlu akun, server, atau biaya hosting; demo tidak pernah keluar dari PC pemilik |
| Di mana dipakai? | Di PC setelah sesi main, dan di stream/video | Tampilan harus layak tayang. Halaman localhost bisa dimuat langsung sebagai **Browser Source OBS**, jendela desktop tidak semudah itu |
| Berapa waktu untuk rebuild? | Beberapa minggu | Cukup untuk API + 6 halaman + tampilan OBS. Tidak cukup untuk installer, auto-update, dan code signing desktop |

Opsi yang ditolak:
- **Tetap Streamlit.** Seluruh skrip di-rerun setiap interaksi, layout sulit dibuat layak tayang, dan tidak bisa membuat tampilan OBS dengan ukuran tetap.
- **Tauri/Electron.** Ukuran bundle didominasi Python sidecar (perkiraan 250–400 MB untuk polars, numpy, awpy, dan data map), jadi selisih Tauri vs Electron kecil. Packaging PyInstaller untuk awpy rumit, dan fitur desktop (tray, pantau folder) belum dibutuhkan. Frontend React yang dibangun di Phase 6 tetap bisa dibungkus Tauri nanti bila perlu.
- **Multi-user / SaaS.** Bertentangan dengan prinsip roadmap ("bukan SaaS", "tool melayani grinding"). Butuh auth, antrean job, server dengan RAM 3–6 GB per parse, dan menangani data pemain lain.

## 2. Batasan

- **Pipeline analisis tidak diubah.** `parse`, `visibility`, `engagement`, `metrics`, `deaths`, `ghost`, `coach`, dan definisi datanya tetap. Phase 6 hanya mengganti lapisan tampilan dan cara menjalankan ingest. Perubahan definisi tetap mengikuti aturan lama (log keputusan + `PIPELINE_VERSION`).
- **Penyimpanan tetap Parquet** + `meta.json` per demo. DuckDB hanya ditambahkan bila API butuh SQL. Tidak ada server database.
- **Streamlit tetap jalan** sampai React setara (tahap 6.7). Tool harus bisa dipakai setiap habis main selama migrasi.
- **Hanya listen di localhost** (keputusan lama tetap berlaku). Tanpa CORS sama sekali, juga di mode dev: Vite mem-proxy `/api`, jadi browser hanya melihat satu origin.
- **Localhost saja tidak cukup untuk endpoint yang mengubah sesuatu.** Halaman web lain yang terbuka di browser yang sama bisa mengirim request ke `127.0.0.1:<port>`: form POST biasa tidak kena preflight CORS, dan DNS rebinding bisa membaca endpoint GET. Padahal `POST /coach` berbayar dan `POST /ingest` menjalankan proses. Maka:
  - tolak request yang header `Host`-nya bukan `127.0.0.1` atau `localhost` (mis. `TrustedHostMiddleware`);
  - semua POST/PUT/PATCH/DELETE wajib `Content-Type: application/json`, atau header `X-Requested-With` untuk upload multipart. Keduanya memaksa preflight CORS, yang tidak pernah diizinkan app ini. Request tidak aman dengan `Origin` di luar localhost juga ditolak;
  - `POST /ingest` menerima `demo_id` dari daftar `GET /api/demos/pending`, bukan path bebas. Upload hanya menulis ke `demos/` atau `demos/pro/` dengan nama file yang sudah dibersihkan.
- **Pengguna tidak butuh Node.js.** Node hanya untuk pengembangan frontend. Hasil build React disajikan oleh FastAPI.
- **UI dua bahasa: Inggris (default) dan Indonesia** (keputusan Zidan, 15 Des 2026). API mengirim kunci stabil berbahasa Inggris (mis. tag `moving_shot`, nama kolom), bukan label terjemahan; frontend yang menerjemahkan. Pilihan bahasa disimpan di browser; tampilan OBS menerima `?lang=id|en`.
  - Kode sekarang masih menghasilkan teks Indonesia di dalam data. Semuanya harus menjadi field terstruktur sebelum dipakai API (6.1):
    - `match_report.death_note()` → `match_summary()["death_list"][].note` berupa kalimat ("kamu lihat … dtk lebih dulu", "kena flash rekan"). Ganti dengan field angka/kunci (selisih first-seen dalam detik, `flashed_by`, `crossfire_viewers`, `teammates_alive`, dst.); kalimatnya disusun frontend. `death_note` tetap dipakai report Markdown.
    - `dashboard/common.match_table`: nilai `Menang/Kalah/Seri` dan kolom `tanggal` → `result: win|loss|draw` dan `date` (+ penanda tanggal perkiraan dari `file_time`).
    - `ghost.fmt_situation`, `ghost.fmt_util`, dan `replay.build_ghost()["info"]` ("jarak …") → kirim angka mentah (`team_equip`, `bomb_planted`, granat, `distance`).
    - Label dan definisi metrik di `coach.METRICS`/`coach.TAG_DEFS` ikut bahasa prompt (6.4).

## 3. Kondisi awal (diukur 15 Des 2026, 20 demo)

| Ukuran | Nilai |
|---|---|
| Demo mentah `demos/` | 7,9 GB: 20 `.dem` (±265 MB) + 17 `.zst` dari match yang sama (±183 MB) |
| Data parse `data/` | 460 MB, ±23 MB per demo, hampir semuanya `ticks` dan `pairs` |
| Tabel gabungan (engagements, metrics, deaths, matches) | ±170 KB total |
| Baca satu `ticks.parquet` | 20 MB di disk -> 169 MB di RAM (1,36 juta baris), 0,04 detik |
| Parse satu demo (terkecil, 166 MB) | 7,6 detik, **puncak RAM ±3,1 GB** |
| `.venv` | 619 MB, + 119 MB data map awpy di `~/.awpy` |
| Dashboard Streamlit | 6 halaman + `coach_section`, ±1.000 baris Python + `replay_player.html` 234 baris |

Catatan: data di atas diukur sebelum `PIPELINE_VERSION` 5–6 (tabel economy, bomb, granat di ticks) dan sebelum demo ghost donk ditambahkan. Diukur ulang di 6.1 (lihat "Hasil 6.1"): puncak parse jauh lebih besar dari angka di atas.

## 4. Arsitektur target

```
Browser / OBS Browser Source
   │  http://127.0.0.1:<port>
   ▼
FastAPI (proses ringan, target <300 MB RAM saat idle)
   ├─ /api/...      JSON, dibaca dari Parquet lewat Polars (scan_parquet + filter, lazy)
   ├─ /             hasil build React (file statis)
   └─ job ingest ─► proses anak per demo (`road-to-donk ingest <path>`), satu per satu.
                    Puncak RAM 3–6 GB ada di proses anak; selesai = memori kembali ke OS.

data/ (Parquet, tidak berubah)        demos/ (.dem/.zst, tidak berubah)
```

### Struktur repo

```
src/road_to_donk/          analisis (tidak berubah)
src/road_to_donk/api/      baru: FastAPI
  app.py                   app, mount static, startup
  routes/                  matches, match, progress, benchmark, replay, maps, ghost, coach, faceit, ingest
  schemas.py               model Pydantic untuk respons (sumber tipe TypeScript)
  jobs.py                  antrean ingest (subprocess, satu per satu, status in-memory)
  static/                  hasil build React (tidak di-commit; lihat 6.8)
web/                       baru: frontend React + TypeScript + Vite
src/road_to_donk/dashboard/   Streamlit, dihapus di 6.7
```

### Pilihan teknologi frontend

- **React + TypeScript + Vite.** TypeScript karena kontrak data cukup banyak dan tipe bisa dibuat otomatis dari OpenAPI FastAPI (`openapi-typescript`), sehingga backend dan frontend tidak diam-diam berbeda.
- **TanStack Query** untuk fetch dan cache, **React Router** untuk halaman dan URL OBS.
- **Library grafik:** Recharts (dipilih di 6.2 dari Recharts dan ECharts). Kriteria: rapi di 1920×1080, format angka dan tanggal per locale (`en`/`id`, mis. `0.5` vs `0,5`), warna jkowi vs donk konsisten dengan grafik matplotlib sekarang.
- **Radar replay** tetap canvas 2D sendiri (port dari `replay_player.html`), bukan library peta. Beban kecil: ±10 pemain × 16 Hz × ±115 detik ≈ 18 ribu titik per ronde.

### Endpoint awal (dipetakan ke fungsi yang sudah ada)

| Endpoint | Sumber | Dipakai di |
|---|---|---|
| `GET /api/players` | `views.players` (pemain yang punya match, default dulu) | Radar replay |
| `GET /api/matches` | `views.match_table` + `views.recent_form` (5 match terakhir vs donk) | Match |
| `GET /api/matches/{demo_id}` | `match_report.match_summary` + `views.round_table` dalam satu respons | Review match, Radar replay |
| `GET /api/matches/{demo_id}/coach` | `coach.load_cached` | Review match |
| `POST /api/matches/{demo_id}/coach` | `coach.review` (**berbayar**, butuh konfirmasi eksplisit di UI) | Review match |
| `GET /api/progress` | `views.progress` (metrik + % tag kematian per match, garis donk) | Progres |
| `GET /api/benchmark?map=&weapon=&appear=` | `benchmark` | Saya vs donk |
| `GET /api/replay/{demo_id}/{round}?ghost_query=&ghost_rank=&start=` | `replay.build_payload(embed_radar=False)`, lazy per ronde, 16 Hz | Radar replay |
| `GET /api/maps/{map}/radar.png?lower=` | `awpy.data.radar_path` | Radar replay |
| `GET /api/matches/{demo_id}/ghosts?round=` | `views.ghost_rows` (pilihan ghost per engagement, rank 1..k, tanda `loose`) | Radar replay |
| `GET /api/faceit` | `faceit.elo_history`, `views.missing_demos`, status API key | Match, Progres |
| `POST /api/faceit/sync` | `faceit.sync` (butuh `FACEIT_API_KEY`) | Ingest demo |
| `GET /api/demos/pending`, `POST /api/ingest`, `GET /api/jobs/{id}` | `pipeline.discover`, `jobs.py` | Ingest demo |
| `POST /api/demos/upload` | tulis ke `demos/` atau `demos/pro/`, lalu antre ingest | Ingest demo |
| `POST /api/import` | `importer.import_new` (arsip `.rar` demo turnamen), lalu antre ingest | Ingest demo |

Endpoint yang bergantung pada pemain menerima parameter `player` (default dari `config`, sekarang `jkowi`), tidak memakai `PLAYER`/`"jkowi"` yang di-hardcode. Halaman Radar replay sekarang sudah bisa memilih donk sebagai pemain, dan 6.8 memindahkan identitas ke file konfigurasi; dengan parameter sejak awal, skema API tidak perlu berubah nanti.

Logika yang sekarang ada di `dashboard/common.py` dan `dashboard/replay.py` dipindah ke modul non-Streamlit (mis. `road_to_donk/views.py` dan `road_to_donk/replay.py`) supaya bisa dipakai API dan Streamlit sekaligus selama transisi. `render_html` dan `replay_player.html` tetap di `dashboard/` karena khusus Streamlit.

**Cache di API.** Streamlit memakai `st.cache_data` dengan kunci `common.data_version()` (mtime file gabungan). API butuh pengganti: cache in-memory kecil (mis. dict per fungsi) dengan kunci yang sama, dicek setiap request. Tanpa cache, `kills_per_match` membaca `kills` dan `rounds` semua demo di setiap request dan target <200 ms lewat begitu jumlah demo bertambah. Setiap proses anak ingest memanggil `store.rebuild_combined()` (lewat CLI `ingest`), jadi mtime berubah dan cache otomatis basi; tidak perlu invalidasi manual.

**Path data.** `config.DATA_DIR`/`DEMOS_DIR` relatif terhadap direktori kerja (`Path("data")`). Server yang dijalankan dari folder lain diam-diam tampil "belum ada data". Path di-resolve dari root proyek (atau konfigurasi, 6.8).

## 5. Tahapan

Perkiraan dalam hari kerja efektif, dikerjakan di sela main. Setiap tahap: satu tugas per langkah, tunjukkan hasil, commit kecil (aturan `CLAUDE.md`).

Total 6.0–6.7 ±17,5–23,5 hari efektif, ditambah 6.8 ±3–5 hari. Bila dikerjakan di sela main, perkirakan ±1,5–2 bulan kalender, bukan "beberapa minggu".

### 6.0 Persiapan (±0,5 hari)
- Pasang Node LTS untuk pengembangan. Tambah `web/node_modules/`, `web/dist/`, dan `src/road_to_donk/api/static/` ke `.gitignore`.
- Tambah dependency `fastapi` dan `uvicorn`. Sekalian deklarasikan `pydantic` secara eksplisit (sekarang hanya ikut lewat `anthropic`).

Selesai bila: `uv run` dan `npm run dev` jalan di mesin Zidan.

**Hasil (15 Des 2026):** Node v26.13.0 + npm 11.20.0 sudah terpasang (fnm), tidak perlu pasang ulang. Ditambahkan `fastapi` 0.168.1, `uvicorn` 0.57.0, `pydantic` 2.14.4 (eksplisit); ketiganya ter-import lewat `uv run`, 50 test lulus. `npm run dev` baru bisa dicek di 6.2 karena proyek `web/` dibuat di sana. Catatan: `uv add` gagal bila dashboard Streamlit sedang jalan (`road-to-donk.exe` terkunci); matikan dulu.

### 6.1 Lapisan API (±3–4 hari)
- Pindahkan logika baca data dari `dashboard/common.py` dan `dashboard/replay.py` ke modul non-Streamlit. Streamlit memakai modul baru itu (tidak ada perubahan tampilan). Perbarui import di `tests/test_replay.py`.
- Ganti teks Indonesia di data dengan field terstruktur (daftar di bagian 2). Report Markdown dan Streamlit tetap menampilkan kalimat yang sama.
- FastAPI dengan endpoint di bagian 4 dan skema Pydantic per respons, termasuk parameter `player`.
- Cache API berkunci `data_version()` dan resolve path data dari root proyek (bagian 4).
- Gambar radar lewat endpoint sendiri dengan header cache, bukan base64 di payload replay (sekarang `_map()` menyisipkan PNG ±100–220 KB, dua kali untuk Nuke/Train/Vertigo, di setiap ronde).
- Keamanan: cek header `Host`, POST wajib JSON, ingest hanya menerima `demo_id` dari daftar pending (bagian 2). Test bahwa request dengan `Host` asing dan POST non-JSON ditolak.
- `jobs.py`: ingest sebagai proses anak, satu per satu, status (antre, jalan, selesai, gagal + pesan) yang bisa di-poll.
- `road-to-donk serve` menjalankan API di 127.0.0.1 (Streamlit tetap lewat `dashboard`). `serve` hanya untuk masa transisi; di 6.7 `dashboard` menjalankan FastAPI + React dan `serve` dihapus, supaya pengguna hanya kenal satu perintah.
- Test dengan `fastapi.testclient` di atas data sintetis kecil, tanpa demo.
- Ukur ulang: RAM proses API saat idle dan setelah membuka replay, ukuran payload replay per ronde (tanpa radar), puncak RAM parse demo terbesar.

Selesai bila: semua data yang dipakai 6 halaman Streamlit tersedia lewat API, tanpa teks Indonesia di respons; Streamlit masih jalan; test lulus; angka ukuran dicatat di dokumen ini.

**Hasil 6.1 (15 Des 2026).** Selesai dalam 5 commit: logika data pindah ke `views.py`/`replay.py` (cache berkunci `data_version()`); data terstruktur berbahasa Inggris (`match_summary` dengan `facts`, `summary_text()` untuk report dan coach); kerangka FastAPI + penjaga request + `serve`; 11 endpoint baca; `jobs.py` + endpoint tulis. Output Streamlit, report Markdown, dan input coach dicek byte-identik dengan sebelumnya (146 file), jadi review coach berbayar yang tersimpan tetap valid. 101 test lulus.

Ukuran (mesin Zidan, 32 GB RAM, 12 thread; 61 demo, 10 match jkowi):

| Ukuran | Hasil | Target |
|---|---|---|
| Puncak RAM ingest, demo terbesar (turnamen Nuke, 510 MB) | **10,6 GB terpakai, 13,0 GB committed**, 27 dtk, data parse 35 MB | (dulu diperkirakan 3–6 GB) |
| Puncak RAM ingest, demo FACEIT biasa (Mirage, 292 MB) | 6,5 GB terpakai, 7,6 GB committed, 15 dtk, data parse 21 MB | |
| Proses API idle | 77 MB terpakai (420 MB committed) | < 300 MB ✓ |
| Proses API setelah semua halaman + replay 210 ronde | puncak 442 MB, stabil ±315 MB setelah diulang (tidak bocor) | |
| Request pertama setelah start (`/api/matches`) | 211 ms (memuat tabel gabungan + kill 61 demo) | < 200 ms, lewat sedikit sekali saja |
| Request lain, dingin / hangat | 3–79 ms / 4–45 ms | < 200 ms ✓ |
| Payload replay per ronde (210 ronde, 6 map) | median 220 KB, p95 342 KB, maks 469 KB (gzip median 47 KB) | ±1–2 MB ✓ |
| Waktu replay per ronde | median 35 ms, p95 58 ms, maks 79 ms | |
| Gambar radar (terpisah, di-cache browser 1 hari) | 78–219 KB per lantai | |

Cara ukur: ingest penuh (`pipeline.ingest(force=True)`) di proses terpisah dengan `store` diarahkan ke folder sementara (data asli tidak tersentuh), puncak dari `GetProcessMemoryInfo`; RAM API dari `Get-Process` pada proses `serve`.

### 6.2 Kerangka frontend (±2 hari)
- Vite + React + TypeScript di `web/`, routing, layout, navigasi, token warna (jkowi, donk, ghost ungu seperti sekarang).
- i18n: library terjemahan (kandidat: react-i18next), file `web/src/locales/en.json` dan `id.json`, pemilih bahasa, format angka per locale (`0.5` vs `0,5`). Label tag kematian dan nama metrik pindah dari `match_report.TAG_LABEL` dan `dashboard/common.TAG_ID` (Indonesia) ke file terjemahan, begitu juga kalimat catatan kematian, label situasi ghost, dan hasil match (bagian 2). Test yang gagal bila sebuah kunci ada di satu bahasa tapi tidak di bahasa lain.
- Tipe TypeScript dibuat dari OpenAPI. Lapisan fetch dengan TanStack Query.
- Pilih library grafik (kriteria di bagian 4).
- Mode dev: Vite proxy ke API. Mode biasa: FastAPI menyajikan `web/dist`.

Selesai bila: satu halaman contoh (daftar match) tampil dengan data asli lewat API.

**Hasil 6.2 (15 Des 2026).** Selesai dalam 5 commit. Kriteria terpenuhi: halaman Match (`web/src/pages/Matches.tsx`) menampilkan 10 match jkowi dari `/api/matches`, dicek di browser 1920×1080 dalam dua bahasa; angka KPI sama dengan rumus halaman Streamlit.
- Stack: Vite 8, React 19, TypeScript 7 (strict), React Router 8, TanStack Query 5, openapi-fetch, i18next/react-i18next, Recharts 3, vitest, oxlint. Bundle produksi 371 KB JS (118 KB gzip) + 4 KB CSS.
- i18n: `en.json`/`id.json`; bahasa dipilih dari `?lang=` (OBS, tidak disimpan) > pilihan tersimpan > Inggris. Kunci terjemahan bertipe (typo gagal build). Test: kunci atau `{{placeholder}}` yang hanya ada di satu bahasa gagal (vitest); tag, grup, baris perbandingan, jenis kill, dan fakta kematian dari API tanpa terjemahan gagal (`tests/test_locales.py`).
- Pembulatan angka di web = Python (`roundingMode: "halfEven"`): 62,5 tampil 62 seperti di report Markdown dan input AI coach, bukan 63. Ditemukan saat membandingkan KPI dengan Streamlit.
- Tipe dari OpenAPI: `python -m road_to_donk.api.openapi` menulis `web/src/api/openapi.json` (di-commit), `npm run gen:api` membuat `schema.d.ts`. Dua penjaga: pytest gagal bila API berubah tanpa spec baru, vitest gagal bila spec berubah tanpa tipe baru (checksum).
- Catatan alat: belum ada generator tipe OpenAPI yang mendukung TypeScript 7 (paket TS 7 tidak lagi berisi API compiler JavaScript). `openapi-typescript` dijalankan terpisah lewat `npm exec` dengan TypeScript 5.9 sendiri; proyek tetap TS 7. Hapus isolasi ini setelah `openapi-typescript` mendukung TS 7.
- Library grafik: Recharts (bagian 7). Komponen `MetricLine` siap untuk halaman Progres.

### 6.3 Radar replay + ghost donk (±4–5 hari, prioritas pertama)
- Port `replay_player.html` ke komponen React: interpolasi posisi 16 Hz, arah pandang, FOV, tembakan, smoke, kill feed, timeline, map dua lantai berdampingan.
- Overlay ghost donk: pilih engagement lalu salah satu dari 3 situasi terdekat, track donk ungu putus-putus, catatan "kurang mirip".
- Tombol salin `demo_gototick` untuk tick yang sedang tampil.

Selesai bila: semua fitur halaman Radar replay Streamlit ada; animasi mulus di 1920×1080; nama pemain (input dari demo orang lain) selalu dirender sebagai teks (JSX atau `fillText` canvas), tidak pernah lewat `dangerouslySetInnerHTML`, dan ini ditest. Pengganti test escape `<` di `test_replay.py`, yang hanya relevan untuk HTML Streamlit.

**Hasil 6.3 (15 Des 2026).** Selesai dalam 4 commit, ±1 hari (anggaran 4–5 hari). Kriteria terpenuhi:
- Paritas fitur dengan halaman Radar replay Streamlit, dicek satu per satu: pemilih pemain/match/ronde (tanpa ronde pisau), caption kematian per ronde, ghost donk (engagement, 3 situasi terdekat, catatan "cukup berbeda", mulai 3 detik sebelum titik sinkron), player (putar/jeda, ±5 dtk, kecepatan, slider, penanda timeline yang bisa diklik, jam ronde, `demo_gototick` yang bisa disalin, keyboard), radar dua lantai, smoke, tembakan, FOV, kill feed, legenda. Test `test_replay_page_gets_what_the_streamlit_page_got` membuktikan datanya sama persis dengan yang dipakai Streamlit (payload replay dengan ghost, byte PNG radar, daftar ronde, caption kematian). Logika player (`web/src/replay/engine.ts`) dicek sekali terhadap `replay_player.html` asli pada 15.000 sampel acak: identik.
- Animasi mulus: diukur di iframe 1920×1080 pada ronde terberat dari 1301 ronde (payload 798 KB, ronde turnamen donk) dan ronde dengan tembakan terbanyak (304) plus ghost, pada 1× dan 4×: tidak ada frame yang terlewat di monitor ±200 Hz; kerja kode per frame median 0,1 ms, maks 2,9 ms. Radar selalu muat di layar 1080p (tinggi canvas mengikuti posisinya di halaman).
- Nama pemain hanya dirender sebagai teks: `fillText` di canvas, teks/atribut JSX di DOM, tanpa `dangerouslySetInnerHTML`. Ditest dengan nama `<img src=x onerror=…>` (canvas dan markup server-side).
- Tambahan dibanding Streamlit: semua pilihan ada di URL (`/replay/<demo>/<ronde>?player=&ghost=&rank=&t=`), jadi tautan dan browser source OBS membuka tampilan yang sama; penanda timeline berupa tombol (bisa keyboard); setelah tab disembunyikan replay lanjut, tidak meloncat.

### 6.4 Review match + AI coach (±2–3 hari)
- Ringkasan metrik match vs match lain vs donk, tabel ronde, kematian bertag urut prioritas, tautan ke replay di tick kematian.
- Bagian AI coach: tampilkan cache; tombol buat review menampilkan perkiraan biaya (`COACH_COST_HINT`) dan meminta konfirmasi sebelum `POST`.
- Review coach mengikuti bahasa UI: bahasa jadi parameter prompt (sekarang prompt mewajibkan Bahasa Indonesia) dan bagian dari kunci cache, supaya review Inggris dan Indonesia tidak saling menimpa. Mengubah prompt berarti menaikkan `COACH_INPUT_VERSION` dan dicatat di log keputusan.
- Migrasi cache coach: `coach.cache_path(demo_id, model)` sekarang tanpa bahasa. Review lama yang tidak punya bahasa dianggap `id`, supaya review berbayar yang sudah ada tetap terbaca.

Selesai bila: setara halaman Review match Streamlit, termasuk coach.

**Hasil 6.4 (15 Des 2026).** Selesai. Bahasa review AI coach dikerjakan langsung (`12f9b43`): `lang` jadi parameter prompt dan kunci cache; prompt Indonesia byte identik sehingga versi prompt/input tidak dinaikkan (log keputusan); review lama tetap terbaca sebagai `id`, Markdown-nya identik. Halaman Review match dibuat agen paralel (cabang sendiri, lalu di-merge): KPI, tabel perbandingan mekanik, strip ronde (tiap ronde tautan ke replay di awal ronde), tabel penyebab kematian, kematian urut prioritas dengan catatan, `demo_gototick` yang bisa disalin dan tautan Radar ke tick-nya. Bagian coach: review tersimpan sesuai bahasa UI, buat review hanya setelah konfirmasi biaya di halaman, buat ulang di balik checkbox. Tidak ada panggilan berbayar selama pengerjaan (worktree tanpa `.env`).

### 6.5 Halaman lain (±3–4 hari)
- Match (daftar), Progres (tren per match), Saya vs donk (filter map/senjata/appear), Ingest demo (daftar demo baru, tombol proses, upload demo ke `demos/` atau `demos/pro/`, import arsip `.rar` turnamen, sync FACEIT bila ada API key, progres job dari `jobs.py`). Match dan Progres menampilkan Elo dan match FACEIT yang demonya belum diunduh, seperti sekarang.

Selesai bila: alur demo baru -> tombol proses -> review match berjalan tanpa terminal selain menyalakan server (kriteria Phase 3, sekarang di React).

**Hasil 6.5 (15 Des 2026).** Selesai, oleh dua agen paralel. Progres dan Saya vs donk: semua grafik dan tabel Streamlit, filter dan pilihan metrik di URL, komponen grafik Recharts tanpa fetch (dipakai ulang tampilan OBS), Recharts dimuat lazy sehingga bundle awal tetap ±150 KB gzip. Ingest demo: demo baru, proses semua atau terpilih, upload (tanpa menimpa), import arsip `.rar`, sync FACEIT bila ada key, daftar job live; `JobInfo.demo_id` baru agar job selesai menautkan ke review match. Kriteria diuji ujung ke ujung di worktree terpisah dengan data kosong (demo FACEIT asli disalin): demo baru, proses, selesai ±10 detik, match muncul dan review-nya terbuka; file rusak gagal dengan pesan jelas. Data asli tidak tersentuh.

### 6.6 Tampilan OBS dan konten (±2–3 hari)
- Route khusus ukuran tetap 1920×1080, tanpa navigasi, opsi latar transparan: `/obs/match-card/:demo_id`, `/obs/progress`, `/obs/vs-donk`, `/obs/replay/:demo_id/:round` (dengan parameter ghost).
- Uji sebagai Browser Source di OBS.
- Grafik matplotlib di `output/konten/` tetap ada; dihapus hanya bila tampilan OBS menggantikannya.

Selesai bila: keempat tampilan terlihat benar di OBS pada 1080p.

**Hasil 6.6 (15 Des 2026).** Keempat tampilan dibuat agen paralel; uji di OBS sendiri menunggu Zidan (kriteria selesai). URL (semua menerima `?lang=en|id` dan `?transparent=1`):
- `/obs/replay/<demo>/<ronde>`: parameter sama dengan `/replay` (`player`, `ghost`, `rank`, `t`) plus `autoplay=1`, `speed=`, `loop=1`, `from=`/`to=` (tick, untuk klip). Interact di OBS: spasi putar/jeda, R ulang.
- `/obs/match-card/<demo>` (`?player=`): skor, K/D, mekanik match ini vs biasanya vs donk FACEIT vs donk di map ini, 3 penyebab kematian teratas (tanpa `not_traded`).
- `/obs/progress?metric=&tag=` dan `/obs/vs-donk?map=&weapon=&appear=`: parameter sama dengan halaman aplikasi, jadi cukup salin URL halaman lalu tambah `/obs`.
Diukur di iframe 1920×1080: semua muat tanpa scrollbar dalam dua bahasa (match card dicek di semua 10 match), replay tanpa frame terlewat. Checklist untuk OBS: Browser Source 1920×1080; "Refresh browser when scene becomes active" agar autoplay mulai dari awal; cek latar transparan, kehalusan di 30/60 fps, keterbacaan di output 720p; grafik muncul ±0,5 detik setelah dimuat (muat source sebelum live). Catatan teknis: `ChartBox` mewarnai ulang grafik untuk latar gelap lewat nama class Recharts; nanti lebih rapi dengan prop tema di komponen grafik.

### 6.7 Paritas dan lepas Streamlit (±1–2 hari)
- Checklist paritas per halaman (fitur Streamlit vs React).
- `road-to-donk dashboard` menjalankan FastAPI + React; hapus perintah `serve`. Hapus `dashboard/` Streamlit (termasuk `render_html`, `replay_player.html`, dan test escape-nya) dan dependency `streamlit`.
- Perbarui `README.md`, `CLAUDE.md`, roadmap (tabel status + ringkasan hasil Phase 6).

Selesai bila: Streamlit hilang dari kode dan dependency, test lulus, Zidan sudah memakai versi React untuk minimal satu sesi main.

**Hasil 6.7 (15 Des 2026).** Streamlit dihapus atas keputusan Zidan (log keputusan): `dashboard/` (termasuk `render_html`, `replay_player.html`), test escape-nya, mode radar base64 di `replay.py`, fungsi `death_note` yang hanya dipakai halaman Streamlit, dan dependency `streamlit`. `road-to-donk dashboard` kini menjalankan FastAPI + React di 127.0.0.1:8502 (membuka browser, `--no-browser`, `--port`); `serve` dihapus. README dan CLAUDE.md diperbarui (build frontend, Node, RAM, OBS, bahasa review, cara test dan dev).

Checklist paritas (fitur Streamlit → React):

| Halaman | Fitur Streamlit | React | Catatan |
|---|---|---|---|
| Match | KPI (jumlah match, Elo, TTD dan akurasi 5 match terakhir vs donk), daftar match, peringatan demo FACEIT belum diunduh, tanggal perkiraan `~`, klik baris ke review | ✅ | angka KPI dicek sama dengan rumus Streamlit; pembulatan setengah ke genap seperti Python |
| Review match | pemilih match, KPI + tautan FACEIT, tabel mekanik 4 baris, timeline ronde, tombol radar per ronde, tabel penyebab kematian, kematian urut prioritas dengan catatan, `demo_gototick`, tombol Radar, `playdemo` | ✅ | tiap ronde di strip langsung tautan ke replay (ganti selectbox + tombol) |
| AI coach | review tersimpan, 3 kesalahan, momen + radar, latihan, info model/token, catatan usang, peringatan gagal cek, info tanpa key, buat (biaya) dan buat ulang (konfirmasi) | ✅ | review mengikuti bahasa UI; konfirmasi biaya di halaman |
| Progres | Elo (grafik/angka/info tanpa key), match FACEIT tanpa demo, 5 metrik per match + garis donk, penyebab kematian per match | ✅ | pilihan metrik dan tag di URL |
| Saya vs donk | filter map/senjata/appear, 4 panel mekanik, tabel lengkap, "tidak ada duel", penyebab kematian (filter map saja) | ✅ | filter di URL; penyebab kematian jadi grafik kecil per tag |
| Radar replay | pemilih pemain/match/ronde, caption kematian, ghost donk (engagement, 3 situasi, catatan kurang mirip, mulai 3 dtk sebelum sinkron), player lengkap | ✅ | data dibuktikan identik di 6.3; semua pilihan di URL |
| Ingest demo | daftar demo baru, proses semua, ringkasan dan error per demo, tautan review, upload ke `demos/`/`demos/pro/`, Sync FACEIT | ✅ | tambahan: proses terpilih, import `.rar`, daftar job live |

Sisa kecil untuk nanti (tidak menghalangi): hasil job ingest masih teks CLI berbahasa Indonesia; catatan kematian Inggris "1 teammates alive" (belum sadar jamak); panel crosshair kosong dengan filter "dari samping"; `cost_hint` coach berupa teks berformat Indonesia (frontend mengubahnya); `ChartBox` OBS bergantung pada nama class Recharts.

### 6.8 Siap publik (±3–5 hari, ditunda sampai Zidan mau open source)
- **Identitas tidak di-hardcode.** `config.PLAYERS` (steamid jkowi) dan `faceit.NICKNAME` pindah ke file konfigurasi pengguna (mis. `road-to-donk.toml`, tidak di-commit) dengan contoh `road-to-donk.example.toml`. donk tetap pembanding default.
- **Frontend siap pakai tanpa Node.** CI (GitHub Actions) mem-build `web/` dan melampirkannya di release, atau `serve` mengunduhnya sekali. Pilih di tahap ini.
- **Lisensi.** Tentukan lisensi repo. Cek lisensi gambar radar dan data map awpy (awpy-data) sebelum disebar. Demo tidak pernah ikut repo.
- **Privasi.** Cek seluruh riwayat git: tidak ada `data/`, demo, `output/match/`, nickname pemain lain, atau isi `.env`. (Dicek 15 Des 2026: CSV di `output/` hanya berisi agregat.)
- **Docstring dan komentar Inggris.** Terjemahkan sisa docstring/komentar Indonesia yang belum tersentuh selama 6.1–6.7. Hati-hati di docstring yang berisi definisi (engagement, atribusi tembakan, tag kematian, konteks ghost): arti harus tetap sama persis, cek ulang terhadap log keputusan.
- **README dua bahasa**: `README.md` Inggris (default GitHub) dan `README.id.md` Indonesia, saling tertaut di baris paling atas.
- **README publik**: kebutuhan sistem (RAM: puncak ingest ±7,6 GB committed untuk demo FACEIT dan sampai ±13 GB untuk demo turnamen besar, diukur di 6.1; 16 GB cukup untuk demo FACEIT, 32 GB disarankan untuk demo turnamen, kecuali puncaknya diturunkan dulu (bagian 7); disk ±180 MB per demo bila hanya `.zst` disimpan, +±23 MB data parse), cara import demo FACEIT dan HLTV sendiri, cara isi konfigurasi.
- Uji clone bersih di folder baru, dari nol sampai review match pertama.

Selesai bila: orang lain bisa clone, isi konfigurasi, import demonya sendiri, dan melihat review tanpa bantuan.

## 6. Anggaran performa

| Bagian | Target | Cara |
|---|---|---|
| Proses API idle | < 300 MB RAM (terukur 77 MB; ±315 MB setelah pemakaian berat) | Tidak memuat `ticks`/`pairs` utuh; tabel gabungan kecil boleh di-cache |
| Respons halaman (selain replay) | < 200 ms | Tabel gabungan ±170 KB, dibaca Polars dalam milidetik; hasil olahan (mis. `match_table`, `kills_per_match`) di-cache dengan kunci `data_version()` |
| Payload replay | satu ronde per request, target ±1–2 MB (terukur 6.1: median 220 KB, maks 469 KB untuk ronde jkowi; 6.3: maks 798 KB dari 1301 ronde termasuk turnamen donk) | `scan_parquet` + filter ronde + 16 Hz seperti sekarang; kirim kolom sebagai array, bukan objek per titik; gambar radar terpisah dan di-cache browser |
| Ingest | satu demo per proses anak, tidak paralel | Puncak 7,6–13 GB committed di proses anak (terukur 6.1), dilepas saat selesai |
| Frontend | animasi replay mulus di 1080p; bundle awal < 200 KB gzip (6.2: 118 KB) | Canvas 2D + `requestAnimationFrame`; tidak perlu WebGL; halaman berat dimuat lazy bila perlu |
| Disk | usulan: simpan `.zst` saja setelah ingest (bagian 7) | Pipeline sudah dekompresi sesuai kebutuhan |

## 7. Keputusan terbuka

| Topik | Opsi | Kapan diputuskan |
|---|---|---|
| ~~Bahasa UI~~ | **Diputuskan 15 Des 2026:** dua bahasa, Inggris default, Indonesia opsi | Selesai |
| ~~Bahasa dokumentasi dan komentar kode~~ | **Diputuskan 15 Des 2026:** kode (docstring, komentar) Inggris saja; dokumen internal (`docs/`, `CLAUDE.md`) tetap Indonesia untuk sekarang; README pengguna dua bahasa | Selesai |
| Simpan demo `.dem` setelah ingest | Simpan keduanya (sekarang, ±225 GB per 500 demo) / `.zst` saja (±92 GB per 500 demo) | Kapan saja; tidak memblokir Phase 6 |
| ~~Library grafik~~ | **Diputuskan 15 Des 2026: Recharts** (grafik sama dibandingkan di 6.2: tampilan setara setelah `padding` sumbu x dan `tickCount`; komponen React, 118 KB vs 177 KB gzip) | Selesai |
| Puncak RAM ingest (13 GB untuk demo turnamen besar, 6.1) | Biarkan dan tulis syarat RAM di README / cari penyebab puncak dan turunkan (mis. kolom tick yang dibaca, pemrosesan per ronde); bila mengubah hasil parse, ikuti aturan `PIPELINE_VERSION` | Sebelum 6.8 (rilis publik); tidak memblokir 6.2–6.7 |
| Distribusi build frontend | Release GitHub dari CI / unduh saat `serve` pertama | 6.8 |
| Lisensi repo | mis. MIT | 6.8 |

## 8. Risiko

- **Migrasi menyita waktu main.** Mitigasi: Streamlit tetap jalan sampai 6.7; urutan tahap memprioritaskan yang paling berguna (replay + ghost, review match).
- **Logika tersebar di Streamlit.** Sebagian logika data ada di `dashboard/common.py` dan `dashboard/replay.py`. Mitigasi: 6.1 memindahkannya dulu ke modul biasa yang dites, sebelum menulis UI baru.
- **Kontrak API berubah diam-diam.** Mitigasi: tipe TypeScript dibuat dari OpenAPI; test API di backend.
- **Puncak RAM parse pada demo besar.** Terukur di 6.1: 13 GB committed untuk demo turnamen 510 MB, 7,6 GB untuk demo FACEIT biasa. Di PC 16 GB, demo turnamen besar bisa membuat sistem swap atau gagal. Mitigasi sekarang: proses anak satu per satu. Keputusan menurunkan puncak ada di bagian 7.
- **Lisensi aset map** bisa membatasi rilis publik. Mitigasi: cek di 6.8 sebelum publik, bukan setelahnya.
- **Halaman web lain memicu endpoint berbayar atau ingest** lewat browser pengguna (form POST lintas situs, DNS rebinding). Mitigasi: cek `Host`, POST wajib JSON, ingest hanya dengan `demo_id` (bagian 2), ditest di 6.1.
- **Teks Indonesia ikut terkunci di skema API.** Bila `death_note` dan label lain masuk respons apa adanya, versi Inggris butuh perubahan skema. Mitigasi: ubah ke field terstruktur di 6.1, sebelum frontend dibangun.
- **Jadwal molor.** Total ±21–28 hari efektif termasuk 6.8. Mitigasi: urutan tahap tetap memprioritaskan replay + ghost dan review match; 6.8 boleh ditunda.

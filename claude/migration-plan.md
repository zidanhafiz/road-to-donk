# Phase 6: migrasi ke aplikasi web lokal (FastAPI + React)

_Disusun 15 Des 2026. Rencana kerja untuk Claude Code. Keputusan ringkasnya ada di log keputusan `claude/roadmap.md`; dokumen ini berisi alasan, arsitektur target, dan tahapan._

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
- **Hanya listen di localhost** (keputusan lama tetap berlaku). CORS hanya untuk mode dev.
- **Pengguna tidak butuh Node.js.** Node hanya untuk pengembangan frontend. Hasil build React disajikan oleh FastAPI.
- **UI dua bahasa: Inggris (default) dan Indonesia** (keputusan Zidan, 15 Des 2026). API mengirim kunci stabil berbahasa Inggris (mis. tag `moving_shot`, nama kolom), bukan label terjemahan; frontend yang menerjemahkan. Pilihan bahasa disimpan di browser; tampilan OBS menerima `?lang=id|en`.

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

Catatan: data di atas diukur sebelum `PIPELINE_VERSION` 5–6 (tabel economy, bomb, granat di ticks) dan sebelum demo ghost donk ditambahkan. Ukur ulang di tahap 6.1.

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
  routes/                  matches, match, progress, benchmark, replay, ghost, coach, ingest
  schemas.py               model Pydantic untuk respons (sumber tipe TypeScript)
  jobs.py                  antrean ingest (subprocess, satu per satu, status in-memory)
  static/                  hasil build React (tidak di-commit; lihat 6.8)
web/                       baru: frontend React + TypeScript + Vite
src/road_to_donk/dashboard/   Streamlit, dihapus di 6.7
```

### Pilihan teknologi frontend

- **React + TypeScript + Vite.** TypeScript karena kontrak data cukup banyak dan tipe bisa dibuat otomatis dari OpenAPI FastAPI (`openapi-typescript`), sehingga backend dan frontend tidak diam-diam berbeda.
- **TanStack Query** untuk fetch dan cache, **React Router** untuk halaman dan URL OBS.
- **Library grafik** dipilih di tahap 6.2 (kandidat: Recharts, ECharts). Kriteria: rapi di 1920×1080, label Bahasa Indonesia, warna jkowi vs donk konsisten dengan grafik matplotlib sekarang.
- **Radar replay** tetap canvas 2D sendiri (port dari `replay_player.html`), bukan library peta. Beban kecil: ±10 pemain × 16 Hz × ±115 detik ≈ 18 ribu titik per ronde.

### Endpoint awal (dipetakan ke fungsi yang sudah ada)

| Endpoint | Sumber | Dipakai di |
|---|---|---|
| `GET /api/matches` | `store.load_matches`, `dashboard/common.match_table` | Match |
| `GET /api/matches/{demo_id}` | `match_report.match_summary`, tabel ronde, kematian bertag | Review match |
| `GET /api/matches/{demo_id}/coach` | `coach.load_cached` | Review match |
| `POST /api/matches/{demo_id}/coach` | `coach.review` (**berbayar**, butuh konfirmasi eksplisit di UI) | Review match |
| `GET /api/progress` | tren per match (`report`) | Progres |
| `GET /api/benchmark?map=&weapon=&appear=` | `benchmark` | Saya vs donk |
| `GET /api/replay/{demo_id}/{round}` | `dashboard/replay.py` (sudah lazy per ronde, 16 Hz) | Radar replay |
| `GET /api/ghost/{demo_id}/{engagement_id}` | `ghost` + `replay.ghost_to_replay_tick` | Radar replay |
| `GET /api/demos/pending`, `POST /api/ingest`, `GET /api/jobs/{id}` | `pipeline.discover`, `importer`, `jobs.py` | Ingest demo |

Logika yang sekarang ada di `dashboard/common.py` dan `dashboard/replay.py` dipindah ke modul non-Streamlit (mis. `road_to_donk/views.py` dan `road_to_donk/replay.py`) supaya bisa dipakai API dan Streamlit sekaligus selama transisi.

## 5. Tahapan

Perkiraan dalam hari kerja efektif, dikerjakan di sela main. Setiap tahap: satu tugas per langkah, tunjukkan hasil, commit kecil (aturan `CLAUDE.md`).

### 6.0 Persiapan (±0,5 hari)
- Pasang Node LTS untuk pengembangan. Tambah `web/node_modules/`, `web/dist/`, dan `src/road_to_donk/api/static/` ke `.gitignore`.
- Tambah dependency `fastapi` dan `uvicorn`. Sekalian deklarasikan `pydantic` secara eksplisit (sekarang hanya ikut lewat `anthropic`).

Selesai bila: `uv run` dan `npm run dev` jalan di mesin Zidan.

### 6.1 Lapisan API (±3–4 hari)
- Pindahkan logika baca data dari `dashboard/common.py` dan `dashboard/replay.py` ke modul non-Streamlit. Streamlit memakai modul baru itu (tidak ada perubahan tampilan).
- FastAPI dengan endpoint read-only di bagian 4 dan skema Pydantic per respons.
- `jobs.py`: ingest sebagai proses anak, satu per satu, status (antre, jalan, selesai, gagal + pesan) yang bisa di-poll.
- `road-to-donk serve` menjalankan API di 127.0.0.1 (Streamlit tetap lewat `dashboard`).
- Test dengan `fastapi.testclient` di atas data sintetis kecil, tanpa demo.
- Ukur ulang: RAM proses API saat idle dan setelah membuka replay, ukuran payload replay per ronde, puncak RAM parse demo terbesar.

Selesai bila: semua data yang dipakai 6 halaman Streamlit tersedia lewat API; Streamlit masih jalan; test lulus; angka ukuran dicatat di dokumen ini.

### 6.2 Kerangka frontend (±2 hari)
- Vite + React + TypeScript di `web/`, routing, layout, navigasi, token warna (jkowi, donk, ghost ungu seperti sekarang).
- i18n: library terjemahan (kandidat: react-i18next), file `web/src/locales/en.json` dan `id.json`, pemilih bahasa, format angka per locale (`0.5` vs `0,5`). Label tag kematian dan nama metrik pindah dari `match_report.TAG_LABEL` (Indonesia) ke file terjemahan. Test yang gagal bila sebuah kunci ada di satu bahasa tapi tidak di bahasa lain.
- Tipe TypeScript dibuat dari OpenAPI. Lapisan fetch dengan TanStack Query.
- Pilih library grafik (kriteria di bagian 4).
- Mode dev: Vite proxy ke API. Mode biasa: FastAPI menyajikan `web/dist`.

Selesai bila: satu halaman contoh (daftar match) tampil dengan data asli lewat API.

### 6.3 Radar replay + ghost donk (±4–5 hari, prioritas pertama)
- Port `replay_player.html` ke komponen React: interpolasi posisi 16 Hz, arah pandang, FOV, tembakan, smoke, kill feed, timeline, map dua lantai berdampingan.
- Overlay ghost donk: pilih engagement lalu salah satu dari 3 situasi terdekat, track donk ungu putus-putus, catatan "kurang mirip".
- Tombol salin `demo_gototick` untuk tick yang sedang tampil.

Selesai bila: semua fitur halaman Radar replay Streamlit ada; animasi mulus di 1920×1080; escape nama pemain tetap ditest (setara `test_replay.py`).

### 6.4 Review match + AI coach (±2–3 hari)
- Ringkasan metrik match vs match lain vs donk, tabel ronde, kematian bertag urut prioritas, tautan ke replay di tick kematian.
- Bagian AI coach: tampilkan cache; tombol buat review menampilkan perkiraan biaya (`COACH_COST_HINT`) dan meminta konfirmasi sebelum `POST`.
- Review coach mengikuti bahasa UI: bahasa jadi parameter prompt (sekarang prompt mewajibkan Bahasa Indonesia) dan bagian dari kunci cache, supaya review Inggris dan Indonesia tidak saling menimpa. Mengubah prompt berarti menaikkan `COACH_INPUT_VERSION` dan dicatat di log keputusan.

Selesai bila: setara halaman Review match Streamlit, termasuk coach.

### 6.5 Halaman lain (±3–4 hari)
- Match (daftar), Progres (tren per match), Saya vs donk (filter map/senjata/appear), Ingest demo (daftar demo baru, tombol proses dan import, progres job dari `jobs.py`).

Selesai bila: alur demo baru -> tombol proses -> review match berjalan tanpa terminal selain menyalakan server (kriteria Phase 3, sekarang di React).

### 6.6 Tampilan OBS dan konten (±2–3 hari)
- Route khusus ukuran tetap 1920×1080, tanpa navigasi, opsi latar transparan: `/obs/match-card/:demo_id`, `/obs/progress`, `/obs/vs-donk`, `/obs/replay/:demo_id/:round` (dengan parameter ghost).
- Uji sebagai Browser Source di OBS.
- Grafik matplotlib di `output/konten/` tetap ada; dihapus hanya bila tampilan OBS menggantikannya.

Selesai bila: keempat tampilan terlihat benar di OBS pada 1080p.

### 6.7 Paritas dan lepas Streamlit (±1–2 hari)
- Checklist paritas per halaman (fitur Streamlit vs React).
- `road-to-donk dashboard` menjalankan FastAPI + React. Hapus `dashboard/` Streamlit dan dependency `streamlit`.
- Perbarui `README.md`, `CLAUDE.md`, roadmap (tabel status + ringkasan hasil Phase 6).

Selesai bila: Streamlit hilang dari kode dan dependency, test lulus, Zidan sudah memakai versi React untuk minimal satu sesi main.

### 6.8 Siap publik (±3–5 hari, ditunda sampai Zidan mau open source)
- **Identitas tidak di-hardcode.** `config.PLAYERS` (steamid jkowi) dan `faceit.NICKNAME` pindah ke file konfigurasi pengguna (mis. `road-to-donk.toml`, tidak di-commit) dengan contoh `road-to-donk.example.toml`. donk tetap pembanding default.
- **Frontend siap pakai tanpa Node.** CI (GitHub Actions) mem-build `web/` dan melampirkannya di release, atau `serve` mengunduhnya sekali. Pilih di tahap ini.
- **Lisensi.** Tentukan lisensi repo. Cek lisensi gambar radar dan data map awpy (awpy-data) sebelum disebar. Demo tidak pernah ikut repo.
- **Privasi.** Cek seluruh riwayat git: tidak ada `data/`, demo, `output/match/`, nickname pemain lain, atau isi `.env`. (Dicek 15 Des 2026: CSV di `output/` hanya berisi agregat.)
- **Docstring dan komentar Inggris.** Terjemahkan sisa docstring/komentar Indonesia yang belum tersentuh selama 6.1–6.7. Hati-hati di docstring yang berisi definisi (engagement, atribusi tembakan, tag kematian, konteks ghost): arti harus tetap sama persis, cek ulang terhadap log keputusan.
- **README dua bahasa**: `README.md` Inggris (default GitHub) dan `README.id.md` Indonesia, saling tertaut di baris paling atas.
- **README publik**: kebutuhan sistem (RAM ≥16 GB disarankan karena puncak parse 3–6 GB; disk ±180 MB per demo bila hanya `.zst` disimpan, +±23 MB data parse), cara import demo FACEIT dan HLTV sendiri, cara isi konfigurasi.
- Uji clone bersih di folder baru, dari nol sampai review match pertama.

Selesai bila: orang lain bisa clone, isi konfigurasi, import demonya sendiri, dan melihat review tanpa bantuan.

## 6. Anggaran performa

| Bagian | Target | Cara |
|---|---|---|
| Proses API idle | < 300 MB RAM | Tidak memuat `ticks`/`pairs` utuh; tabel gabungan kecil boleh di-cache |
| Respons halaman (selain replay) | < 200 ms | Tabel gabungan ±170 KB, dibaca Polars dalam milidetik |
| Payload replay | satu ronde per request, target ±1–2 MB (ukur di 6.1) | `scan_parquet` + filter ronde + 16 Hz seperti sekarang; kirim kolom sebagai array, bukan objek per titik |
| Ingest | satu demo per proses anak, tidak paralel | Puncak 3–6 GB di proses anak, dilepas saat selesai |
| Frontend | animasi replay mulus di 1080p | Canvas 2D + `requestAnimationFrame`; tidak perlu WebGL |
| Disk | usulan: simpan `.zst` saja setelah ingest (bagian 7) | Pipeline sudah dekompresi sesuai kebutuhan |

## 7. Keputusan terbuka

| Topik | Opsi | Kapan diputuskan |
|---|---|---|
| ~~Bahasa UI~~ | **Diputuskan 15 Des 2026:** dua bahasa, Inggris default, Indonesia opsi | Selesai |
| ~~Bahasa dokumentasi dan komentar kode~~ | **Diputuskan 15 Des 2026:** kode (docstring, komentar) Inggris saja; dokumen internal (`claude/`, `CLAUDE.md`) tetap Indonesia untuk sekarang; README pengguna dua bahasa | Selesai |
| Simpan demo `.dem` setelah ingest | Simpan keduanya (sekarang, ±225 GB per 500 demo) / `.zst` saja (±92 GB per 500 demo) | Kapan saja; tidak memblokir Phase 6 |
| Library grafik | Recharts / ECharts | 6.2 |
| Distribusi build frontend | Release GitHub dari CI / unduh saat `serve` pertama | 6.8 |
| Lisensi repo | mis. MIT | 6.8 |

## 8. Risiko

- **Migrasi menyita waktu main.** Mitigasi: Streamlit tetap jalan sampai 6.7; urutan tahap memprioritaskan yang paling berguna (replay + ghost, review match).
- **Logika tersebar di Streamlit.** Sebagian logika data ada di `dashboard/common.py` dan `dashboard/replay.py`. Mitigasi: 6.1 memindahkannya dulu ke modul biasa yang dites, sebelum menulis UI baru.
- **Kontrak API berubah diam-diam.** Mitigasi: tipe TypeScript dibuat dari OpenAPI; test API di backend.
- **Puncak RAM parse pada demo besar.** Belum diukur untuk demo terbesar. Mitigasi: ukur di 6.1; proses anak satu per satu.
- **Lisensi aset map** bisa membatasi rilis publik. Mitigasi: cek di 6.8 sebelum publik, bukan setelahnya.

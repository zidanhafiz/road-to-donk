# Phase 8: aplikasi harian (demo dihapus setelah dianalisis, launcher)

_Disusun 16 Des 2026 dari diskusi dengan Zidan. Rencana kerja untuk Claude Code. Keputusan ringkasnya ada di log keputusan `docs/roadmap.md`; dokumen ini berisi alasan, desain, dan tahapan._

## 1. Tujuan

Aplikasi dipakai **setiap habis main FACEIT**, tanpa terminal, dan tanpa disk yang terus membengkak:

1. Klik ikon **Road to Donk** di desktop. Server jalan di latar belakang, aplikasi terbuka di jendela sendiri.
2. Seret demo `.dem.zst` ke halaman Ingest. Progres terlihat, ±1–2 menit.
3. Match muncul. **Demo mentah otomatis dihapus**; yang disimpan hanya hasil analisis (±24 MB per demo).
4. Buka review. Review AI yang sudah pernah dibuat dimuat dari disk, tidak dibayar dua kali.

Alur yang sama untuk demo donk: demo FACEIT donk, `.dem` pro, atau arsip `.rar` HLTV. Diseret ke aplikasi, dianalisis, pool ghost/pre-aim/rujukan ikut diperbarui, lalu file mentahnya dihapus.

## 2. Keputusan (Zidan, 16 Des 2026)

| Pertanyaan | Jawaban | Akibat |
|---|---|---|
| Demo mana yang dihapus setelah dianalisis? | Semua: FACEIT sendiri, FACEIT donk, pro (`.dem`, `.dem.zst`, `.rar`) | Disk ±24 MB per match. Perubahan parse di masa depan tidak bisa diterapkan ke match FACEIT yang lebih tua dari ±60 hari (FACEIT hanya menyimpan demo ±60 hari; HLTV selamanya) |
| Database? | Tidak | Masalahnya demo mentah, bukan data hasil. Parquet sudah terkompresi dan kolumnar; database tidak membuatnya lebih kecil |
| exe atau PWA? | Launcher (shortcut desktop + jendela app Edge), plus manifest PWA | Lihat 4.4. exe sungguhan (PyInstaller/Tauri) ditolak untuk sekarang |

## 3. Kondisi awal (diukur 16 Des 2026)

| Ukuran | Nilai |
|---|---|
| Demo dianalisis | 61 (39 pro, 22 FACEIT), semua `PIPELINE_VERSION` 7, semua masih punya file mentah |
| `data/parsed/` | 1,46 GB, ±24 MB per demo (hampir semuanya `ticks` ±7–11 MB dan `pairs_<player>` ±4–5 MB) |
| `demos/pro/archives/*.rar` | 7,9 GB, 13 arsip (map-nya sudah diekstrak) |
| `demos/pro/*.dem` | 12,7 GB, 39 file (±450 MB) |
| `demos/*.dem` FACEIT | 5,2 GB, 22 file, salinan hasil dekompresi `.zst` |
| `demos/*.dem.zst` FACEIT | 3,8 GB, 22 file |
| Total demo mentah | **±29,6 GB**, semuanya bisa dihapus setelah 8.2 |

Yang sudah ada dan dipakai ulang: upload `.dem`/`.dem.zst` di halaman Ingest, antrean job (`jobs.py`, satu proses anak per demo), import `.rar` dari `demos/`, cache review AI di `data/coach/` dan `data/ai_review/`, `road-to-donk dashboard --no-browser`, `GET /api/health`.

Yang membuat demo mentah masih wajib disimpan hari ini: satu `PIPELINE_VERSION` untuk semua tahap. Versi naik → semua demo harus di-parse ulang dari `.dem` → demo tanpa file mentah keluar dari gabungan statistik, ghost, rujukan, dan momen (`store.is_current` di `store.rebuild_combined`, `ghost.py`, `references_match.py`, `moments.py`).

## 4. Desain

### 4.1 Dua versi: `PARSE_VERSION` dan `ANALYSIS_VERSION`

`PIPELINE_VERSION` dipecah menurut apa yang dibutuhkan untuk membuat ulang:

| Versi | Mencakup | Butuh `.dem`? |
|---|---|---|
| `PARSE_VERSION` | Yang ditulis `parse_demo`: `rounds`, `kills`, `damages`, `shots`, `smokes`, `blinds`, `ticks`, `economy`, `bomb`, `meta.json` | Ya |
| `ANALYSIS_VERSION` | Per pemain: `pairs`, `seen_by`, `engagements`, `metrics`, `deaths`; lalu tabel gabungan | Tidak, cukup Parquet hasil parse |

- **Nilai awal keduanya 7**, sama dengan `PIPELINE_VERSION` sekarang, supaya 61 demo tetap terkini tanpa diproses ulang. `meta.json` lama dibaca: `pipeline_version` → `parse_version` dan `analysis_version`. Meta baru menulis keduanya.
- Riwayat sebagai pembanding: versi 5 (tabel economy, bomb) dan 6 (granat di ticks) adalah perubahan parse; versi 7 (fakta duel, kecepatan musuh di `pairs`) perubahan analisis. Dengan pemisahan ini, versi 7 tidak butuh satu pun file mentah.
- **`pipeline.analyze(demo_id, players=None)`**: paruh kedua `ingest` yang sekarang (setelah parse), membaca tabel lewat `store.read_demo_tables`. `ingest(path)` = parse bila perlu + `analyze`.
- **Arti "terkini" berubah**: `store.is_current(meta)` = `analysis_version == ANALYSIS_VERSION`. Versi parse tidak ikut menentukan, jadi demo dengan parse lama tetap tampil di semua fitur.
- **Aturan perubahan parse: aditif.** Kolom atau tabel baru boleh; menghapus atau mengubah arti kolom yang ada tidak boleh. Kode analisis dan pembaca memperlakukan kolom/tabel yang tidak ada sebagai "tidak diketahui", bukan error. Test menjalankan `analyze()` pada tabel berskema parse versi dasar (7), supaya aturan ini tidak bocor diam-diam. Bila suatu saat perubahan non-aditif tak terhindarkan, putuskan terpisah dan catat di log.
- **Demo dengan parse lama:** bila file mentahnya masih ada, otomatis masuk daftar tunggu parse. Bila tidak, demo tetap dipakai dengan data yang ada dan ditandai di bagian Penyimpanan ("perlu demo lagi untuk: <detail baru>") beserta asalnya (4.2).
- **Daftar tunggu** (`jobs.pending_demos`) menjadi dua: perlu parse (ada file mentah, parse lama atau belum ada) dan perlu analisis (analisis lama, tanpa butuh file mentah). Halaman Ingest menampilkan keduanya; "Proses semua" menjalankan keduanya. Jenis job baru `analyze`, satu proses anak per demo seperti ingest.
- CLI: `road-to-donk ingest` tetap; baru `road-to-donk analyze [--demo ID ...]` (default: semua yang analisisnya lama).
- Cache turunan (`snapshots`, momen, rujukan, pre-aim, tabel win probability) sudah punya versi sendiri dan cek kesegaran dari mtime Parquet; tidak berubah.

### 4.2 Hapus demo mentah setelah dianalisis

Modul baru `rawfiles.py`, dipanggil dari job ingest (API) dan dari CLI `ingest`.

- **Kapan:** hanya setelah ingest berhasil dan `meta.json` menunjukkan parse dan analisis terkini, semua pemain target selesai, dan `snapshots.parquet` ada. Gagal, timeout, atau server dihentikan → tidak ada yang dihapus.
- **Apa:** semua file mentah dengan `demo_id` yang sama: `.dem`, `.dem.zst`, sisa `.dem.part`. Arsip `.rar` di `demos/pro/archives/` dihapus setelah demo_id setiap anggota `.dem`-nya (dari `importer.list_archive`) sudah dianalisis.
- **Hapus permanen**, bukan ke Recycle Bin (Recycle Bin tidak membebaskan disk).
- **Sebelum menghapus, `meta.json` mencatat:** `origin` (`{"kind": "faceit", "match_id": ...}`, `{"kind": "hltv_archive", "archive": <nama .rar>}`, atau `{"kind": "file", "name": ...}`), `raw_bytes`, `raw_deleted_at`. `path` dan `file_time` tetap (dipakai FACEIT match ID dan urutan match).
- **Pengaturan** `storage.delete_raw` di `data/settings.json` (default `true`, keputusan Zidan), bisa dimatikan di bagian Penyimpanan. CLI: `ingest --keep-raw` untuk sekali jalan.
- **Demo yang sudah dianalisis tidak diproses lagi:**
  - upload file yang demo_id-nya sudah terkini → ditolak dengan alasan `already_analyzed`, file tidak disimpan;
  - `importer.extract_archive` sekarang melewati map yang file `.dem`-nya ada. Setelah file dihapus, arsip yang sama akan diekstrak ulang; jadi map yang demo_id-nya sudah terkini juga dilewati.
- **Catatan implementasi 8.2 (16 Des 2026):**
  - API modul: `rawfiles.raw_index()`, `raw_files(id)`, `can_release(meta)`, `already_analyzed(id)`, `release(demo_ids=None)`, `archive_members()`, `origin_of()`, `after_ingest()`; pengaturan `settings.load_storage()/save_storage()` (bagian `storage` di `data/settings.json`).
  - Hook `ingest` hanya melepas demo yang **diproses di run itu**. `road-to-donk ingest` tanpa argumen menelusuri semua demo; tanpa aturan ini ia diam-diam menghapus ±29,6 GB demo lama. Demo yang sudah dianalisis sebelumnya dilepas lewat tombol Penyimpanan (8.3), sesuai rencana "pembersihan pertama".
  - `release(demo_ids)` hanya menghapus arsip yang memuat salah satu demo itu; `release()` tanpa argumen memeriksa semua arsip.
  - Anggota tiap arsip dicatat di `demos/pro/archives/index.json` (ditulis saat ekstraksi; arsip lama dibaca sekali lewat `list_archive`). Dari situ `origin` demo pro diketahui, juga setelah `.rar`-nya dihapus.
  - `origin` dan `raw_bytes` ditulis sebelum menghapus, `raw_deleted_at` baru setelah semua file terhapus. File yang gagal dihapus (mis. sedang dibuka CS2) dibiarkan dan dicoba lagi di pelepasan berikutnya.
  - Penolakan upload `already_analyzed` dikerjakan sesi 8.3 (menyentuh `api/routes/ingest.py`, `schemas.py`, dan OpenAPI), memakai `rawfiles.already_analyzed`.

### 4.3 Bagian Penyimpanan di halaman Ingest, upload `.rar`

- **`GET /api/storage`:** ukuran demo mentah (jumlah, GB) dipisah sudah dianalisis (boleh dihapus) dan belum; arsip `.rar`; ukuran `data/parsed/`; status `delete_raw`; daftar demo "perlu demo lagi" (parse lama, file mentah tidak ada) beserta `origin`.
- **`POST /api/storage/release`:** hapus file mentah dari demo yang sudah dianalisis (semua, atau `demo_ids` tertentu). Logika dan syarat sama dengan 4.2.
- **`PUT /api/settings/storage`:** ubah `delete_raw`.
- UI: kartu "Penyimpanan" di kolom kanan halaman Ingest, tombol "Hapus demo yang sudah dianalisis (X GB)" dengan dialog konfirmasi milik aplikasi (bukan `confirm()` browser). Teks dua bahasa (en, id). Tipe TypeScript dibuat ulang dari OpenAPI.
- **Upload menerima `.rar`**: disimpan ke `demos/`, lalu job import yang sudah ada. Batas upload 2 GB cukup (arsip terbesar sekarang 1,1 GB).
- **Pembersihan pertama:** setelah 8.3, Zidan menekan tombol itu sekali untuk 61 demo yang ada: ±29,6 GB kembali.

### 4.4 Launcher

**Kenapa bukan exe atau PWA saja.** Parse demo berjalan di Python (awpy, ray-cast, puncak RAM 3–6 GB per demo); browser tidak bisa menjalankannya, jadi PWA saja tetap butuh server lokal. exe sungguhan (PyInstaller/Tauri) berarti bundel 0,5–1 GB, build ulang setiap kode berubah, dan sering ditandai antivirus. Itu baru masuk akal saat aplikasi sudah stabil (alasan yang sama ditulis di `migration-plan.md`).

**Cara kerja:**

```
klik ikon (shortcut → .venv\Scripts\pythonw.exe -m road_to_donk.launcher, tanpa jendela konsol)
  → GET 127.0.0.1:8502/api/health (timeout 1 dtk)
     ├ jawab sebagai road-to-donk → lanjut
     ├ port dipakai program lain → pesan error
     └ tidak jawab → jalankan server tersembunyi:
         pythonw -m road_to_donk.cli dashboard --no-browser --idle-exit 300
         (CREATE_NO_WINDOW, lepas dari launcher, output ke data/logs/server.log)
         tunggu /api/health sampai 30 dtk; gagal → kotak pesan Windows + path log
  → buka jendela app: msedge --app=http://127.0.0.1:8502 (cadangan: Chrome, lalu browser default)
  → launcher selesai
```

- **Mode app** (`--app=`): jendela tanpa address bar dan tab, dengan entri taskbar sendiri.
- **Klik dua kali aman:** server yang sudah jalan dipakai lagi; port tidak pernah diperebutkan.
- **Server berhenti sendiri** (`--idle-exit N`, hanya dipakai launcher; `dashboard` biasa tetap jalan sampai Ctrl+C): frontend memanggil `POST /api/ping` setiap 30 dtk selama halaman terbuka (tab di latar belakang dibatasi browser sampai ±1×/menit, masih di bawah ambang 5 menit). Server keluar bila tidak ada ping selama N detik **dan** tidak ada job yang antre atau berjalan. Jendela ditutup saat ingest berjalan → ingest selesai dulu. Tampilan OBS yang terbuka ikut menahan server tetap hidup, sesuai harapan.
- **Build frontend:** bila `api/static/index.html` tidak ada, launcher menampilkan pesan "jalankan `npm run build` di `web/`". Kode Python baru berlaku di klik berikutnya tanpa build apa pun.
- **Shortcut:** `road-to-donk install-shortcut` membuat `.lnk` di Desktop dan Start Menu (lewat COM `WScript.Shell` di PowerShell), ikon `assets/road-to-donk.ico` (di-commit). Aman dijalankan ulang.
- **PWA:** `web/public/manifest.webmanifest` (nama, `display: standalone`, warna dari token tema) dan ikon 192/512 px, ditautkan di `index.html`, supaya Edge/Chrome juga bisa "Install app". Tanpa service worker: aplikasi tetap butuh server lokal, mode offline tidak berarti.

## 5. Tahapan

| Tahap | Isi | Selesai bila |
|---|---|---|
| 8.0 | Rencana ini | ✅ 16 Des 2026 |
| 8.1 | Pisah versi (4.1): `config`, baca meta lama, `store.is_current`, `pipeline.analyze`, dua daftar tunggu, job `analyze`, API pending, CLI `analyze`, test skema parse dasar | ✅ 16 Des 2026 (lihat "Hasil 8.1"). 61 demo tetap terkini tanpa diproses ulang. Test: `ANALYSIS_VERSION` dinaikkan di folder sementara → demo tanpa file mentah dianalisis ulang dari Parquet dan tetap ikut gabungan |
| 8.2 | `rawfiles.py` (4.2): syarat hapus, `origin`, pengaturan `delete_raw`, hook job ingest, `ingest --keep-raw`, tolak upload `already_analyzed`, importer melewati map terkini | ✅ 16 Des 2026 (catatan implementasi di 4.2, hasil di "Hasil 8.2–8.5"). Test di folder sementara: ingest sukses → file mentah (dan `.rar` setelah semua map-nya) hilang, meta punya `origin`; ingest gagal → semua file tetap |
| 8.3 | Bagian Penyimpanan + API (4.3), upload `.rar`, teks en/id, tipe OpenAPI | ✅ kode 16 Des 2026. Sisa: Zidan menghapus ±29,4 GB lewat tombol; semua halaman tetap jalan tanpa file mentah |
| 8.4 | Launcher (4.4): `launcher.py`, `--idle-exit`, `POST /api/ping`, `install-shortcut`, ikon, manifest PWA | ✅ 16 Des 2026, lihat 5.1. Ikon dipasang (`install-shortcut`, Desktop + Start Menu) dan diuji klik oleh Zidan: aplikasi terbuka. Klik ikon → jendela app terbuka tanpa terminal; tutup jendela → server berhenti ±5 menit kemudian (tidak saat ingest berjalan) |
| 8.5 | Dokumen: status di `roadmap.md`, `CLAUDE.md` (aturan versi, demo mentah, launcher), README cara pakai | ✅ 16 Des 2026: `roadmap.md` (status, hasil, log keputusan 8.2–8.4), `CLAUDE.md` (launcher, `rawfiles`, aturan file demo), README (ikon, alur harian, Penyimpanan, CLI) |

Setiap tahap: commit kecil, semua test jalan, perubahan definisi dicatat di log keputusan.

## Hasil 8.1 (16 Des 2026)

- `config.py`: `PARSE_VERSION = 7`, `MIN_PARSE_VERSION = 7`, `ANALYSIS_VERSION = 7`; `PIPELINE_VERSION` dihapus. Komentar di sana menjelaskan aturan aditif dan riwayat versi.
- `store.py`: `read_meta` mengubah `pipeline_version` lama menjadi `parse_version` + `analysis_version` (file di disk ikut berubah saat meta ditulis lagi). Fungsi baru `parse_version`, `analysis_version`, `parse_current`, `can_analyze`, `needs_analysis`; `is_current` = versi analisis saja. `read_demo_tables` melewati tabel yang tidak ada.
- `pipeline.py`: `ingest` = `_parse` (bila parse tidak terkini atau `source` beda) + `analyze`. `analyze(demo_id)` hanya membaca Parquet; analisis versi lama dikerjakan ulang untuk semua pemain, meta ditulis setelah pemain pertama selesai.
- `jobs.py`: `pending_demos()` mengembalikan `Pending(demo_id, step, path, meta)`: `parse` untuk file demo yang belum di-parse versi ini, `analyze` untuk demo ter-parse yang analisisnya lama atau kurang pemain target (termasuk yang file demonya sudah tidak ada). Job baru `analyze` (proses anak `road-to-donk analyze --demo`), satu job aktif per demo (`demo_key`) untuk ingest dan analyze, prebuild rujukan juga setelah analyze.
- API: `PendingDemo` punya `step`, `source`, `map`; `path` dan `size_bytes` null untuk `analyze`. `JobInfo.kind` + `analyze`. `/api/health` mengirim `parse_version` dan `analysis_version` (bukan `pipeline_version`).
- CLI: `road-to-donk analyze [--demo ID] [--player] [--force]`; `ingest` tanpa argumen juga menganalisis ulang demo yang file-nya sudah tidak ada; `list` menampilkan kedua versi.
- Halaman Ingest: kartu "To process"/"Perlu diproses" menampilkan baris analisis ulang (tanpa folder dan ukuran, label "re-analysis"), daftar job menampilkan job `analyze` dengan tautan review.
- Test: `tests/test_versions.py` (meta lama, arti "terkini", `analyze` dengan langkah berat dipalsukan, skema parse v7 di semua demo `data/`, analisis ulang demo asli dari tabel v7 tanpa file demo: engagement dan kematian sama persis). Python 360 test lulus, frontend 220.

### 5.1 Hasil 8.4 (16 Des 2026)

Dikerjakan di worktree terpisah (branch `phase8-launcher`) sementara 8.1–8.3 berjalan. Yang berbeda dari desain 4.4, dengan alasannya (sebagian dari review rencana):

- **Server dijalankan dengan `python.exe` + `CREATE_NO_WINDOW`, bukan `pythonw`.** Launcher sendiri tetap `pythonw` (dari shortcut). Konsol server tersembunyi dan diwarisi program konsol yang dijalankannya (proses anak ingest, `bsdtar` untuk `.rar`), jadi tidak ada jendela konsol yang berkedip. Dengan `pythonw`, `bsdtar` akan membuka jendela konsol baru. Karena itu `importer.py` tidak perlu diubah.
- **Server lama diganti.** `/api/health` sekarang berisi `app: "road-to-donk"` (membedakan dari program lain di port itu) dan `code`, sidik jari kode Python (`appinfo.code_fingerprint`: path, ukuran, mtime semua `.py`). Bila berbeda dari kode di disk, launcher memanggil `POST /api/server/stop` (baru; ditolak 409 selama ada job antre/berjalan, lalu server lama dipakai saja) dan menjalankan server baru. Tanpa ini, tampilan OBS yang terbuka membuat kode baru tidak pernah berlaku.
- **Semua request `/api` dihitung aktivitas**, bukan hanya ping, dan request yang sedang berjalan (review AI panjang) menahan server. Ping dikirim dari akar aplikasi, jadi tampilan OBS juga ikut ping.
- **Cek port dua langkah.** Windows butuh ±2 dtk untuk menolak koneksi ke port lokal yang tertutup, jadi `probe` cek TCP dulu (timeout 5 dtk), lalu `/api/health` (3 dtk). Port yang menerima koneksi tapi tidak menjawab = program lain → pesan error.
- **Banner "server berhenti"** di halaman aplikasi (bukan OBS) bila ping gagal; ping ulang saat halaman terlihat lagi; saat server kembali, semua query dimuat ulang.
- Ikon digambar dari logo sidebar (`scripts/make_icons.py` → `assets/road-to-donk.ico`, `web/public/icons/`).

Diuji: 25 test baru (`tests/test_launcher.py`), test frontend `serverPing.test.ts`, dan uji ujung ke ujung di bawah `pythonw` pada port 8599: launch → server jalan dengan sidik jari sama → stop lewat HTTP → start → berhenti sendiri ±20 dtk setelah idle 15 dtk. Klik ikon sungguhan diuji Zidan 16 Des 2026: aplikasi terbuka.

Cara pakai: sekali `cd web && npm run build`, lalu `uv run road-to-donk install-shortcut` dari terminal biasa (jangan dari dalam aplikasi Claude: AppData di sana divirtualisasi, shortcut Start Menu bisa tidak muncul). Log: `data/logs/launcher.log`, `data/logs/server.log`.

## Hasil 8.2–8.5 (16 Des 2026)

- **8.2** (`rawfiles.py`, `settings.load_storage`, `ingest --keep-raw`, importer melewati map yang sudah dianalisis): lihat catatan implementasi di 4.2. Job ingest API menjalankan CLI `ingest` sebagai proses anak, jadi penghapusan terjadi di sana; job `analyze` tidak menghapus apa pun.
- **8.3** (`api/routes/storage.py`: `GET /api/storage`, `POST /api/storage/release` dengan `confirm`, `PUT /api/settings/storage`; kartu `web/src/ingest/Storage.tsx`; upload `.rar`): dicek di data asli (baca saja): 61 demo 21,7 GB + 13 arsip 7,7 GB bisa dihapus, `needs_demo` kosong, `/api/storage` 0,2 dtk.
- **Penggabungan.** 8.2+8.3 dibuat di atas 8.1; 8.4 dari rencana sebelum 8.1. Konflik hanya aditif. Satu perbaikan saat merge: `launcher.probe` juga mengenali server era 8.1 (`analysis_version` tanpa `app`) sebagai road-to-donk versi lama. 407 test Python, 229 test frontend, `tsc`, lint, dan build lulus. Launcher diuji ujung ke ujung di port 8599 (start 3,1 dtk, klik kedua memakai server yang sama, stop lewat HTTP).
- **Celah kecil yang diketahui:** unggahan ulang demo yang analisisnya lama (parse terkini) dianalisis ulang lewat job `analyze`, yang tidak menghapus file; `ingest --force` pada demo yang sudah dianalisis juga tidak menghapus. Keduanya dibersihkan tombol Penyimpanan.
- **8.5:** dokumen diperbarui (lihat tabel).

## 6. Risiko

- **Penghapusan tidak bisa dibatalkan.** Mitigasi: syarat ketat di 4.2, tidak pernah menghapus saat gagal, bisa dimatikan. Match FACEIT di bawah ±60 hari masih bisa diunduh ulang dari match room; demo HLTV selamanya.
- **Aturan parse aditif dilanggar tanpa sadar.** Mitigasi: test skema parse dasar (8.1), aturan ditulis di `CLAUDE.md` dan docstring `config.py`.
- **Analisis ulang semua demo makan waktu** (±19 menit untuk 61 demo saat versi 7, sebagian besar ray-cast). Berjalan di antrean job seperti ingest, aplikasi tetap bisa dipakai.
- **`pythonw` tidak punya `sys.stdout`.** Launcher tidak boleh `print`; server yang dijalankan launcher selalu diarahkan ke file log.
- **Server tersembunyi tertinggal** bila ada halaman yang terus terbuka (mis. OBS). Itu perilaku yang diharapkan; `data/logs/server.log` dan Task Manager untuk mengecek.

## 7. Di luar cakupan

- exe atau installer sungguhan (PyInstaller, Tauri), ikon tray, auto-update.
- Memantau folder Downloads untuk demo baru secara otomatis (kandidat setelah Phase 8).
- Unduh demo FACEIT otomatis (tetap Phase 5).
- Cadangan `data/` ke cloud (R2 tetap opsi, Phase 5).

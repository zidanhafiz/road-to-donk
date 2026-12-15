# CS2 Road to Donk: konteks, phase, dan rencana kerja

_Disusun 15 Des 2026. Dokumen kerja untuk Claude Code. Baca bersama `docs/research-brief.md` (riset data, biaya, dan hasil spike)._

## 1. Konteks

**Siapa dan untuk apa.** Zidan (nickname FACEIT `jkowi`) sedang menjalani challenge konten: naik dari FACEIT level 3–4 ke level 10, sambil membangun tool analisis pribadi yang membandingkan permainannya dengan donk (Team Spirit, akun FACEIT `donk666`).

**Apa tool-nya.** Tool ala Leetify untuk satu orang: membaca demo CS2, mengukur mekanik dan keputusan, lalu menunjukkan "jarak ke donk" dan penyebab kematian. Ini **bukan SaaS**. Pembedanya adalah perbandingan dengan donk dan perjalanan yang terdokumentasi.

**Prinsip yang berlaku di semua phase**
1. **Tool melayani grinding, bukan sebaliknya.** Setiap phase harus menghasilkan sesuatu yang bisa langsung dipakai setelah main atau ditampilkan di konten. Jangan memoles fitur yang belum dibutuhkan.
2. **Angka dulu, AI belakangan.** LLM hanya menerjemahkan hasil analisis jadi saran. Keputusan dan metrik berasal dari kode yang bisa dicek.
3. **Hanya info yang diketahui pemain.** Fitur konteks (untuk ghost/ML) tidak boleh memakai posisi musuh yang belum terlihat.
4. **Metrik milidetik adalah perkiraan.** Demo merekam sudut pandang server. Time-to-damage bukan reaction time.
5. **Demo tidak masuk git.** Data hasil parse bisa dibuat ulang dari demo.

## 2. Kondisi akhir Phase 0 (arsip)

_Snapshot sebelum Phase 1. Script spike kini ada di `scripts/archive/`, dan sebagian besar utang di bawah sudah dibereskan. Kondisi terkini: tabel status di bagian 3 dan ringkasan hasil tiap phase di bagian 4._

Spike berhasil dan sudah di-commit (`0049c12`).

| Bagian | Lokasi | Status |
|---|---|---|
| Parse demo (kills, damages, shots, ticks semua pemain, deteksi slot) | `src/road_to_donk/parse.py` | Jalan |
| Visibility (ray-cast awpy + frustum FOV 4:3 + cek smoke), pembentukan engagement | `src/road_to_donk/visibility.py` | Jalan |
| Metrik (crosshair error, time-to-damage, time-to-first-shot, kecepatan tembakan pertama) | `src/road_to_donk/metrics.py` | Jalan |
| Pipeline langkah demi langkah | `scripts/step3_parse.py` → `step4_visibility.py` → `step5_metrics.py` → `step6_report.py` | Jalan, tapi berupa script terpisah |
| Script eksplorasi | `scripts/probe*.py`, `check_slots.py`, `step4_check.py`, `step5_diag.py` | Sekali pakai |
| Output | `data/` (Parquet), `output/` (summary.md, CSV, PNG) | Ada |
| Demo | `demos/` (3 jkowi, 3 donk666, .dem + .dem.zst) | Di-ignore git |

**Temuan utama spike** (detail di research brief):
- Flag spotted telat ±170–300 ms dibanding ray-cast di 94–96% engagement. Ray-cast + FOV adalah metode utama.
- Setelah engagement di tepi FOV (|dyaw| > 30°) dikeluarkan, crosshair placement jkowi dekat dengan donk: median 2,9° vs 2,3°, p75 8,4° vs 5,9° (n=67 vs 113). Musuh muncul di tepi FOV di 16% engagement jkowi vs 5% donk.
- Gap terbesar: kecepatan eksekusi (±120–170 ms) dan counter-strafe (67% vs 82% tembakan pertama di kecepatan akurat).

**Utang teknis yang diketahui**
- Tiap tabel memakai subset engagement yang berbeda tanpa label yang jelas, jadi n-nya berubah-ubah. Contoh donk: 189 engagement total (`engagements_all`) → 184 punya first-seen ray-cast (`metrics_all`) → 119 di mana donk menembak atau memberi damage (set analisis/summary) → 110 dengan tembakan pertama teratribusi → 100 dengan time-to-damage → 95 terdeteksi kedua metode (perbandingan spotted). Untuk jkowi: 124 → 119 → 80 → 79 → 59 → 82.
- Engagement "muncul di tepi layar" (|dyaw| > 30°) tercampur dengan "muncul di crosshair", sehingga ekor crosshair error menyesatkan.
- Pemetaan slot `m_bSpottedByMask` ditebak secara empiris dari event kill. Validasi tim lolos: bit seorang pemain tidak pernah menyala di mask rekan setimnya, di keenam demo. Yang belum terbukti: kalau slot dua rekan setim tertukar, cek ini tidak akan mendeteksinya. Catatan: angka 58–82% (persentase kill di mana bit pembunuh sudah menyala) mengukur jeda flag spotted, bukan akurasi pemetaan slot. Perbaikan yang lebih kuat: baca slot langsung dari entity controller.
- FOV diasumsikan 4:3 untuk semua pemain.
- Pipeline masih berupa script bernomor, belum ada satu perintah CLI.
- `pandas` masih di dependency padahal tidak wajib. `README.md` kosong. Belum ada test.

## 3. Phase

| Phase | Hasil | Perkiraan | Status |
|---|---|---|---|
| 0. Spike | Bukti bahwa visibility dan metrik bisa dihitung | 1–2 hari | ✅ Selesai |
| 1. Fondasi rapi | Satu perintah CLI: demo masuk → engagement + metrik konsisten | ±1 minggu | ✅ Selesai |
| 2. Analisis | Benchmark vs donk + death review, output report | 1–2 minggu | ✅ Selesai (cek manual tag oleh Zidan menyusul) |
| 3. Dashboard | Web lokal: match list, detail, progress, radar replay 2D | ±2 minggu | ✅ Selesai (tanpa Elo; FACEIT API ditunda) |
| 4. Fitur AI | AI coach (LLM) + ghost donk | 2–3 minggu | ✅ Selesai (ghost donk tanpa Inferno: belum ada data donk) |
| 5. Opsional | Auto-download demo (win probability pindah ke Phase 7, G2) | nanti | |
| 6. Aplikasi web lokal | FastAPI + React menggantikan Streamlit, tampilan OBS, siap open source (self-hosted) | beberapa minggu | ✅ 6.0–6.7 selesai 15 Des 2026: Streamlit dihapus, `road-to-donk dashboard` menjalankan FastAPI + React. Sisa: uji tampilan OBS di OBS sendiri (kriteria 6.6); 6.8 (siap publik) ditunda (`docs/plans/migration-plan.md`). UI polish (tema gelap, sidebar, komponen bersama) selesai 15 Des 2026 (`docs/plans/ui-polish-plan.md`) |
| 7. Game Review | Replay 2D ala chess.com: eval bar peluang menang, momen berlabel, teks coaching setiap ronde, saran dari situasi serupa donk/pro, death summary | ±23–34 hari efektif | Berjalan: wave 1 (G0, G1, G2, G4) dan wave 2 (G9a, G3, spike G5 Mirage) selesai 15 Des 2026; berikutnya validasi manual (label G0, `output/moments_check.md`, `output/g5_spike.md`) lalu modul G5 (`docs/plans/improvement-plan.md`) |

Tool dianggap **berguna** di akhir Phase 2 dan **jadi** di akhir Phase 3.

## 4. Rencana per phase

### Phase 1: Fondasi rapi

**Tujuan:** kode spike menjadi pipeline yang bisa dijalankan ulang untuk setiap demo baru dengan satu perintah, dan definisi datanya stabil.

Tugas:
1. **Struktur paket.** Rapikan `src/road_to_donk/` menjadi modul yang jelas, misalnya:
   ```
   src/road_to_donk/
     cli.py          # entry point: road-to-donk ingest|report
     config.py       # path, pemain target (jkowi, donk666), konstanta FOV/gap
     parse.py        # demo -> tabel mentah
     visibility.py   # ray-cast + FOV + smoke
     engagement.py   # definisi engagement tunggal
     metrics.py      # metrik per engagement
     store.py        # baca/tulis Parquet, indeks demo yang sudah diproses
   ```
   Pindahkan logika dari `scripts/step*.py` ke modul. Script `probe*` boleh dipindah ke `scripts/archive/` atau dihapus.
2. **Satu definisi engagement.** Tulis definisinya di docstring `engagement.py` dan pakai di semua tabel. Setiap engagement punya `engagement_id`, `demo_id`, `round`, `player`, `opponent`, `map`, `side`, tick mulai/akhir, dan hasil (menang/kalah duel).
3. **Label cara musuh muncul.** Kolom `appear_type`: `crosshair` (|dyaw| ≤ 30°) atau `edge` (|dyaw| > 30°). Crosshair error resmi hanya dari `crosshair`. Persentase `edge` menjadi metrik tersendiri ("seberapa sering terlihat dari samping").
4. **CLI.** `uv run road-to-donk ingest demos/<file>.dem --player jkowi` melakukan dekompresi (bila .zst), parse, visibility, engagement, metrik, lalu simpan ke `data/`. Demo yang sudah diproses dilewati (idempoten). `uv run road-to-donk report` membuat ulang `output/`.
5. **Skema data tersimpan.** Satu folder per demo di `data/parsed/<demo_id>/` + tabel gabungan `data/engagements.parquet` dan `data/metrics.parquet`. Simpan `meta.json` berisi versi pipeline supaya data lama bisa di-reparse bila definisi berubah.
6. **Test minimal.** Unit test untuk `angular_error`, `in_frustum`, dan pembentukan engagement (data sintetis kecil, tanpa demo). Satu smoke test opsional yang memakai demo bila tersedia.
7. **Bersih-bersih.** Hapus `pandas` bila tidak dipakai, isi `README.md` (cara pakai CLI), isi `description` di `pyproject.toml`.
8. **Data.** Zidan menambah demo sampai **≥10 per pemain** (download setiap habis sesi, demo FACEIT hanya tersimpan ±60 hari).

Kriteria selesai:
- Satu perintah memproses demo baru tanpa langkah manual.
- Angka di summary untuk 6 demo spike konsisten dengan hasil spike (selisih wajar karena definisi baru dijelaskan).
- n engagement sama di semua tabel.
- Test lulus.

**Hasil Phase 1 (15 Des 2026)**
- `uv run road-to-donk ingest|list|report` (lihat `README.md`). Ingest idempoten per `PIPELINE_VERSION` (saat itu 3; kini 6), ±10–25 detik per demo.
- Data: 20 demo = jkowi 10 FACEIT, donk 7 FACEIT + 3 pro (Spirit vs FURIA, Major, di `demos/pro/`). 1004 engagement; `engagements.parquet` dan `metrics.parquet` punya baris yang sama (join `engagement_id`).
- Cek terhadap spike: 5 dari 6 demo spike identik (n engagement, set engaged, median crosshair, TTD, % kecepatan akurat). Inferno `3f23d3ec` +1 engagement: kontak ray-cast putus 77 tick di ronde 4 dan dulu disambung flag spotted (perubahan definisi yang disengaja, lihat log keputusan).
- 17 unit test (geometri, demo_id, pembentukan engagement dan metrik dari data sintetis). Script spike dipindah ke `scripts/archive/`.
- Utang yang tersisa: FOV masih 4:3 untuk semua pemain; bot tidak dihitung sebagai lawan; belum ada smoke test dengan demo asli.

### Phase 2: Analisis yang berguna buat main

**Tujuan:** setiap habis main, Zidan tahu (a) jaraknya ke donk dan (b) penyebab kematiannya, beserta tick untuk ditonton ulang.

Tugas:
1. **Benchmark vs donk.** Distribusi metrik jkowi vs donk, bisa difilter per map, per senjata (rifle/AWP/pistol), dan per `appear_type`. Tampilkan juga tren per match (match ke-N vs match sebelumnya).
2. **Death review.** Setiap kematian jkowi diberi tag berbasis aturan. Tag awal:
   - `moving_shot`: kecepatan saat tembakan terakhir sebelum mati > batas akurat senjata
   - `seen_from_edge`: pembunuh pertama terlihat di tepi FOV atau tidak terlihat sama sekali
   - `not_traded`: tidak ada rekan yang membunuh pembunuh dalam ±5 detik
   - `lost_first_sight`: jkowi melihat musuh lebih dulu tapi kalah duel
   - `flashed`: mati saat terkena flash
   - `crossfire`: ada ≥2 musuh yang melihat jkowi dalam 1 detik sebelum mati
   Setiap tag punya definisi tertulis dan ambang yang bisa diatur di `config.py`. Satu kematian boleh punya beberapa tag.
3. **Report per match.** `uv run road-to-donk report --match <demo_id>` menghasilkan Markdown: ringkasan metrik vs donk, daftar kematian berurutan prioritas dengan tag, ronde, dan perintah `demo_gototick <tick>` siap salin.
4. **Grafik siap konten.** Versi rapi dari `comparison_overview.png` (judul jelas, label Bahasa Indonesia, ukuran 16:9).

Kriteria selesai:
- Satu match baru bisa di-review dalam < 2 menit sejak demo diunduh.
- Tag kematian dicek manual di ±20 kematian dan mayoritas masuk akal (catat yang salah, perbaiki aturannya).

**Hasil Phase 2 (15 Des 2026)**
- `report --match <id|latest|all>` menulis `output/match/<demo_id>.md`: metrik match vs match lain vs donk, tag kematian, daftar kematian urut prioritas dengan `demo_gototick`. Demo baru (dari .zst) sampai review: ±10 detik.
- `report --map/--weapon/--appear` untuk benchmark terfilter; `summary.md` berisi penyebab kematian dan tren per match; grafik 16:9 di `output/konten/`.
- Death review di `deaths.py` (6 tag, ambang di `config.py`), dengan visibility arah sebaliknya (musuh melihat pemain). 20 unit test.
- Cek `not_traded` terhadap kolom `victim_traded` awpy: cocok 277/285 kematian (selisih dari jendela 5 vs 5,25 detik).
- Temuan awal (10 demo jkowi, 7 donk FACEIT, 3 donk pro): gap terbesar tetap kecepatan eksekusi (TTD 500 vs 391 ms) dan counter-strafe (60% vs 81% tembakan pertama akurat). Duel menang 41% vs 60%. Tag `moving_shot` 10% vs 4% kematian. Tag `not_traded` ±70% di semua kelompok, termasuk donk pro, jadi tag ini kurang membedakan.
- Belum: cek manual ±20 kematian bertag (kriteria selesai Phase 2) harus dilakukan Zidan sambil menonton demo. Catat tag yang salah supaya aturannya diperbaiki.
- Utang: urutan match hanya perkiraan (build game + waktu unduh). FACEIT Data API ditunda (lihat log keputusan), jadi unduh demo setiap habis sesi supaya urutannya tetap benar.

### Phase 3: Dashboard

**Tujuan:** tampilan visual yang enak dipakai dan ditampilkan di video.

- Web lokal (opsi sederhana: Streamlit, atau FastAPI + frontend ringan). Pilih yang paling cepat jadi, bukan yang paling keren.
- Halaman: **match list** (Elo, metrik kunci, tag dominan), **match detail** (timeline ronde, kematian bertag), **progress** (tren Elo dan metrik dari waktu ke waktu), **radar replay 2D** per ronde (gambar radar resmi + konversi koordinat dari awpy).
- Statistik match (Elo, hasil) dari FACEIT Data API (API key di `.env`).
- Referensi: CS Demo Manager (MIT) untuk 2D viewer, pertimbangkan pinjam pendekatannya daripada membangun dari nol.

Kriteria selesai: alur upload/ingest demo → buka dashboard → lihat review match tanpa menyentuh terminal selain menyalakan server.

**Hasil Phase 3 (15 Des 2026)**
- `uv run road-to-donk dashboard`: Streamlit di localhost:8501 dengan 6 halaman (Match, Review match, Progres, Saya vs donk, Radar replay, Ingest demo). Alur demo baru -> tombol "Proses demo baru" -> review match berjalan tanpa terminal (dicek dengan AppTest).
- Radar replay: player canvas HTML sendiri (posisi 16 Hz diinterpolasi, arah pandang, FOV 4:3 pemain, tembakan, smoke, kill feed, penanda timeline, `demo_gototick` di tick yang sedang tampil). Map dua lantai ditampilkan berdampingan. Radar dan transform koordinat dari awpy-data.
- FACEIT Data API opsional (`faceit.py`): tanggal & skor asli, snapshot Elo, daftar match ±60 hari terakhir yang demonya belum diunduh. Kode siap tapi ditunda: portal developer FACEIT meminta form data perusahaan saat login (Des 2026).
- 25 unit test, termasuk transform koordinat radar dan escape nama pemain di HTML replay.
- Batasan: bot tidak tampil di replay (steamid 0 tidak unik); Elo per match tidak tersedia dari Data API, hanya snapshot setiap sync.

### Phase 4: Fitur AI

- **AI coach.** Ringkasan terstruktur hasil Phase 2 (JSON) dikirim ke Claude API untuk menghasilkan review match: 3 kesalahan terbesar, momen yang perlu ditonton ulang (dengan tick), dan latihan minggu ini. Mulai dari Haiku (murah), naikkan ke Sonnet bila kualitasnya kurang. Batch API bila review tidak perlu instan. LLM tidak boleh mengarang angka: semua angka di output harus berasal dari input.
- **Ghost donk.** Setiap engagement diubah jadi vektor konteks (map, zona, side, waktu ronde, jumlah pemain hidup, ekonomi, utility; hanya info yang diketahui pemain). Cari engagement donk paling mirip (nearest neighbor; pgvector atau cukup scikit-learn di awal). Tampilkan di radar replay sebagai ghost.
- Data donk tambahan: utamanya demo pug FACEIT `donk666` yang dikumpulkan rutin sejak Phase 1. Demo turnamen bisa diunduh manual dari HLTV (jangan scrape), tapi simpan terpisah dari demo FACEIT karena server-nya berbeda. Dataset Hugging Face `KEDevO/CounterQuant-CS2-Demos` yang disebut di riset awal **tidak bisa diakses** (dicek 14 Des 2026, lihat research brief), dan belum ada pengganti yang dicek isi maupun lisensinya.

**Hasil Phase 4 (selesai 15 Des 2026): AI coach dan ghost donk**
- `uv run road-to-donk coach [--match <id>] [--model ...] [--force] [--show-input]` dan bagian **Review AI coach** di halaman Review match dashboard (`dashboard/coach_section.py`).
- Input = `match_report.match_summary()` dalam bentuk JSON plus definisi metrik dan tag, tanpa nickname pemain lain (`COACH_INPUT_VERSION` 3). Output terstruktur (`CoachReview`, Pydantic): 3 kesalahan terbesar dengan bukti tag/metrik, momen tonton ulang dengan `demo_gototick`, dan latihan minggu ini.
- `check_review()` menegakkan aturan angka dan momen (lihat log keputusan). Bila gagal, review diulang sekali; bila tetap gagal, disimpan dengan `passed=false`.
- Model default `claude-sonnet-5-5` (effort medium, ±$0,03 per match) dengan server-side fallback. Haiku tetap bisa lewat `--model` (±$0,003, lebih dangkal). Batch API belum dipakai.
- Review di-cache per model di `data/coach/<demo_id>.<model>.json`, ditulis ke `output/coach/` (tidak di-commit). API key `LLM_API_KEY` di `.env`.
- 35 unit test lulus (termasuk `test_coach.py`).
- **Data untuk ghost donk (15 Des 2026).** Demo dikumpulkan lewat Claude in Chrome: 5 demo FACEIT donk666 tambahan (sisanya sudah kedaluwarsa) dan 13 series HLTV (36 map pro: Mirage 10, Nuke 7, Anubis 7, Ancient 5, Dust 2 4, Cache 3). donk tidak memainkan Inferno di 100 map HLTV terakhirnya.
- `uv run road-to-donk import`: ekstrak setiap `.rar` HLTV di `demos/` ke `demos/pro/` dengan nama `<event>_<map asli>.dem` (`importer.py`, memakai tar bawaan Windows), pindahkan arsipnya ke `demos/pro/archives/`, lalu ingest semua demo yang belum diproses.
- **Ghost donk, langkah 1 (15 Des 2026): konteks + nearest neighbor.** `ghost.py`: konteks per engagement di first_seen_tick (posisi pemain, posisi musuh yang baru terlihat, jam ronde, jumlah hidup per tim, kelas senjata; callout awpy hanya untuk tampilan), di-cache di `data/parsed/<demo>/context_<player>.parquet`. Jarak berbobot dengan brute force NumPy per (map, side), kandidat = engagement donk `engaged` dari FACEIT dan pro. `uv run road-to-donk ghost [--match <id>|latest|all] [--k 3]` menulis `output/ghost/<demo_id>.md` atau ringkasan per map. Jarak median ke yang paling mirip 2,1–2,3 (median beda posisi ±250 unit, jam ronde ±11 detik). Inferno tidak punya kandidat.
- **Ghost donk, langkah 2 (15 Des 2026): radar replay.** Di halaman Radar replay, pilih engagement di ronde itu lalu salah satu dari 3 situasi donk terdekat. Track donk dan musuhnya dari demo lain digeser waktunya supaya first-seen donk = first-seen pemain (`replay.ghost_to_replay_tick`), tampil dari 5 detik sebelum first-seen sampai 3 detik setelah engagement selesai: donk ungu putus-putus, musuh donk lingkaran putus-putus, tembakan dan kill donk ungu, penanda sinkron ungu di timeline. Jarak di atas `GHOST_LOOSE_DISTANCE` (±persentil 85; kini 3,75) diberi catatan "kurang mirip".
- **Ghost donk, konteks v2 (15 Des 2026): ekonomi + bom.** Parse menambah tabel `economy` (equipment tiap pemain saat freeze end, `m_unFreezetimeEndEquipmentValue`) dan `bomb` (plant selesai, `finish_plant`); `PIPELINE_VERSION` 5. Konteks ghost menambah `team_equip` (rata-rata equipment tim sendiri) dan `bomb_planted`.
- **Ghost donk, konteks v3 (15 Des 2026): granat yang dibawa.** Parse menambah `util_he/util_flash/util_smoke/util_fire` di `ticks` (array ammo `m_pWeaponServices.m_iAmmo` slot 13–16); `PIPELINE_VERSION` 6. Konteks ghost memakai granat milik pemain sendiri di first-seen.
- Belum: ekonomi musuh dan granat rekan (sengaja tidak, lihat log keputusan), ghost untuk Inferno (donk tidak memainkannya).

### Phase 5: Opsional

- Auto-download demo FACEIT lewat ekstensi browser sendiri (Downloads API resmi kemungkinan tidak terjangkau).
- ~~Model win probability per ronde~~: pindah ke Phase 7 (G2), sebagai tabel lookup empiris dengan backoff, tanpa ML.
- Deploy ke VPS (Contabo) + arsip Parquet di Cloudflare R2. _Catatan 15 Des 2026: aplikasi diputuskan self-hosted lokal (Phase 6), jadi VPS tidak dibutuhkan untuk menjalankan aplikasi. R2 tetap opsi untuk cadangan data._

### Phase 6: Aplikasi web lokal (FastAPI + React)

Rencana lengkap, alasan, arsitektur target, dan tahapan 6.0–6.8 ada di **`docs/plans/migration-plan.md`**. Ringkasnya: lapisan API FastAPI di atas modul yang sudah ada, frontend React + TypeScript (Vite) dibangun halaman per halaman mulai dari radar replay + ghost donk, tampilan OBS 1920×1080, lalu Streamlit dihapus setelah setara. Pipeline analisis dan Parquet tidak berubah. Persiapan rilis publik (konfigurasi pengguna, lisensi, README) di tahap terakhir dan boleh ditunda.

**Hasil (15 Des 2026).** 6.0–6.7 selesai dalam sehari. `uv run road-to-donk dashboard` membuka aplikasi web lokal (127.0.0.1:8502): Match, Review match + AI coach, Progres, Saya vs donk, Radar replay + ghost donk, Ingest demo, dua bahasa (Inggris default, Indonesia), plus empat tampilan OBS 1920×1080 di `/obs/*`. Semua fitur halaman Streamlit ada (checklist per halaman di rencana, bagian "Hasil 6.7"); tambahan: semua pilihan replay dan filter di URL, review AI coach per bahasa, tampilan OBS. 6.4–6.6 dikerjakan paralel oleh 4 agen Claude Code di worktree terpisah di atas scaffold bersama, lalu di-merge satu per satu dengan semua test dijalankan setelah tiap merge. Streamlit, `dashboard/`, dan dependency `streamlit` dihapus. Sisa: uji di OBS (Zidan) dan 6.8 (ditunda).

### Phase 7: Game Review (replay 2D) dan death summary

Rencana lengkap ada di **`docs/plans/improvement-plan.md`** (direvisi 15 Des 2026, menggantikan versi track A/B/C; revisi kedua di hari yang sama setelah dicek terhadap kode dan data: urutan kerja G0 → G2 → G9a → G1 → G4 → G3 → G5 → G9b → G7 → G10 → G8 → G6). Ringkasnya: replay 2D React (6.3) mendapat mode Game Review ala chess.com. Setiap ronde, menang atau kalah, punya eval bar peluang menang, momen berlabel (`great` … `blunder`), dan teks coaching. Untuk kesalahan, review mencari situasi serupa di demo donk dan pro lain dari titik keputusan, membandingkan semua pilihan yang mereka ambil (hold, solo peek, peek bersama rekan, granat dulu, mundur) beserta hasilnya, lalu menyarankan pilihan yang paling sering berhasil dengan n dan contoh ghost. Death summary per match diurutkan menurut peluang menang yang hilang. Tanpa ML dan tanpa biaya: tabel lookup, nearest neighbor NumPy, aturan; LLM opsional. Klip video, overlay di CS2, dan coach GSI tidak dikerjakan untuk sekarang.

## 5. Cara kerja dengan Claude Code

- Kerjakan **satu phase per sesi besar**, dan satu tugas per langkah. Tunjukkan hasil tiap tugas sebelum lanjut.
- Commit kecil per tugas dengan pesan yang jelas.
- Setiap perubahan definisi metrik atau engagement: catat di bagian **Log keputusan** di bawah, lalu jalankan ulang pipeline untuk semua demo.
- Setelah phase selesai: perbarui tabel status di bagian 3 dan tambahkan ringkasan hasil.

## 6. Log keputusan

| Tanggal | Keputusan | Alasan |
|---|---|---|
| 2026-12-15 | Ray-cast + FOV sebagai metode utama "musuh terlihat", bukan flag spotted | Flag telat ±170–300 ms di 94–96% engagement |
| 2026-12-15 | Pisahkan engagement `crosshair` vs `edge` (ambang \|dyaw\| 30°) | Ekor crosshair error hampir semuanya musuh di tepi FOV |
| 2026-12-15 | Pembanding donk memakai demo pug FACEIT `donk666` dulu | Lebih adil untuk perbandingan sesama FACEIT; demo pro menyusul |
| 2026-12-15 | Engagement dibentuk dari `ray_vis` saja; flag spotted hanya kolom pembanding (`first_spot_tick`, dicari sampai 1 detik sebelum first-seen, tanpa masuk ke jendela engagement sebelumnya dengan musuh yang sama) | Satu definisi untuk semua tabel. Spike memakai `ray_vis \| spotted`, sehingga sebagian engagement tidak punya first-seen ray-cast |
| 2026-12-15 | Set analisis metrik mekanik = `engaged` (pemain menembak ke musuh itu atau memberi damage). Crosshair error resmi hanya dari `appear_type = crosshair` | Sama dengan set spike, tapi kini kolom eksplisit; ekor crosshair error spike berasal dari musuh di tepi FOV |
| 2026-12-15 | Slot `m_bSpottedByMask` = entity index `CCSPlayerController` − 1, bukan tebakan dari event kill | Cocok 60/60 pemain dengan tebakan spike di 6 demo, dan tidak bisa tertukar antar rekan setim |
| 2026-12-15 | Pemain dikenali lewat steamid. donk (`donk666` FACEIT, `donk` turnamen) satu pemain dengan `source` = `faceit`/`pro`, dan keduanya tidak digabung di report | Nama in-game berbeda antar server; demo turnamen beda server dan konteks |
| 2026-12-15 | Bot (steamid 0) tidak dihitung sebagai lawan | Identitas bot tidak unik di data tick; muncul saat pemain FACEIT keluar (mis. demo Nuke `2a32eda8`) |
| 2026-12-15 | Death review: 6 tag berbasis aturan (definisi di `deaths.py`, ambang di `config.py`). `not_traded` hanya bila masih ada rekan hidup saat mati. Pembunuh bot: tag visibility null | Tanpa syarat rekan hidup, mati sebagai pemain terakhir ikut terhitung "tidak di-trade" |
| 2026-12-15 | `seen_from_edge` mencakup "pembunuh tidak pernah terlihat" (tidak ada engagement dengan pembunuh) | Sesuai rencana roadmap; catatan di review match membedakan keduanya |
| 2026-12-15 | Urutan match = build game lalu mtime file `.zst` (waktu unduh) | Demo tidak menyimpan tanggal; belum ada FACEIT API key |
| 2026-12-15 | `output/match/` tidak masuk git | Berisi nickname pemain lain; bisa dibuat ulang dengan `report --match all` |
| 2026-12-15 | Dashboard memakai Streamlit; radar replay memakai player canvas HTML sendiri di `st.iframe` | Streamlit paling cepat untuk tabel/grafik; rerun Streamlit per frame terlalu lambat untuk animasi |
| 2026-12-15 | Dashboard hanya listen di localhost | Data match pribadi; tidak perlu terbuka di jaringan lokal |
| 2026-12-15 | Urutan match memakai `started_at` FACEIT bila sudah di-sync, selain itu perkiraan lama | Tanggal asli lebih akurat; tanpa key tetap jalan |
| 2026-12-15 | Elo dicatat sebagai snapshot setiap Sync FACEIT | Data API tidak menyediakan Elo historis per match |
| 2026-12-15 | FACEIT Data API ditunda untuk sementara. `faceit.py` dan tombol Sync tetap ada tapi tidak dipakai; urutan match tetap perkiraan dan Elo tidak ditampilkan | Login portal developer FACEIT meminta form data perusahaan. Opsi pengganti bila perlu nanti: isi tanggal dan Elo manual per match di dashboard |
| 2026-12-15 | AI coach memakai `claude-haiku-5-5` (effort medium) dengan structured output; input = `match_summary()` tanpa nickname pemain lain | Sesuai rencana (mulai murah); nickname tidak dibutuhkan untuk coaching dan bukan data milik Zidan |
| 2026-12-15 | Cek angka review: setiap angka di teks harus ada di JSON input, kecuali `Drill.how` (durasi/repetisi). Momen tonton ulang harus cocok dengan round dan goto_tick kematian. Gagal -> ulang sekali dengan daftar masalah, lalu disimpan dengan `passed=false` | Aturan "LLM tidak boleh mengarang angka" ditegakkan kode, bukan hanya prompt |
| 2026-12-15 | Prompt coach v2: setiap kesalahan menyebut `evidence_tags`/`evidence_metrics`, dan kematian contohnya wajib punya tag itu (dicek kode). `not_traded` tidak boleh jadi dasar kesalahan. Kematian tanpa tag tidak boleh ditebak penyebabnya. Input menyebut hasil match eksplisit (`result`, `rounds_won`, `rounds_lost`) | Review v1 (Haiku) mengarang penyebab untuk kematian tanpa tag, menjadikan `not_traded` kesalahan #2, dan "kalah 13-8" karena skor di input tidak menyebut sisi |
| 2026-12-15 | Retensi demo FACEIT dianggap ±60 hari, bukan 30 hari. Demo donk666 dikumpulkan lewat Claude in Chrome (sesi browser Zidan, on demand, sedikit demi sedikit): baca match history, bandingkan match ID dengan nama file di `demos/`, klik Watch demo. Demo HLTV juga lewat browser, per match, bukan scraping | Dicek 15 Des 2026: demo 2 Nov dan 17 Okt masih bisa diunduh, 15 Okt ke bawah tidak ada tombol Watch demo. Tiap unduhan FACEIT melewati Cloudflare Turnstile; bila muncul tantangan interaktif, Zidan yang menyelesaikan |
| 2026-12-15 | Demo pro dari arsip HLTV diberi nama `<event>_<nama map di arsip>.dem`. Tiga demo Spirit vs FURIA Singapore yang sudah ada tidak diganti namanya | Nama map di arsip HLTV sama antar event (mis. `spirit-vs-furia-m3-mirage.dem` di Singapore dan Bucharest), dan demo_id pro diambil dari nama file, sehingga demo kedua akan tertimpa atau dilewati ingest. Mengganti nama tiga demo lama akan mengubah demo_id-nya |
| 2026-12-15 | Ghost donk memakai demo pro dan FACEIT sebagai kandidat | Keputusan Zidan. Demo donk FACEIT terlalu sedikit per map dan side (Anubis T: 4 engagement); kolom `source` tetap ada untuk filter |
| 2026-12-15 | Konteks ghost v1 = posisi pemain, posisi musuh yang baru terlihat, jam ronde, jumlah hidup per tim, kelas senjata, semua di first_seen_tick. Jarak: posisi /300 unit (z x2), jam ronde /20 detik, jumlah hidup /1,5, senjata beda +1 (+2 bila pistol vs bukan pistol). Kandidat hanya map dan side yang sama | Hanya info yang diketahui pemain saat musuh pertama terlihat. Ekonomi, utility, dan status bom belum diparse. Tanpa penalti pistol, 24% engagement rifle dipasangkan dengan engagement pistol donk (ronde pistol/eco); dengan penalti 7% |
| 2026-12-15 | Konteks ghost v2: + rata-rata equipment tim sendiri saat freeze end (/$1.500) dan bom sudah ditanam (filter, seperti map dan side). Ekonomi musuh tidak dipakai. `PIPELINE_VERSION` 5 untuk tabel `economy` dan `bomb` | Jenis buy tim dan status bom diketahui pemain (fase beli, pengumuman bom); ekonomi musuh hanya bisa ditebak, jadi melanggar aturan "hanya info yang diketahui pemain". awpy 3.7 hanya memberi event plant (tanpa defuse/meledak), cukup untuk "sudah post-plant". Bom sebagai penalti jarak 2 masih memasangkan 43% engagement post-plant dengan situasi pre-plant; sebagai filter 0%, dengan jarak median post-plant yang sama (3,1) |
| 2026-12-15 | Konteks ghost v3: + granat yang dibawa pemain sendiri (HE, flash 0–2, smoke, molotov/incendiary), jarak Euclid vektor jumlahnya /0,75. Decoy dan granat rekan tidak dipakai. Granat dibaca dari array ammo slot 13–16 | Alias awpy `inventory` kosong di awpy 3.7. Slot diverifikasi di demo FACEIT dan pro: slot itu turun 1 saat granat jenis itu dilempar (HE 13, flash 14, smoke 15, molotov/incendiary 16, decoy 17). Granat rekan hanya diketahui sebagian. Skala 0,75: match teratas dengan granat persis sama 39% (tanpa suku granat 24%, skala 1,5: 27%) sementara median beda posisi pemain/musuh hanya naik 11/18 unit; skala 0,5 menggeser posisi pemain +66 unit |
| 2026-12-15 | Model default AI coach: `claude-sonnet-5-5` (effort medium), dengan server-side fallback (`fallbacks: "default"`) bila model menolak | Perbandingan di match `ad978595` (prompt v2): Sonnet lebih jujur soal kekuatan bukti, tidak menebak penyebab kematian tanpa tag, latihan lebih konkret. ±$0,03 vs ±$0,003 per match, keputusan Zidan |
| 2026-12-15 | Jenis aplikasi: web lokal self-hosted (FastAPI + React di localhost, dipasang lewat `git clone` + `uv`). Bukan desktop (Tauri/Electron) dan bukan SaaS. Rencana di `docs/plans/migration-plan.md` | Keputusan Zidan. Pengguna sekarang hanya Zidan, nanti mungkin publik untuk di-clone dan dipakai sendiri; dipakai di PC setelah main dan di stream/video (halaman localhost bisa jadi Browser Source OBS); waktu rebuild beberapa minggu. Bundle desktop didominasi Python sidecar (±250–400 MB) dan packaging awpy rumit; SaaS bertentangan dengan prinsip "bukan SaaS" |
| 2026-12-15 | Penyimpanan tetap Parquet tanpa server database; DuckDB hanya bila API butuh SQL. Data kecil yang berubah (cache coach/FACEIT) boleh tetap JSON atau SQLite | Tabel gabungan ±170 KB untuk 20 demo; `ticks`/`pairs` ditulis sekali dan dibaca per demo, cocok untuk Parquet. Nearest neighbor ghost cukup NumPy, tidak perlu pgvector |
| 2026-12-15 | Ingest di Phase 6 dijalankan sebagai proses anak, satu demo per proses, tidak paralel | Puncak RAM parse ±3,1 GB pada demo terkecil (166 MB); proses API tetap kecil dan memori kembali ke OS setelah tiap demo |
| 2026-12-15 | Streamlit tetap dipakai sampai frontend React setara, baru dihapus | Tool harus tetap bisa dipakai setiap habis main selama migrasi |
| 2026-12-15 | UI Phase 6 dua bahasa: Inggris default, Indonesia opsi. API mengirim kunci stabil berbahasa Inggris; terjemahan di frontend. Review AI coach mengikuti bahasa UI | Keputusan Zidan. Inggris untuk pengguna publik nanti, Indonesia untuk Zidan dan kontennya |
| 2026-12-15 | Docstring dan komentar kode hanya bahasa Inggris (tidak dua bahasa). Kode baru atau yang diubah langsung Inggris; sisanya diterjemahkan paling lambat tahap 6.8. Dokumen internal (`docs/`, `CLAUDE.md`) tetap Bahasa Indonesia untuk sekarang. README pengguna dua bahasa (`README.md` Inggris, `README.id.md` Indonesia) | Keputusan Zidan. Dua salinan di kode akan berbeda seiring waktu, padahal docstring memuat definisi data; Inggris adalah norma open source dan identifier/commit sudah Inggris. Dokumen internal adalah catatan kerja Zidan dan Claude |
| 2026-12-15 | Library grafik Phase 6: Recharts, bukan ECharts | Keputusan Zidan setelah perbandingan: grafik progres yang sama (time-to-damage per match + garis donk) dibuat dengan keduanya di data asli. Tampilan setara setelah dua opsi Recharts; Recharts berupa komponen React seperti UI lainnya dan lebih kecil (118 vs 177 KB gzip). Kelebihan ECharts (heatmap, zoom) tidak dibutuhkan; radar replay tetap canvas sendiri |
| 2026-12-15 | Phase 7 difokuskan ke Game Review di replay 2D (eval bar, momen berlabel, teks coaching setiap ronde, saran dari situasi serupa) dan death summary. Klip MP4/GIF, klip in-game beranotasi, overlay di CS2 saat memutar demo, dan coach GSI tidak dikerjakan untuk sekarang. Rencana di `docs/plans/improvement-plan.md` | Keputusan Zidan. Klip dan overlay butuh CS2 sebagai renderer (HLAE atau OBS + netcon), sinkronisasi tick yang belum terbukti, waktu render, dan risiko anti-cheat; replay 2D sudah ada (6.3) dan murah |
| 2026-12-15 | Tanpa machine learning untuk sekarang. Peluang menang = tabel lookup empiris dari semua ronde dengan backoff bila sel sedikit; situasi serupa = nearest neighbor brute force NumPy; pilihan pro = aturan; saran = hitungan per pilihan. LLM opsional (mati / ringkasan match / per ronde bila diminta) | Keputusan Zidan: aplikasi harus efisien dan murah. Deterministik dan bisa dicek (prinsip "angka dulu"); data ±1.300 ronde cukup untuk tabel dan hitungan, belum untuk model |
| 2026-12-15 | Rujukan "seharusnya apa" membandingkan semua pilihan di situasi serupa (porsi, n, perubahan peluang menang), bukan hanya contoh yang berhasil. Contoh yang berhasil hanya ditampilkan untuk pilihan yang disarankan. Kasus serupa < ±15: tidak memberi saran | Hanya melihat contoh yang berhasil membuat pilihan yang biasanya gagal terlihat bagus (survivorship bias) |
| 2026-12-15 | Rujukan pro memakai snapshot state semua pemain dari `ticks` (posisi, radar/flag spotted tim, jam, jumlah hidup, granat, ekonomi tim), tanpa ray-cast untuk pemain pro selain donk. Situasi ditentukan di titik keputusan sebelum kontak, hanya dengan info yang diketahui pemain | Info yang diketahui pemain di titik keputusan adalah radar, bukan ray-cast; ray-cast untuk 10 pemain per demo memperlambat ingest beberapa kali lipat |
| 2026-12-15 | Review AI coach dua bahasa: `lang` (`id`/`en`) jadi parameter prompt dan bagian kunci cache. Prompt Indonesia tidak diubah sama sekali (byte identik), prompt Inggris terjemahan setia dengan aturan yang sama plus catatan bahwa sebagian teks input berbahasa Indonesia. Input JSON sama untuk kedua bahasa. `COACH_PROMPT_VERSION` (2) dan `COACH_INPUT_VERSION` (3) tidak dinaikkan. Cache: review Indonesia tetap `<demo_id>.<model>.json`, Inggris `<demo_id>.<model>.en.json`; review lama tanpa bahasa dibaca sebagai `id` | Rencana 6.4 menyebut menaikkan versi saat prompt berubah, tapi prompt Indonesia tidak berubah: menaikkan versi hanya akan menandai 4 review berbayar yang ada sebagai usang. Dicek: sidik prompt dan input sama, review lama tetap terbaca, Markdown-nya identik |
| 2026-12-15 | Streamlit dihapus (6.7) sebelum syarat "Zidan memakai versi React minimal satu sesi main" terpenuhi | Keputusan Zidan setelah semua halaman React setara dan diuji (test, cek browser, alur ingest ujung ke ujung). Risiko kecil: bila ada kekurangan, versi Streamlit tetap ada di riwayat git (sebelum commit 6.7) |
| 2026-12-15 | UI aplikasi web: tema gelap saja, sidebar kiri berikon, aksen emas (bukan warna grup), font Inter + Rajdhani self-hosted, ikon lucide-react, komponen bersama di `web/src/ui/`. Warna grup (jkowi biru, donk FACEIT oranye, donk turnamen hijau) tetap. Angka diwarnai hijau/merah hanya terhadap donk FACEIT, selalu dengan panah, teks, atau tooltip nilai donk. Tidak ada label kualitatif ala Leetify (Poor/Good). Rencana di `docs/plans/ui-polish-plan.md` | Permintaan Zidan, referensi Leetify. Warna grup lolos validator palet di permukaan gelap, jadi grafik, OBS, dan matplotlib tetap konsisten. Label kualitatif butuh ambang definisi baru; prinsip "angka dulu" lebih aman dengan selisih vs donk |
| 2026-12-15 | Peluang menang (G2) dibangun langsung dari tabel event (`kills`, `bomb`, `economy`, `rounds`), tidak dari snapshot G1, dan dikerjakan pertama. Kunci state ditambah bucket waktu (detik sejak freeze end sebelum plant, detik sejak plant setelahnya); backoff: bucket waktu → kelas buy → status bom. Saat menilai sebuah demo, hitungan demo itu dikeluarkan dari tabel | Tabel hanya butuh state tim di freeze end dan setelah kill/plant. Tanpa waktu, 2v2 tanpa plant di awal dan di akhir ronde dinilai sama, padahal sangat berbeda untuk T. Mengeluarkan demo sendiri mencegah ronde menilai dirinya sendiri |
| 2026-12-15 | Tabel peluang menang FACEIT dan pro digabung dulu; `source` masuk ke kunci (dengan backoff ke tabel gabungan) hanya bila validasi menunjukkan kalibrasi FACEIT jelas lebih buruk dengan tabel gabungan | Konversi situasi (retake, 4v5) di level 3 kemungkinan beda dengan pro, tapi data FACEIT (458 ronde) terlalu sedikit untuk tabel sendiri tanpa bukti bahwa perlu |
| 2026-12-15 | Label momen G3 dicek berurutan, aturan pertama yang cocok menang: `blunder` → `mistake` → `inaccuracy` → `neutral` → `great` → `good`. `inaccuracy` = kesalahan eksekusi atau penyebab yang bisa dihindari dengan biaya kecil (`wp_lost` < 0,10); kematian tanpa penyebab terdeteksi selalu `neutral` | Versi sebelumnya tumpang tindih: kematian dengan `wp_lost` < 0,10 tanpa penyebab cocok dengan `inaccuracy` dan `neutral` sekaligus |
| 2026-12-15 | Kandidat rujukan pro (G5) disaring dengan syarat yang sama seperti titik keputusan pemain: lambat (< `HOLD_MAX_SPEED`) dan tanpa kontak dua arah lewat `spotted_mask` dalam ±1–2 dtk sebelumnya | Tanpa saringan, kandidat bisa diambil di tengah duel atau saat lari lewat, sehingga porsi pilihan (hold vs peek) dan hasilnya tidak sebanding dengan situasi pemain |
| 2026-12-15 | Death summary (G9) dikirim dua tahap: G9a langsung setelah G2 (urut `wp_lost` menggantikan `DEATH_TAG_WEIGHTS`, dengan tag yang sudah ada), G9b setelah G3/G5 (label dan saran rujukan). Phase 6.4 sudah selesai, jadi UI G0 dan G9 langsung masuk halaman Review match | Hasil yang terlihat lebih awal dengan kerja kecil; urutan kematian menurut biaya nyata lebih berguna daripada bobot tag manual |
| 2026-12-15 | Phase 7 wave 1 (G0, G1, G2, G4) dikerjakan paralel oleh 4 agen Claude Code di worktree terpisah, lalu di-merge satu per satu dengan semua test dijalankan setelah tiap merge; ingest ulang semua demo sekali setelah merge terakhir | Keempat item tidak saling bergantung (tabel event, ticks, engagement, deaths). Agen membaca `data/` utama lewat junction dan hanya menulis file baru; G4 ingest ke `data/` worktree sendiri |
| 2026-12-15 | Label tag kematian (G0) di `labels/death_tags.csv`, satu baris per (kematian, tag), verdict `correct`/`wrong` saja; kasus ragu dibiarkan tanpa label | Sederhana; "unsure" tidak menambah informasi untuk presisi |
| 2026-12-15 | Presisi tag = correct / berlabel, hanya label yang tag-nya masih ada di kematian itu (label basi dihitung terpisah); ambang `TAG_PRECISION_MIN` = 70% | Perubahan aturan bisa menghapus tag; presisi mengukur aturan saat ini. Hanya mengukur false positive, bukan tag yang terlewat |
| 2026-12-15 | API Death mendapat `death_tick`; tidak masuk report Markdown dan input AI coach | Label butuh id kematian yang stabil; cache review AI tetap valid |
| 2026-12-15 | Snapshot G1: semua pemain hidup di-sampling 2 Hz (`SNAPSHOT_HZ`) dari freeze end sampai `end_tick`, dari `ticks` yang sudah ada (tanpa parse ulang); tick sampel = tick tersimpan terakhir ≤ freeze_end + k·(tick_rate/2) | Cukup rapat untuk titik keputusan G5 (±0,5 dtk), ukuran kecil (1,64 juta baris, 23,6 MB untuk 61 demo), build ±0,4 dtk per demo |
| 2026-12-15 | `enemies_known`: musuh hidup dihitung "diketahui" bila bit pemain hidup mana pun di tim sendiri (termasuk diri sendiri) menyala di `spotted_mask` musuh itu dalam `RADAR_MEMORY_SECONDS` = 5 dtk terakhir (OR tingkat tim, seperti radar in-game). Musuh yang sudah mati tidak dihitung (kill feed) | Hanya info radar yang diketahui pemain; 5 dtk ≈ penanda posisi terakhir di radar + callout singkat. Perlu dikalibrasi di G5 |
| 2026-12-15 | Jarak musuh yang diketahui diukur ke posisi TERAKHIR saat musuh itu terlihat tim, bukan posisi sekarang | Posisi sekarang = hindsight: di 29% pasangan musuh yang diketahui, musuh sudah pindah > 200 unit dari posisi terakhir terlihat |
| 2026-12-15 | Pemain mati tidak punya baris snapshot mulai sampel pertama dengan HP 0. Bot (steamid 0, pengganti pemain FACEIT yang disconnect) tidak punya baris tetapi dihitung sebagai pemain hidup dan musuh yang bisa terlihat; bot tidak dipakai sebagai pemberi info radar (slot controller tidak diketahui) | Pemain mati tidak mengambil keputusan; jumlah hidup harus cocok dengan HUD dan kill (cek: 0 selisih di 61 demo) |
| 2026-12-15 | Kolom snapshot `since_contact`: detik sejak kontak terakhir pemain sendiri (pemain melihat musuh atau dilihat musuh, dari `spotted_mask`), null bila belum ada kontak di ronde itu. Hanya untuk filter kandidat G5 ("tanpa kontak 1–2 dtk terakhir"), bukan fitur kemiripan. `MATE_NEAR_UNITS` = 800 (tebakan awal, dikalibrasi di G5) | "Dilihat musuh" tidak selalu diketahui pemain, jadi tidak boleh menentukan situasi |
| 2026-12-15 | Snapshot dibuat di akhir langkah parse `ingest` dan dibaca malas dari cache `snapshots.parquet` (`SNAPSHOT_VERSION`, dibuat ulang bila `ticks.parquet` lebih baru); CLI `road-to-donk snapshots` | Murah (±0,5 dtk, puncak RAM tambahan < 0,5 GB per demo, jauh di bawah parse awpy). Query NN atas 1,2 juta snapshot pro: median 15 ms |
| 2026-12-15 | G2: peluang menang = tabel lookup hitungan (ct_wins, n) per demo per kunci (alive_ct, alive_t, bomb_planted, bucket waktu, kelas buy CT/T); titik state di freeze end dan setelah tiap kill/plant, hanya dari tabel event (kills, bomb, economy, rounds) | Murah (0,7 dtk untuk 61 demo), bisa dicek; hitungan per demo membuat leave-own-demo-out cukup dengan pengurangan |
| 2026-12-15 | Kelas buy dari rata-rata equipment tim saat freeze end (hanya pemain dengan equipment > 0): eco < $1.500 ≤ force < $3.500 ≤ full | Ronde pistol/save ±$800; AK+helm+pistol $3.900, M4 $4.100; coach (equipment 0) tidak ikut |
| 2026-12-15 | Bucket waktu: sebelum plant 0–35 / 35–80 / ≥80 dtk sejak freeze end; setelah plant 0–15 / 15–30 / ≥30 dtk sejak plant | ≥30 dtk = sisa < 10 dtk, CT tanpa kit tidak sempat defuse. Validasi: belum ada efek terukur (Brier 0,1519 vs 0,1516 tanpa bucket); tetap dipakai sesuai rencana |
| 2026-12-15 | `WP_MIN_CELL` = 30; backoff: buang bucket waktu → kelas buy → status bom → selisih jumlah hidup → semua titik. Level dengan kunci null (ronde tanpa economy) dilewati | Brier hampir sama untuk 10–50, memburuk di 80 |
| 2026-12-15 | Edge case peluang menang: ronde knife dan ronde tanpa pemenang CT/T dilewati; kill di luar [freeze_end_tick, end_tick] diabaikan (termasuk setelah ronde diputuskan); semua kematian pemain mengurangi sisinya (team kill, bunuh diri, world, bot steamid 0); baris kill tanpa victim_side diabaikan; ukuran tim awal selalu 5; plant pertama saja; kill pada tick yang sama diterapkan berurutan | Dicek di 61 demo: di tick freeze end selalu 5 vs 5 (FACEIT mengisi slot kosong dengan bot, demo pro punya baris economy ke-6 = coach); jumlah hidup cocok dengan ticks di 9.847/9.847 titik |
| 2026-12-15 | State terminal peluang menang ditentukan aturan: CT habis → 0; T habis tanpa plant → 1; T habis setelah plant tetap dari tabel (CT harus defuse) | 907 state terminal cocok dengan pemenang ronde |
| 2026-12-15 | `source` tidak masuk kunci peluang menang: tabel gabungan dipakai untuk FACEIT dan pro | LODO Brier di ronde FACEIT: gabungan 0,1620 vs khusus FACEIT 0,1653 (selisih −0,0033, interval 95% −0,0080..+0,0010); di ronde pro: 0,1461 vs 0,1479 (signifikan). Semua di bawah baseline selisih jumlah hidup (FACEIT 0,1658, pro 0,1591) |
| 2026-12-15 | `peek_type` per engagement pemain target: kecepatan horizontal rata-rata pemain dan musuh dalam `PEEK_WINDOW_SECONDS` = 0,5 dtk sampai `first_seen_tick`; bergerak = > `HOLD_MAX_SPEED` = 100 u/s. `peek` (pemain bergerak, musuh diam), `hold` (pemain diam, musuh bergerak), `both_moving`, `both_still` | 0,5 dtk mencakup swing + counter-strafe (kecepatan tepat di first_seen sering sudah turun). 100 u/s ada di antara gerak akurat/jongkok (±73–77 u/s) dan shift-walk (±112–125 u/s). Kecepatan musuh boleh dipakai karena ini evaluasi, bukan konteks keputusan |
| 2026-12-15 | `saw_first`: pemain melihat musuh (`pairs`) sebelum musuh melihat pemain (`seen_by`). `enemy_first_seen_tick` = awal segmen kontak musuh (jeda `GAP_SECONDS`) paling awal yang beririsan dengan [first_seen − GAP, end + GAP]. Musuh yang tidak pernah melihat pemain: `saw_first` = True, `saw_first_ticks` null. Tick sama = False | Konsisten dengan `lost_first_sight` di death review. LOS simetris, jadi ±80% duel mulai di tick yang sama; benchmark memisahkan pemain dulu / tick sama / musuh dulu |
| 2026-12-15 | `prefire`: tembakan senjata dalam [first_seen − `PREFIRE_SECONDS` (0,5 dtk), first_seen) yang tidak teratribusi ke musuh lain yang terlihat dan arahnya (view 1 tick sebelum tembakan) ≤ `PREFIRE_MAX_DEG` = 5° dari dada musuh. `wallbang_before_seen`: damage senjata ke musuh dalam 1 dtk (GAP) sebelum first_seen. Kedua jendela tidak masuk ke jendela engagement sebelumnya dengan musuh yang sama | 5° ≈ lebar model pemain (±32 u) di ±370 u. Diketahui: arah pandang tanpa recoil membuat spray yang ditarik ke bawah tidak terhitung; ditinjau setelah data penuh / label G0 |
| 2026-12-15 | `PIPELINE_VERSION` 7: fakta duel G4 di engagements; `pairs` menyimpan kecepatan musuh (`e_vx`, `e_vy`); `seen_by` dibuat sebelum engagement | Kolom engagement berubah; semua demo diingest ulang (±19 menit untuk 61 demo) |
| 2026-12-15 | Peluang menang memakai smoothing hierarkis ke level induk (`WP_SMOOTHING` = 15, pseudo-count) menggantikan backoff biasa; nilai state yang belum selesai dipotong ke [1%, 99%] (`WP_CLIP`), state terminal tetap 0/1. Bucket waktu tetap dipakai | Keputusan Zidan. LODO Brier setelah ingest ulang v7: smoothing 0,1502 vs backoff 0,1519 (FACEIT 0,1612 vs 0,1619, pro 0,1439 vs 0,1461); k 10–30 hampir sama. Dengan smoothing, tanpa bucket waktu 0,1505 (pro lebih buruk, FACEIT sedikit lebih baik). Clip mencegah momen terlihat gratis/pasti karena sel kecil yang miring |
| 2026-12-15 | Phase 7 wave 2 (G9a, G3, spike G5 di Mirage) dikerjakan paralel oleh 3 agen di worktree terpisah, di-merge satu per satu dengan semua test | G9a butuh G2, G3 butuh G2+G4, spike G5 butuh G1+G2; ketiganya saling lepas |
| 2026-12-15 | Kematian di match report dan halaman Review match diurutkan menurut `wp_lost` (G2), termahal dulu; kematian tanpa nilai (setelah ronde selesai) di akhir; seri diurutkan ronde lalu tick. `DEATH_TAG_WEIGHTS` tidak lagi dipakai untuk urutan di sana (masih dipakai `priority` di deaths, input coach, urutan tag di presisi label, `priority_mean`) | Rencana G9: biaya nyata ke ronde lebih berguna daripada bobot tag manual |
| 2026-12-15 | Input AI coach tidak berubah oleh G9a: kematian tetap urut `rank` (prioritas tag) tanpa kolom baru; `rank` tetap ada di API sebagai nomor kematian coach, `cost_rank` untuk halaman; UI memetakan nomor coach ke `cost_rank` | Review berbayar yang sudah di-cache tetap valid terhadap G9a (cek: 61 demo, input identik). Catatan: ingest ulang v7 sendiri sudah mengubah input coach di 3 dari 4 review tersimpan |
| 2026-12-15 | Total peluang menang hilang = jumlah `wp_lost` semua kematian yang punya nilai, ditampilkan dalam "ronde" (1 = satu ronde penuh); peluang menang ditampilkan dibulatkan ke 5% (setengah ke atas, rumus sama di report dan UI), n sel di tooltip. `wp_lost` negatif (tabel empiris) ikut dijumlah | Jumlah peluang lintas ronde = ronde hilang secara ekspektasi; angka sebelum, sesudah dan selisih selalu konsisten. Total "hanya kematian bisa-dihindari" (rencana G9b) menyusul setelah label G3 divalidasi |
| 2026-12-15 | Momen G3: satu pertarungan = satu momen; engagement engaged yang berakhir kill/mati dibawa momen kill/mati, `duel` hanya untuk engaged tanpa korban. Tipe: duel, kill, death, plant, grenade, no_contact | Satu label per kejadian, tidak dobel di daftar momen |
| 2026-12-15 | Trade sebagai kolom `trade` di momen (gave di kill, received di mati), jendela TRADE_SECONDS seperti deaths.py | Konsisten dengan tag not_traded; G9 tetap bisa filter `type == "death"` |
| 2026-12-15 | Lempar granat = jumlah granat turun saat hidup + event tembak granat jenis sama ≤ `GRENADE_THROW_MATCH_SECONDS` (0,5 dtk) sebelumnya | Jeda umumnya 6–7 tick; turun tanpa event = granat dibuang/diberikan (±11% dari penurunan) |
| 2026-12-15 | Ronde tanpa kontak = tanpa engagement sama sekali, tanpa kill, tanpa mati; wp_after = hasil ronde | Bahan teks hipotesis G7, bukan vonis |
| 2026-12-15 | Kesalahan eksekusi momen: moving_shot (tembakan pertama tidak akurat; untuk mati: tag), seen_from_edge (appear edge; untuk mati: tag), slow_first_shot (appear crosshair dan tts > `MOMENT_SLOW_FIRST_SHOT_MS` = 600 ms; untuk mati juga bila tidak menembak pembunuh > 600 ms) | 600 ms ≈ persentil 90 donk (crosshair); jkowi ±20% duel, donk ±10–13% |
| 2026-12-15 | Penyebab yang bisa dihindari = kesalahan eksekusi kematian + lost_first_sight (selisih ≥ 2 tick) + crossfire; team kill dihitung kerugian dengan penyebab team_kill; bunuh diri/world tanpa penyebab (neutral) | slow_first_shot ikut karena memang bisa dihindari; tag kematian hanya untuk kill oleh musuh |
| 2026-12-15 | `SAW_FIRST_MIN_LEAD_TICKS` = 2 untuk saw_first/seen_first (konteks) dan lost_first_sight (penyebab). Tidak ada prefire tidak pernah dihitung kesalahan; prefire hanya konteks | 77% duel mulai di tick yang sama, ±1 tick kebanyakan noise; 31 dari 65 tag lost_first_sight tersisa. Prefire melewatkan spray yang ditarik turun |
| 2026-12-15 | Ambang label: blunder `wp_lost` ≥ 0,25, mistake ≥ 0,10, great `wp_added` ≥ 0,20 (inklusif); wp kosong (setelah ronde selesai) = 0. Granat dan ronde tanpa kontak berlabel `good` menurut tabel tapi `evaluated = False`; hitungan label hanya momen yang dinilai | Sesuai tabel rencana; granat dan ronde tanpa kontak tidak punya perubahan peluang menang atau fakta eksekusi untuk dinilai |
| 2026-12-15 | Spike G5: titik keputusan = snapshot G1 terakhir dalam [kontak − 4 dtk, kontak − 1 dtk] dengan kecepatan < 100 u/s, bila tidak ada snapshot di kontak − 2 dtk. Kontak = yang lebih awal dari first_seen pemain ke pembunuh dan first-seen pembunuh ke pemain | Grid snapshot membuat situasi pemain sejenis dengan kandidat. Jeda minimum 1 dtk: tanpa itu titik keputusan sering jatuh di counter-strafe ujung peek (median jarak ke kontak 0,8 → 1,4 dtk) |
| 2026-12-15 | Spike G5: pilihan dari spotted_mask (kontak dua arah atau mati) tiap 4 tick dalam 4 dtk; urutan utility_first → fall_back (≥ 300 u menjauh) → solo/team_peek (kecepatan rata-rata 0,75 dtk sebelum kontak > 100; team bila rekan kontak ±1 dtk atau ≤ 600 u) → hold (< 150 u) → reposition (kategori baru) | Flag spotted telat median 0,22 dtk dari ray-cast; ±30% momen aman pro adalah pindah posisi tanpa kontak yang tidak cocok dengan lima pilihan rencana |
| 2026-12-15 | Spike G5: kandidat = snapshot aman (kecepatan < 100, tanpa kontak sendiri 1,5 dtk) dari demo pro + FACEIT donk map sama; REF_K 60, REF_MAX_DISTANCE 2,5; L2 = skala posisi ×2; L3 belum. Saran hanya bila interval bootstrap 90% (pilihan terbaik − pilihan sendiri) seluruhnya > 0, tiap pilihan ≥ 5 kasus, total < 15 → "kasus serupa belum cukup" | Mirage: 47 dari 50 kasus punya ≥ 15 kasus serupa, 8 memberi saran, 39 "tidak ada pilihan yang jelas lebih baik". Masalah terbuka: bias seleksi (kasus pemain selalu berakhir kontak, hanya 19% kandidat kontak) |
| 2026-12-15 | `RADAR_MEMORY_SECONDS` 5 → 10 dtk (penanda radar + callout rekan), `SNAPSHOT_VERSION` 2 | Keputusan Zidan setelah spike G5. Efek kecil: `enemies_known` = 0 di snapshot aman pro 92% → 89%; hasil spike Mirage tetap 8/39/3 (suggest/no_clear/not_enough). Momen aman memang jarang punya musuh di radar |
| 2026-12-15 | Rujukan G5: tabel per pilihan dan saran hanya memakai kandidat yang juga mengalami kontak (spotted dua arah atau mati) dalam jendela pilihan 4 dtk. Kandidat diambil dari pool `REF_POOL_K` = 500 snapshot aman terdekat (≤ `REF_MAX_DISTANCE`, satu per demo/ronde/pemain), lalu `REF_K` terdekat yang kontak; pelebaran L1/L2 dan `REF_MIN_CASES` dihitung atas kandidat yang kontak. Baris "menghindari kontak" dari seluruh pool hanya konteks, tidak pernah jadi saran | Keputusan Zidan. Kasus pemain selalu berakhir kontak (kematian), sedangkan hanya 8% snapshot aman pro yang kontak; tanpa kontak semua pilihan ±0 pp dan ±90% selamat, jadi perbandingan lama sebenarnya "bertarung vs tidak". Mirage: suggest 8 → 2, no_clear 39 → 28, not_enough 3 → 20, L2 dipakai 40 dari 50 kasus |
| 2026-12-15 | Pilihan `reposition` dipecah: `advance` (jarak ke titik rujukan berkurang ≥ `ADVANCE_UNITS` = 150 u) dan `rotate` (sisanya yang bergerak ≥ `HOLD_RADIUS`). Urutan aturan: utility_first → fall_back → solo/team_peek → hold → advance → rotate | Keputusan Zidan. `reposition` (±30% momen aman pro) tidak bisa dijadikan saran. Snapshot pro acak: rotate 18%, advance 10%; dengan kontak advance hanya 1% (bergerak saat kontak sudah terbaca peek) |
| 2026-12-15 | Rujukan G5: tiap (demo, ronde, pemain) di tabel kontak diwakili snapshot terdekatnya YANG kontak, bukan snapshot terdekatnya secara umum (pool untuk baris "menghindari kontak" tetap snapshot terdekat per kunci) | Keputusan Zidan. Pemain yang snapshot terdekatnya belum kontak tapi sedikit kemudian kontak sebelumnya hilang. Mirage: suggest/no_clear/not_enough 2/28/20 → 3/37/10; level L1 10 → 23 dari 50; kandidat kontak median 18 → 20 |
| 2026-12-15 | Teks review (G7) dari template: Python (`review_text.py`) hanya mengirim kunci Inggris stabil + parameter angka/enum (`{key, params, hindsight}`); kata-kata di namespace i18next `review` (`web/src/locales/review/`), terpisah dari string UI. Registry 83 kunci; test kontrak dua arah (kunci, placeholder en = id = parameter Python, tanpa digit di template) | Kunci dan parameter bisa diuji dua arah; teks bisa diubah tanpa menyentuh kode; tidak bentrok dengan bagian `gameReview` di en/id.json |
| 2026-12-15 | Aturan angka teks review: peluang menang dibulatkan ke 5% (`pct_step`, setengah ke atas); perubahan satu momen = selisih dua nilai yang sudah dibulatkan; rata-rata rujukan dibulatkan ke poin bulat; tanpa desimal; nama `_pct`/`_pp` menentukan format; template tidak boleh berisi digit | Angka di teks sama dengan yang tampil di eval bar dan death summary; semua angka berasal dari kode (semangat `check_review`) |
| 2026-12-15 | Crossfire dan posisi musuh yang tidak ada di radar ditulis sebagai item hindsight (ditandai, kotak terpisah di UI), walau crossfire tetap penyebab label | Prinsip 2.5: hindsight boleh dipakai untuk evaluasi, tapi teks memisahkannya dari yang diketahui pemain |
| 2026-12-15 | Kartu ronde: momen penentu = momen dinilai dengan perubahan peluang menang (tampil) terbesar; ronde menang dengan inaccuracy/mistake/blunder tetap disebut; ronde tanpa kontak hanya mendapat pertanyaan soal posisi/waktu; ronde tanpa momen dinilai tanpa kalimat soal kesalahan | Sesuai G7; "tidak ada kesalahan" tidak bermakna bila tidak ada yang dinilai |
| 2026-12-15 | Kabut perang G10: status per musuh per frame replay 16 Hz = 3 dilihat pemain (ray_vis di tick mana pun dalam (frame−4, frame]), 2 di radar tim (spotted_mask memuat bit pemain hidup setim, termasuk pemain), 1 memori (terlihat/di radar dalam `RADAR_MEMORY_SECONDS` terakhir, digambar di posisi terakhir yang diketahui, memudar), 0 tidak diketahui (juga musuh mati) | Sama dengan radar in-game dan snapshots.py; semua tick dihitung supaya kontak di antara dua frame tidak hilang; penglihatan sendiri juga mengisi memori |
| 2026-12-15 | Data kabut ditambahkan ke payload replay sebagai string digit per musuh + daftar posisi terakhir per awal rentang memori; null untuk pemain tanpa tabel pairs (bukan pemain target) | Ringkas (+2% ukuran payload), tidak perlu cache baru |
| 2026-12-15 | Eval bar dan momen di replay dari sudut tim pemain; tampilan dibulatkan 5%, n sel di tooltip; momen penentu = momen dinilai dengan \|Δwp\| terbesar (seri: yang paling awal). Endpoint `GET /api/review/{demo_id}[/{round}]` | Sesuai rencana G2/G10; momen granat/tanpa kontak tidak dinilai sehingga tidak ikut |
| 2026-12-15 | Opsi Game Review di URL: `?eval=0`, `?moments=0`, `?fog=reality` (default eval dan momen tampil, kabut "pandanganmu"; diubah dari default "kenyataan" atas keputusan Zidan supaya hindsight hanya tampil bila diminta); OBS replay membaca `?fog=` | Tampilan tetap bisa dibuka lewat URL / dipakai sebagai browser source OBS |

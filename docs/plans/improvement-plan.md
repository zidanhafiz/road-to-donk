# Phase 7: fitur pembeda

_Disusun 15 Des 2026. Dokumen kerja untuk Claude Code, lanjutan `docs/roadmap.md`. Dikerjakan bersama/setelah Phase 6 (`docs/plans/migration-plan.md`, migrasi ke FastAPI + React). Prinsip di roadmap bagian 1 tetap berlaku._

## 1. Tujuan

Phase 0–4 menghasilkan tool yang jalan: pipeline demo → engagement → metrik → death review → dashboard → AI coach → ghost donk. Phase ini menambah analisis yang **tidak ada di tool lain** (Leetify, Scope.gg, CS Demo Manager, Refrag), memakai keunggulan yang sudah dimiliki:

1. **Visibility ray-cast per tick**, dua arah (`pairs_<player>` dan `seen_by_<player>`), bukan flag spotted.
2. **Data donk** sebagai pembanding per situasi (ghost), bukan rata-rata populasi.
3. **AI coach yang angkanya dicek kode** (`check_review`).

Setiap item harus tetap melayani grinding (prinsip 1) dan sebisa mungkin menghasilkan sesuatu yang bisa ditampilkan di konten.

## 2. Data yang tersedia (dicek 15 Des 2026)

| Sumber | Demo | Ronde |
|---|---|---|
| jkowi FACEIT | 10 | 210 |
| donk FACEIT | 12 | 248 |
| donk pro (HLTV) | 39 | 838 |

Per map (demo jkowi / donk): Mirage 3/13, Nuke 2/8, Anubis 2/8, Ancient 1/8, Dust 2 1/8, Inferno 1/0, Cache 0/6.

Yang sudah ada dan relevan:
- `ticks`: semua pemain, **setiap tick** (64 Hz) selama ronde live: posisi, kecepatan, pitch/yaw, flash, granat yang dibawa.
- `pairs_<player>`: per tick × musuh hidup: `los`, `in_fov`, `ray_vis`, jarak, posisi dan kecepatan pemain, posisi musuh.
- `seen_by_<player>`: arah sebaliknya (musuh melihat pemain).
- `shots`: tick, pitch/yaw, senjata, `inaccuracy`, sisa peluru.
- `rounds`: `winner`, `winner_side`, `reason`. `economy`: equipment saat freeze end. `bomb`: plant selesai.
- `engagements`/`metrics`: `first_seen_tick`, `speed_at_seen`, `first_shot_tick`, `xh_err`, `appear_type`, `outcome`, dll.

## 3. Hubungan dengan Phase 6 (migrasi ke FastAPI + React)

Migrasi sudah diputuskan (`docs/plans/migration-plan.md`). Phase 6 tidak mengubah pipeline analisis, jadi setiap item di sini dipecah menjadi dua bagian:

- **Bagian inti** (modul Python, Parquet, CLI, report Markdown, input coach): tidak bergantung pada UI. Boleh dikerjakan sebelum, di sela, atau sesudah Phase 6.
- **Bagian UI**: **hanya dibangun di React** (endpoint FastAPI + halaman/komponen), tidak di Streamlit, supaya tidak dikerjakan dua kali. Streamlit hanya dipakai sampai paritas 6.7.

Aturan Phase 6 yang ikut berlaku untuk semua item:
- **Kunci stabil berbahasa Inggris** di data dan API (mis. tag `missed_common_angle`, metrik `prefire_rate`). Label dan penjelasannya masuk `web/src/locales/en.json` dan `id.json`, bukan teks Indonesia di kode.
- **Identitas tidak di-hardcode** (persiapan 6.8): modul baru membaca pemain dari `config.PLAYERS`, bukan string `"jkowi"`/`"donk"`.
- **Prompt coach** ikut parameter bahasa dari 6.4. Perubahan input coach di sini (A1, A3, A4, B1) digabung dengan perubahan itu bila waktunya berdekatan, supaya `COACH_INPUT_VERSION` tidak naik berkali-kali.
- Penyimpanan tetap Parquet. DuckDB (C1) membaca Parquet langsung; tidak ada server database.

## 4. Ringkasan item dan urutan

| ID | Item | Track | Perkiraan | `PIPELINE_VERSION` naik | Bagian UI butuh (Phase 6) |
|---|---|---|---|---|---|
| A0 | Validasi tag kematian | Fondasi | 0,5–1 hari | Tidak | 6.4 Review match |
| A1 | Peek vs hold + prefire | Analisis | 2–3 hari | Ya (kolom engagement baru) | 6.4, 6.5 Saya vs donk |
| A2 | Peta pre-aim "mata donk" | Analisis | 4–6 hari | Tidak (tabel turunan + cache) | 6.3 Radar replay |
| A3 | Win probability + biaya kematian | Analisis | 3–4 hari | Tidak (model + kolom turunan) | 6.4 |
| A4 | Loop latihan: drill → metrik → hasil | Analisis | 2–3 hari | Tidak | Halaman baru "Latihan" |
| B1 | Donk Gap Index | Konten | 1–2 hari | Tidak | 6.5 Progres, 6.6 OBS |
| B2 | Klip replay ghost untuk video | Konten | 1–2 hari | Tidak | 6.6 OBS replay |
| C1 | Tanya demo (bahasa natural → kueri) | Lanjutan | 3–4 hari | Tidak | Halaman baru (chat) |
| C2 | Coach antar ronde lewat GSI | Lanjutan | 1–2 minggu | Tidak | Server FastAPI + tampilan OBS |
| C3 | Analisis spray | Lanjutan | 1 minggu | Mungkin | 6.4 |
| C4 | Disiplin suara langkah | Lanjutan | 2–3 hari | Tidak | 6.4 (tag baru) |

**Urutan kerja.** Bagian inti: A0 → A1 → A2 → A3 → B1 → A4. Bagian UI tiap item menyusul saat halaman React-nya sudah ada di Phase 6. Setelah Phase 6 selesai (6.7): B2 → C1 → C2/C3/C4.

Alasannya: A0 kecil dan membuat tag (dipakai A3, A4, B1) bisa dipercaya. A1 kecil dan kolomnya dipakai B1 dan coach. A2 adalah pembeda terbesar. A3 memperbaiki urutan prioritas death review dan coach. B1 dikerjakan setelah A1 supaya definisi indeksnya tidak cepat berubah. A4 butuh beberapa match baru untuk diuji, jadi sengaja di tengah. B2 dan C1–C2 paling banyak menyentuh UI, jadi menunggu React.

**Pilihan yang masih terbuka untuk Zidan:** bagian inti Phase 7 dikerjakan **sebelum** Phase 6 (dapat insight baru lebih cepat, tapi hasilnya hanya tampil di report Markdown/CLI sampai React jadi), atau **sesudah** (tampil langsung di UI baru, insight menunggu beberapa minggu). Keduanya bisa; yang tidak boleh adalah membangun UI-nya dua kali.

Setiap item: satu commit per tugas, catat perubahan definisi di log keputusan roadmap, perbarui input coach bila metriknya masuk ke review (naikkan `COACH_INPUT_VERSION`).

---

## 5. Track A: analisis inti

### A0. Validasi tag kematian di dashboard

**Masalah.** Kriteria selesai Phase 2 (cek manual ±20 kematian bertag) belum dikerjakan. A3, A4, dan B1 memakai tag, jadi akurasinya perlu diketahui dulu.

**Tugas**
1. Inti: modul `labels.py` (baca/tulis + ringkasan presisi) dan endpoint `GET/PUT /api/matches/{demo_id}/labels`. UI: di halaman Review match React (6.4), setiap kematian × tag diberi tombol ✓ / ✗ dan catatan opsional. Bila Zidan ingin mulai melabeli sebelum 6.4 selesai, cukup isi CSV-nya langsung dari daftar kematian di match report (tanpa UI Streamlit).
2. Label disimpan di **`labels/death_tags.csv`** (`demo_id`, `round_num`, `death_tick`, `tag`, `verdict`, `note`, `labeled_at`). Bukan di `data/`, karena label tidak bisa dibuat ulang dari demo. Isinya tanpa nickname, jadi boleh di-commit sebagai backup.
3. Ringkasan presisi per tag (benar / dilabeli) di `summary.md` dan halaman Progres React.
4. Label tetap berlaku setelah ingest ulang, karena kuncinya `demo_id` + `death_tick` + `tag`, bukan `engagement_id`.

**Selesai bila:** ≥20 kematian dilabeli Zidan. Tag dengan presisi < 70% dicatat aturannya untuk diperbaiki.

### A1. Peek vs hold + prefire

**Kenapa beda.** Tool lain memberi win rate duel secara umum. Di sini duel dipecah menurut siapa yang bergerak masuk ke pandangan siapa, dan prefire diukur dengan visibility sungguhan. Duel menang jkowi 41% vs donk 60%, dan pemisahan ini kemungkinan menunjukkan di mana gap-nya.

**Definisi awal** (ambang di `config.py`, dikalibrasi dengan melihat distribusinya dulu):
- `peek_type` per engagement di `first_seen_tick`, memakai kecepatan horizontal rata-rata pemain dan musuh dalam `PEEK_WINDOW_SECONDS` (±0,25 detik) sebelumnya:
  - `peek`: pemain ≥ `PEEK_MIN_SPEED`, musuh < `HOLD_MAX_SPEED`
  - `hold`: pemain < `HOLD_MAX_SPEED`, musuh ≥ `PEEK_MIN_SPEED`
  - `both_moving`, `both_still`
- `saw_first`: pemain melihat musuh (`ray_vis`, `pairs`) lebih dulu daripada musuh melihat pemain (`seen_by`), dengan selisih tick. Karena FOV tidak simetris, ini bisa berbeda dari "siapa yang peek".
- `prefire`: ada tembakan pemain di `[first_seen_tick − PREFIRE_SECONDS, first_seen_tick)` yang arahnya ≤ `PREFIRE_MAX_DEG` dari titik dada musuh (posisi musuh dari `ticks`, saat itu belum terlihat). Ditambah `wallbang_before_seen`: damage ke musuh itu sebelum first-seen.

**Catatan.** Analisis kesalahan setelah match boleh memakai posisi musuh yang belum terlihat. Aturan "hanya info yang diketahui pemain" berlaku untuk fitur konteks (ghost/ML), bukan untuk evaluasi. Peeker's advantage karena jaringan tidak terlihat di demo (prinsip 4), jadi yang diukur hanya geometri dan gerak.

**Tugas**
1. Hitung kolom di `engagement.py` (atau modul baru `duel.py`), unit test dengan data sintetis.
2. `PIPELINE_VERSION` 7, ingest ulang semua demo.
3. Benchmark: win rate per `peek_type` dan `saw_first`, prefire rate (dari engagement `engaged`), jkowi vs donk FACEIT vs donk pro. Filter per map/side.
4. Masuk ke match report Markdown dan input coach. UI: endpoint benchmark + halaman Saya vs donk dan Review match di React.
5. Catat definisi di log keputusan. Kunci baru (`peek`, `hold`, `prefire`, …) masuk file terjemahan en/id.

**Selesai bila:** n per kategori ditampilkan di semua tabel. Sampel 10 engagement `prefire` dicek di replay dan masuk akal.

### A2. Peta pre-aim "mata donk"

**Kenapa beda.** Crosshair error mengukur seberapa jauh crosshair dari musuh. A2 menjawab pertanyaan yang lebih berguna: **dari posisi ini, sudut mana yang seharusnya dijaga?** Jawabannya diambil dari ke mana donk melihat di tempat yang sama. Hanya memakai arah pandang pemain sendiri, jadi aman terhadap aturan informasi.

**Definisi awal**
- Sel: grid `PREAIM_CELL_UNITS` (±150 unit) per (map, side). Tinggi dipisah per lantai di Nuke (pakai batas z, seperti radar dua lantai). Sel dengan sampel donk < `PREAIM_MIN_SAMPLES` digabung ke tetangga atau ditandai "data kurang".
- Sampel donk: tick saat donk hidup, tidak ter-flash, **tidak sedang melihat musuh** (pre-contact), diturunkan ke 4 Hz. Simpan (sel, yaw, pitch).
- Distribusi: histogram yaw per sel (bin 10°) → sudut utama (puncak) dan porsi waktu per sudut.
- Untuk setiap engagement jkowi: arah kemunculan musuh = bearing pemain → musuh di `first_seen_tick`. `donk_cover` = porsi waktu pre-contact donk di sel itu yang yaw-nya dalam ±`PREAIM_MATCH_DEG` (15°) dari bearing tersebut.
- Tag/flag baru `missed_common_angle`: musuh muncul dari sudut yang dijaga donk ≥ `PREAIM_COMMON_FRAC` dari waktunya, sementara engagement jkowi `appear_type = edge`.
- Skor per map: kemiripan distribusi sudut jkowi vs donk di sel yang sama-sama dikunjungi (mis. overlap histogram).

**Output**
- Gambar radar per (map, side): kerucut sudut utama donk per sel (matplotlib, 16:9 untuk konten) di `output/konten/preaim_<map>_<side>.png`.
- Layer opsional di radar replay React (6.3): kerucut donk di sel tempat pemain berada saat itu. Data lewat endpoint terpisah per (map, side), tidak ditambahkan ke payload replay per ronde.
- Match report: daftar engagement `missed_common_angle` dengan `demo_gototick`.

**Batasan.** Data cukup untuk Mirage (13 demo donk), Nuke/Anubis/Ancient/Dust 2 (8). Inferno tidak ada. Peran donk di pro (entry/rifler) bisa berbeda dari posisi jkowi; tampilkan filter `source` dan jumlah sampel per sel.

**Tugas**
1. Spike: bangun distribusi untuk Mirage CT, lihat gambarnya, pilih ukuran sel.
2. Modul `preaim.py` + cache per demo (`preaim_<player>.parquet`) dengan versi sendiri (`PREAIM_VERSION`).
3. `donk_cover` dan `missed_common_angle` per engagement, gambar radar, CLI `road-to-donk preaim [--map]`.
4. Bagian match report, input coach. UI: layer di komponen replay React.

**Selesai bila:** gambar Mirage dan Nuke masuk akal saat dicek Zidan (sudut yang ditandai memang sudut umum), dan `missed_common_angle` dicek di ±10 engagement.

### A3. Win probability dan biaya kematian

**Kenapa.** Prioritas kematian sekarang memakai bobot tag manual (`DEATH_TAG_WEIGHTS`). Mati 1v1 post-plant dengan rifle berbeda jauh dari mati di ronde eco yang memang kalah. Biaya kematian = turunnya peluang menang tim.

**Definisi awal**
- Model: regresi logistik per side (CT/T). Fitur: jumlah hidup per tim, rata-rata equipment per tim saat freeze end, bom sudah ditanam, sisa waktu ronde (atau sisa waktu bom setelah plant), opsional total HP.
- Data latih: semua ronde dari 61 demo (±1.300 ronde). Model memakai keadaan tim, jadi semua ronde bisa dipakai, bukan hanya yang ada pemain target. Snapshot di setiap kill + freeze end.
- Validasi: leave-one-demo-out. Brier score dibandingkan baseline (selisih jumlah hidup saja), plus plot kalibrasi. Model FACEIT dan pro dicek terpisah karena cara mainnya berbeda.
- `wp_lost` per kematian = WP tim sebelum kematian − WP sesudahnya. Simetris: `wp_added` per kill.

**Catatan.** Model ini memakai ekonomi musuh. Tidak melanggar aturan, karena ini evaluasi, bukan fitur konteks yang diketahui pemain. Tetap dicatat di log keputusan.

**Tugas**
1. `winprob.py`: bangun snapshot, latih, simpan koefisien (`data/models/winprob.json`) dengan versi.
2. Laporan validasi (Brier, kalibrasi) di `output/winprob.md`.
3. Kolom `wp_lost` di `deaths`. Urutan prioritas di match report = `wp_lost` × faktor tag (definisi ditulis di log keputusan).
4. Input coach: `wp_lost` per kematian, supaya "3 kesalahan terbesar" memilih kematian yang mahal.

**Selesai bila:** model lebih baik dari baseline di validasi silang, dan urutan kematian baru dicek Zidan di 2 match (lebih masuk akal atau tidak).

### A4. Loop latihan: drill → metrik → hasil

**Kenapa beda.** Coach memberi latihan, tapi tidak ada yang mengecek apakah latihannya berhasil. Loop ini menutupnya.

**Definisi awal**
- `Drill` di output coach ditambah `target_metric` dari daftar tetap (mis. `accurate_speed`, `ttd_ms`, `xh_err_crosshair`, `edge_rate`, `prefire_rate`, `moving_shot_rate`). Prompt coach versi baru.
- Zidan menandai drill aktif dan, bila mau, mencatat sesi latihan (tanggal, menit). Disimpan di `labels/training_log.csv` (tidak bisa dibuat ulang, jadi di luar `data/`).
- Evaluasi: baseline = N match terakhir sebelum drill mulai (default 5), hasil = match sesudahnya. Tampilkan selisih **dengan interval bootstrap** dan n engagement. Bila interval melewati nol, tampilkan "belum bisa disimpulkan", bukan "membaik".

**Tugas**
1. Skema `target_metric` + perubahan prompt coach (digabung dengan parameter bahasa 6.4 bila berdekatan) + test `check_review`.
2. Inti: `training.py` (evaluasi sebelum/sesudah + bootstrap) dan CLI `road-to-donk training`. UI: halaman React "Latihan" (drill aktif, catatan sesi, grafik metrik sebelum/sesudah).
3. Input coach berikutnya menyertakan status drill sebelumnya, supaya review baru bisa bilang "latihan X belum terlihat hasilnya".

**Selesai bila:** satu drill berjalan ≥5 match dan hasilnya tampil dengan intervalnya.

---

## 6. Track B: konten

### B1. Donk Gap Index

**Tujuan.** Satu angka per match, "seberapa dekat ke donk", yang bisa dilacak sepanjang challenge level 3 → 10.

**Definisi awal**
- Komponen: median TTD, % tembakan pertama akurat, win rate duel, median crosshair error (`crosshair`), % engagement `edge`, prefire rate (setelah A1).
- Pembanding: donk FACEIT (bukan pro). Per komponen: posisi jkowi antara "baseline" (nilai jkowi di 3 match pertama) dan donk, diskalakan 0–100, lalu rata-rata berbobot. 100 = setara donk.
- n per match kecil, jadi tampilkan juga rata-rata bergulir 3 match.
- **Definisi dikunci dengan `GAP_INDEX_VERSION`.** Bila berubah, seluruh riwayat dihitung ulang dan dicatat di log keputusan, supaya grafik di konten tetap bisa dibandingkan.

**Output:** inti: kolom di `matches`/report, grafik 16:9 di `output/konten/gap_index.png`, angka di match report dan input coach. UI: grafik di halaman Progres React dan di tampilan OBS `/obs/progress` (6.6).

### B2. Klip replay ghost untuk video

**Tujuan.** Klip "saya vs ghost donk" siap pakai di video.

**Pendekatan.** Phase 6.6 sudah membuat route OBS `/obs/replay/:demo_id/:round` (1920×1080, dengan parameter ghost). Merekam route itu di OBS sudah menghasilkan video, jadi B2 cukup menambah preset konten di route tersebut, bukan membuat renderer video sendiri.

**Tugas**
1. Parameter preset di route OBS replay: mulai/selesai otomatis di sekitar engagement, slow motion di sekitar first-seen, judul (map, ronde, situasi), label "donk (pro, <event>)" / "donk (FACEIT)".
2. Opsional, bila rekam OBS terlalu repot: tombol "Ekspor klip" di replay React yang merekam canvas (`canvas.captureStream()` + `MediaRecorder` → WebM).

---

## 7. Track C: lanjutan

### C1. Tanya demo (bahasa natural → kueri)

- Contoh: "berapa kali saya mati di B apps sebagai CT setelah 1:00?"
- LLM menulis SQL DuckDB atas Parquet (koneksi read-only, daftar tabel dan kolom di prompt). Kode menjalankan kuerinya. Jawaban menampilkan tabel hasil + SQL-nya.
- Aturan angka yang sama dengan coach: setiap angka di jawaban teks harus ada di hasil kueri (pakai ulang pendekatan `check_review`).
- UI: halaman chat di React, endpoint `POST /api/ask` (berbayar, konfirmasi seperti coach).

### C2. Coach antar ronde lewat GSI

- CS2 Game State Integration: file cfg di folder game, CS2 mengirim JSON ke server lokal (state pemain sendiri, fase ronde, statistik match).
- Batasan: GSI tidak memberi kecepatan saat menembak atau visibility, jadi "deteksi kesalahan live" tidak mungkin. Yang realistis: saat freezetime, tampilkan pengingat dari review coach terakhir dan drill aktif (A4), plus statistik ringan (K/D ronde, uang).
- Tampil di jendela terpisah / layar kedua; tidak menyuntik apa pun ke game. **Cek dulu aturan FACEIT Anti-Cheat** soal aplikasi pihak ketiga yang berjalan saat match.
- Server FastAPI dari Phase 6 menerima POST GSI (`/api/gsi`, hanya dari localhost). Tampilan berupa route OBS atau jendela browser kecil yang update live (SSE/WebSocket). Karena itu C2 menunggu Phase 6 selesai.

### C3. Analisis spray

- Dari `shots` (pitch/yaw per tembakan, `inaccuracy`) dan `ticks`: perubahan sudut pandang selama spray dibanding kompensasi recoil.
- Pola "ideal" diturunkan dari spray donk sendiri (rata-rata kompensasinya per peluru per senjata), bukan tabel recoil dari luar yang belum dicek.
- Metrik: deviasi per peluru ke-N untuk AK dan M4, jkowi vs donk; contoh spray terburuk dengan `demo_gototick`.

### C4. Disiplin suara langkah

- Tag kematian `loud_before_death`: pemain berlari (kecepatan di atas ambang langkah berbunyi) dalam jangkauan dengar musuh yang belum terlihat, dalam beberapa detik sebelum mati.
- Ambang kecepatan langkah berbunyi dan jangkauan dengar CS2 **harus diverifikasi** dulu (belum ada sumber yang dicek).
- Hanya untuk evaluasi setelah match, tidak dipakai sebagai konteks ghost.

---

## 8. Risiko umum

- **Sampel kecil.** jkowi baru 10 demo, Inferno tanpa data donk. Semua tabel menampilkan n, dan perbandingan dengan n kecil diberi catatan.
- **Definisi bergeser.** Setiap metrik baru masuk log keputusan. B1 memakai versi supaya grafik konten konsisten.
- **Pro vs FACEIT.** Pembanding utama tetap donk FACEIT. Data pro dipakai bila FACEIT terlalu tipis (A2, A3), dengan filter `source` tetap tersedia.
- **Label manual** (`labels/`) tidak bisa dibuat ulang: di-commit, tidak ditaruh di `data/`.

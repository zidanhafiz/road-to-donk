# road-to-donk

Tool analisis demo CS2 pribadi: membandingkan permainan jkowi (FACEIT) dengan donk dan
memberi review per match. Konteks dan rencana kerja ada di `docs/roadmap.md`.

## Setup

Butuh [uv](https://docs.astral.sh/uv/) dan Python 3.12, serta [Node.js](https://nodejs.org/) (npm) untuk
membangun tampilan web.

```sh
uv sync
cd web && npm ci && npm run build && cd ..   # tampilan React -> src/road_to_donk/api/static/
```

Ulangi `npm run build` setelah mengubah kode di `web/`. RAM: memproses satu demo memakai ±7–8 GB
(demo FACEIT) sampai ±13 GB (demo turnamen besar) sesaat; disarankan 16 GB, lebih aman 32 GB.

## Aplikasi tanpa terminal (Windows)

Sekali saja, dari terminal biasa (bukan dari dalam aplikasi Claude: AppData di sana divirtualisasi):

```sh
uv run road-to-donk install-shortcut   # ikon "Road to Donk" di Desktop dan Start Menu
```

Klik ikonnya: server jalan tersembunyi di latar belakang (tanpa jendela terminal) dan aplikasi terbuka di
jendela sendiri (Edge atau Chrome mode app, cadangan: browser default). Klik lagi saat server sudah jalan
hanya membuka jendela baru. Server berhenti sendiri ±5 menit setelah semua jendela ditutup, tapi tidak
selama ada job yang berjalan (ingest yang sedang jalan tetap selesai). Bila kode Python berubah, klik
berikutnya mengganti server lama dengan yang baru (kecuali ada job yang berjalan). Masalah muncul di kotak
pesan Windows; log di `data/logs/launcher.log` dan `data/logs/server.log`.

Alur setelah main FACEIT: klik ikon → halaman **Ingest demo** → seret `.dem.zst` dari match room ke
kotak unggah → tunggu ±1–2 menit → buka review. File demo dihapus otomatis setelah dianalisis (lihat
"Penyimpanan" di bawah). Demo donk sama: demo FACEIT donk, `.dem` turnamen (centang "pro"), atau arsip
`.rar` HLTV.

## Dashboard

```sh
uv run road-to-donk dashboard
```

Membuka aplikasi web lokal di http://127.0.0.1:8502 (FastAPI + React, hanya bisa dibuka dari komputer
ini; `--port` untuk port lain, `--no-browser` agar browser tidak dibuka otomatis). Tampilan dua bahasa:
Inggris (default) dan Indonesia, pilih di kanan atas atau dengan `?lang=id`.

- **Match**: daftar match dengan skor, K/D, metrik kunci, dan penyebab mati utama. Klik baris untuk review.
- **Review match**: metrik match vs kamu biasanya vs donk, strip ronde (klik ronde untuk radar replay),
  kematian bertag dengan `demo_gototick` siap salin dan tautan Radar ke tick-nya. Bagian
  **Review AI coach** menampilkan review Claude dalam bahasa tampilan, atau tombol untuk membuatnya
  (berbayar, dengan konfirmasi biaya; lihat AI coach di bawah).
- **Progres**: Elo (bila FACEIT di-sync), metrik dan penyebab kematian per match dengan garis donk.
- **Saya vs donk**: benchmark dengan filter map, senjata, dan cara musuh muncul.
- **Radar replay**: replay 2D per ronde (posisi, arah pandang, FOV kamu, tembakan, smoke, kill).
  Pilih salah satu engagement kamu di ronde itu untuk memutar **ghost donk** (lihat di bawah).
  Semua pilihan ada di URL, jadi tautannya bisa disimpan atau dibagikan.
- **Ingest demo**: unggah demo (`.dem`, `.dem.zst`, `.rar` HLTV), proses demo baru di `demos/` dan match
  yang perlu dianalisis ulang, import arsip `.rar`, Sync FACEIT, dengan progres job langsung, tanpa
  terminal. Kartu **Penyimpanan** menampilkan ruang disk demo mentah, tombol untuk menghapus demo yang
  sudah dianalisis, dan pengaturan hapus otomatis.

API-nya terdokumentasi di http://127.0.0.1:8502/api/docs.

### Tampilan OBS

Halaman `/obs/...` berukuran tetap 1920×1080 tanpa navigasi, untuk Browser Source di OBS (lebar 1920,
tinggi 1080; nyalakan "Refresh browser when scene becomes active"). Semua menerima `?lang=en|id` dan
`?transparent=1` (latar tembus pandang).

- `/obs/replay/<demo_id>/<ronde>`: radar replay; parameter sama dengan halaman Radar replay
  (`player`, `ghost`, `rank`, `t`) plus `autoplay=1`, `speed=`, `loop=1`, `from=`/`to=` (tick, untuk klip).
- `/obs/match-card/<demo_id>`: kartu satu match (skor, mekanik vs biasanya vs donk, penyebab kematian).
- `/obs/progress` dan `/obs/vs-donk`: atur dulu di halaman Progres atau Saya vs donk, lalu salin URL-nya
  dan tambahkan `/obs` di depan path.

### FACEIT (opsional)

Buat server-side API key di developers.faceit.com, lalu tulis di file `.env` di root proyek:

```
FACEIT_API_KEY=...
```

Tombol **Sync FACEIT** di halaman Ingest lalu mengambil tanggal dan skor asli tiap match,
mencatat snapshot Elo, dan menampilkan match 30 hari terakhir yang demonya belum diunduh.
Data API tidak menyediakan Elo per match, jadi grafik Elo terbentuk dari snapshot setiap sync.

### AI coach (opsional)

Isi API key Anthropic di `.env`:

```
LLM_API_KEY=sk-ant-...
```

Di dashboard, review mengikuti bahasa tampilan (Inggris dan Indonesia adalah review terpisah, masing-masing
dibayar sekali). `road-to-donk coach` mengirim ringkasan match (angka hasil kode, tanpa nickname pemain lain)
ke Claude dan menulis review: 3 kesalahan terbesar, momen tonton ulang dengan `demo_gototick`,
dan latihan minggu ini. Setiap angka di review dicek otomatis terhadap data match; review yang
tidak lolos diulang sekali, lalu ditandai bila tetap gagal. Model default `claude-sonnet-5-5`
(±$0,03 per match), diatur di `config.py`; `--model claude-haiku-5-5` lebih murah (±$0,003)
tapi reviewnya lebih dangkal. Review disimpan di `data/coach/` per model dan tidak dibuat ulang
tanpa `--force`. Review model non-default ditulis ke `output/coach/<demo_id>.<model>.md`.
CLI menulis review Indonesia; `--lang en` untuk Inggris (`output/coach/<demo_id>.en.md`).

### Ghost donk

Untuk setiap engagement kamu, ghost donk mencari engagement donk yang situasinya paling mirip
(demo FACEIT dan turnamen) memakai info yang kamu ketahui saat musuh pertama terlihat: posisi
kamu, posisi musuh itu, jam ronde, jumlah pemain hidup per tim, kelas senjata, rata-rata
equipment tim kamu, granat yang kamu bawa, dan apakah bom sudah ditanam. Definisi dan bobot
jarak ada di docstring `src/road_to_donk/ghost.py` (konstanta `GHOST_*` di `config.py`).

- `road-to-donk ghost --match <id>` menulis `output/ghost/<demo_id>.md`: tiap engagement dengan
  3 situasi donk terdekat, hasilnya, dan demo + tick untuk ditonton.
- `road-to-donk ghost --match all` meringkas per map: win rate kamu vs win rate donk di situasi mirip.
- Di **Radar replay**, track donk dari demo lain digeser waktunya supaya saat donk pertama melihat
  musuhnya jatuh di saat kamu melihat musuhmu. Jarak di atas `GHOST_LOOSE_DISTANCE` diberi
  catatan bahwa situasinya kurang mirip.

Inferno belum punya pembanding (donk tidak memainkannya di data saat ini).

## Penyimpanan: demo dihapus setelah dianalisis

Demo mentah makan 170–450 MB per match; hasil analisisnya ±24 MB. Setelah ingest berhasil, semua file
mentah demo itu dihapus permanen (`.dem`, `.dem.zst`, dan arsip `.rar` setelah semua map-nya dianalisis).
Yang tersisa di `data/parsed/<demo_id>/` cukup untuk semua fitur: review, replay, ghost, rujukan, momen, dan
review AI yang sudah dibuat. Syaratnya ketat: parse dan analisis versi terkini, semua pemain target selesai,
snapshot ada; ingest yang gagal tidak menghapus apa pun. Sebelum menghapus, `meta.json` mencatat asal demo
(`origin`: match FACEIT, arsip HLTV, atau nama file).

- Hapus otomatis bisa dimatikan di kartu Penyimpanan (`data/settings.json`, bagian `storage`), atau per
  run dengan `ingest --keep-raw`.
- `road-to-donk ingest` hanya menghapus demo yang diproses di run itu. Demo lama yang sudah dianalisis
  dihapus lewat tombol di kartu Penyimpanan (ditolak selama ada job ingest/analisis/import).
- Demo yang sudah dianalisis tidak diproses dua kali: unggahan ulangnya ditolak (`already_analyzed`), dan
  import `.rar` melewati map yang sudah dianalisis.
- Perubahan definisi analisis (`ANALYSIS_VERSION`) dibuat ulang dari data tersimpan tanpa file demo
  (`road-to-donk analyze`, atau "Proses semua" di halaman Ingest). Hanya perubahan parse (`PARSE_VERSION`,
  jarang, wajib aditif) yang butuh file demo; match tanpa file tetap dipakai dengan data yang ada dan
  muncul di kartu Penyimpanan beserta asalnya. Demo FACEIT hanya bisa diunduh ulang ±60 hari, demo HLTV
  selamanya.

## Pemakaian (CLI)

Taruh demo di `demos/`. Demo FACEIT boleh tetap `.dem.zst`. Arsip HLTV (`.rar`) taruh langsung
di `demos/` lalu jalankan `import`: tiap map diekstrak ke `demos/pro/` dengan nama event di depan
(`<event>_<map>.dem`, karena nama map di arsip sama antar event) dan arsipnya dipindah ke
`demos/pro/archives/`. Sumber demo dideteksi dari header: server FACEIT atau bukan.

```sh
uv run road-to-donk import                 # ekstrak .rar HLTV di demos/, lalu ingest semua demo baru
uv run road-to-donk ingest                 # proses semua demo baru di demos/ (rekursif)
uv run road-to-donk ingest demos/x.dem.zst # satu demo
uv run road-to-donk ingest --player jkowi  # hanya satu pemain
uv run road-to-donk ingest --force         # proses ulang
uv run road-to-donk ingest --keep-raw      # jangan hapus file demo run ini
uv run road-to-donk analyze                # analisis ulang dari data tersimpan, tanpa file demo
uv run road-to-donk list                   # demo yang sudah diproses
uv run road-to-donk report                 # buat ulang output/ (summary.md, CSV, PNG, konten/)
uv run road-to-donk report --map mirage --weapon rifle --appear crosshair
                                           # report gabungan terfilter -> output/summary_filter.md
uv run road-to-donk report --match latest  # review match terbaru -> output/match/<demo_id>.md
uv run road-to-donk report --match 364b    # review match tertentu (awalan demo_id cukup)
uv run road-to-donk report --match all     # review semua match jkowi
uv run road-to-donk coach                  # review AI coach match terbaru -> output/coach/<demo_id>.md
uv run road-to-donk coach --match 364b     # match tertentu; --force untuk buat ulang (berbayar)
uv run road-to-donk coach --show-input     # lihat JSON yang dikirim ke model, tanpa memanggil API
uv run road-to-donk ghost                  # ghost donk match terbaru -> output/ghost/<demo_id>.md
uv run road-to-donk ghost --match all      # ringkasan ghost donk per map
uv run road-to-donk dashboard              # aplikasi web di terminal (Ctrl+C untuk berhenti)
uv run road-to-donk install-shortcut       # ikon aplikasi di Desktop dan Start Menu (Windows)
```

Alur setelah main lewat CLI (tanpa aplikasi): unduh demo dari match room FACEIT (atau arsip HLTV) ke
`demos/`, lalu

```sh
uv run road-to-donk import && uv run road-to-donk report --match latest
```

Review match berisi metrik match itu vs match-match kamu sebelumnya vs donk, penyebab
kematian (tag), dan daftar kematian urut prioritas dengan perintah `demo_gototick` siap
salin. Urutan match diperkirakan dari versi game dan waktu unduh demo (demo tidak
menyimpan tanggal), jadi unduh demo setiap habis sesi.

## Output

```
output/summary.md          report gabungan: mekanik, penyebab kematian, tren per match
output/*.csv               tabel yang sama dalam CSV
output/konten/*.png        grafik 16:9 untuk video (jarak ke donk, tren, penyebab mati)
output/match/<demo_id>.md  review per match (tidak masuk git)
output/ghost/<demo_id>.md  ghost donk per match (tidak masuk git)
```

`ingest` idempoten: demo yang sudah di-parse dan dianalisis dengan versi yang sama dilewati. Ada dua versi
(`config.py`): `PARSE_VERSION` (butuh file demo) dan `ANALYSIS_VERSION` (dibuat ulang dari Parquet oleh
`analyze`, jadi tetap jalan setelah file demo dihapus).
Pemain dikenali lewat steamid (`src/road_to_donk/config.py`), jadi `donk666` di FACEIT dan
`donk` di turnamen dihitung sebagai pemain yang sama, dengan `source` berbeda.

## Data

```
data/parsed/<demo_id>/     tabel per demo (ticks, kills, damages, shots, economy, bomb, ...) + meta.json
                           pairs_/engagements_/metrics_<pemain>.parquet
                           context_<pemain>.parquet (konteks ghost donk, cache)
data/engagements.parquet   semua engagement, satu baris per engagement
data/metrics.parquet       metrik, baris yang sama dengan engagements (join: engagement_id)
data/deaths.parquet        satu baris per kematian, dengan tag death review
data/matches.parquet       satu baris per (demo, pemain): skor, urutan match
data/faceit/               cache FACEIT API: tanggal/skor match, snapshot Elo, riwayat
data/settings.json         pengaturan lokal: AI (mode, model), penyimpanan (delete_raw)
data/logs/                 launcher.log, server.log (server yang dijalankan ikon)
demos/pro/archives/index.json  isi tiap arsip .rar (map -> nama file), untuk `origin` setelah arsip dihapus
```

`demos/` dan `data/` tidak masuk git. Karena demo dihapus setelah dianalisis, `data/` adalah satu-satunya
salinan hasil analisis dan review AI yang sudah dibayar: cadangkan folder itu.

## Definisi

Engagement, `appear_type`, dan set `engaged` didefinisikan di docstring
`src/road_to_donk/engagement.py`; metrik di `src/road_to_donk/metrics.py`; tag kematian di
`src/road_to_donk/deaths.py` (ambang di `config.py`); konteks dan jarak ghost donk di
`src/road_to_donk/ghost.py`. Perubahan
definisi dicatat di log keputusan `docs/roadmap.md` dan menaikkan `ANALYSIS_VERSION`. Perubahan parse
menaikkan `PARSE_VERSION` dan wajib aditif (kolom/tabel baru saja).

## Test

```sh
uv run pytest                       # Python: pipeline, metrik, API, kontrak data dengan frontend
cd web && npm test && npm run lint  # frontend (vitest, oxlint); `npx tsc -b` untuk cek tipe
```

Mengembangkan tampilan: jalankan `uv run road-to-donk dashboard --no-browser`, lalu `npm run dev` di
`web/` (http://localhost:5173, permintaan `/api` diteruskan ke port 8502). Setelah mengubah API:
`uv run python -m road_to_donk.api.openapi`, lalu `npm run gen:api` di `web/` (test gagal bila lupa).

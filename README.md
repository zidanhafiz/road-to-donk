# road-to-donk

Tool analisis demo CS2 pribadi: membandingkan permainan jkowi (FACEIT) dengan donk dan
memberi review per match. Konteks dan rencana kerja ada di `claude/roadmap.md`.

## Setup

Butuh [uv](https://docs.astral.sh/uv/) dan Python 3.12.

```sh
uv sync
```

## Dashboard

```sh
uv run road-to-donk dashboard
```

Membuka dashboard web lokal di http://localhost:8501 (hanya bisa dibuka dari komputer ini):

- **Match**: daftar match dengan skor, K/D, metrik kunci, dan penyebab mati utama. Klik baris untuk review.
- **Review match**: metrik match vs kamu biasanya vs donk, timeline ronde, kematian bertag dengan
  `demo_gototick` siap salin dan tombol ke radar replay. Bagian **Review AI coach** menampilkan
  review Claude untuk match itu, atau tombol untuk membuatnya (berbayar, lihat AI coach di bawah).
- **Progres**: Elo (bila FACEIT di-sync) dan metrik per match dengan garis donk.
- **Saya vs donk**: benchmark dengan filter map, senjata, dan cara musuh muncul.
- **Radar replay**: replay 2D per ronde (posisi, arah pandang, FOV kamu, tembakan, smoke, kill).
  Pilih salah satu engagement kamu di ronde itu untuk memutar **ghost donk** (lihat di bawah).
- **Ingest demo**: proses demo baru di `demos/`, unggah demo, dan Sync FACEIT, tanpa terminal.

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

`road-to-donk coach` mengirim ringkasan match (angka hasil kode, tanpa nickname pemain lain)
ke Claude dan menulis review: 3 kesalahan terbesar, momen tonton ulang dengan `demo_gototick`,
dan latihan minggu ini. Setiap angka di review dicek otomatis terhadap data match; review yang
tidak lolos diulang sekali, lalu ditandai bila tetap gagal. Model default `claude-sonnet-5-5`
(±$0,03 per match), diatur di `config.py`; `--model claude-haiku-5-5` lebih murah (±$0,003)
tapi reviewnya lebih dangkal. Review disimpan di `data/coach/` per model dan tidak dibuat ulang
tanpa `--force`. Review model non-default ditulis ke `output/coach/<demo_id>.<model>.md`.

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
```

Alur setelah main: unduh demo dari match room FACEIT (atau arsip HLTV) ke `demos/`, lalu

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

`ingest` idempoten: demo yang sudah diproses dengan versi pipeline yang sama dilewati.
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
```

`demos/` dan `data/` tidak masuk git; `data/` bisa dibuat ulang dari demo.

## Definisi

Engagement, `appear_type`, dan set `engaged` didefinisikan di docstring
`src/road_to_donk/engagement.py`; metrik di `src/road_to_donk/metrics.py`; tag kematian di
`src/road_to_donk/deaths.py` (ambang di `config.py`); konteks dan jarak ghost donk di
`src/road_to_donk/ghost.py`. Perubahan
definisi dicatat di log keputusan `claude/roadmap.md` dan menaikkan `PIPELINE_VERSION`.

## Test

```sh
uv run pytest
```

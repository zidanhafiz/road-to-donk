# road-to-donk

Tool analisis demo CS2 pribadi: membandingkan permainan jkowi (FACEIT) dengan donk dan
memberi review per match. Konteks dan rencana kerja ada di `claude/roadmap.md`.

## Setup

Butuh [uv](https://docs.astral.sh/uv/) dan Python 3.12.

```sh
uv sync
```

## Pemakaian

Taruh demo di `demos/`. Demo FACEIT boleh tetap `.dem.zst`; demo turnamen (HLTV) taruh di
`demos/pro/` supaya rapi (sumber demo dideteksi dari header: server FACEIT atau bukan).

```sh
uv run road-to-donk ingest                 # proses semua demo baru di demos/ (rekursif)
uv run road-to-donk ingest demos/x.dem.zst # satu demo
uv run road-to-donk ingest --player jkowi  # hanya satu pemain
uv run road-to-donk ingest --force         # proses ulang
uv run road-to-donk list                   # demo yang sudah diproses
uv run road-to-donk report                 # buat ulang output/ (summary.md, CSV, PNG)
```

`ingest` idempoten: demo yang sudah diproses dengan versi pipeline yang sama dilewati.
Pemain dikenali lewat steamid (`src/road_to_donk/config.py`), jadi `donk666` di FACEIT dan
`donk` di turnamen dihitung sebagai pemain yang sama, dengan `source` berbeda.

## Data

```
data/parsed/<demo_id>/     tabel per demo (ticks, kills, damages, shots, ...) + meta.json
                           pairs_/engagements_/metrics_<pemain>.parquet
data/engagements.parquet   semua engagement, satu baris per engagement
data/metrics.parquet       metrik, baris yang sama dengan engagements (join: engagement_id)
```

`demos/` dan `data/` tidak masuk git; `data/` bisa dibuat ulang dari demo.

## Definisi

Engagement, `appear_type`, dan set `engaged` didefinisikan di docstring
`src/road_to_donk/engagement.py`; metrik di `src/road_to_donk/metrics.py`. Perubahan
definisi dicatat di log keputusan `claude/roadmap.md` dan menaikkan `PIPELINE_VERSION`.

## Test

```sh
uv run pytest
```

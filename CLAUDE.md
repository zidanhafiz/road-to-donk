# road-to-donk

Tool analisis demo CS2 pribadi untuk Zidan (FACEIT `jkowi`): membandingkan permainannya dengan donk (`donk666`) dan memberi review per match. Bagian dari challenge konten FACEIT level 3 → 10.

## Baca dulu
- `claude/roadmap.md`: konteks, phase, rencana kerja, dan log keputusan. **Sumber utama untuk tahu apa yang sedang dikerjakan.**
- `claude/research-brief.md`: riset sumber data, biaya, risiko visibility, dan hasil spike.

## Stack
Python 3.12 + uv, awpy 3.7 (parser demo, ray-cast visibility), Polars, matplotlib. Data hasil parse disimpan sebagai Parquet di `data/`.

## Aturan
- Jangan commit demo (`demos/`, `*.dem*`) atau `data/`. Keduanya sudah di `.gitignore`.
- "Musuh terlihat" = ray-cast + FOV, bukan flag spotted.
- Fitur konteks hanya boleh memakai info yang diketahui pemain saat itu.
- Kerjakan bertahap, tunjukkan hasil tiap langkah, commit kecil per tugas.
- Perubahan definisi metrik atau engagement dicatat di log keputusan `claude/roadmap.md`.

# Rencana UI polish: tampilan dan UX aplikasi web

_Disusun 15 Des 2026. Referensi: tangkapan layar Leetify (Matches, Match overview, Match details/Aim, Aim, General, Focus Areas) yang dikirim Zidan._

## 1. Kondisi awal

Aplikasi web (Phase 6) sudah lengkap secara fungsi, tapi tampilannya masih "admin panel":
- Tema terang abu-abu, nav berupa tab teks di atas, tanpa ikon.
- Semua halaman berupa judul + tabel polos. Angka dibandingkan dengan donk, tapi perbandingannya harus dibaca manual (tidak ada warna/arah lebih baik-lebih buruk di tabel).
- Tiap halaman punya salinan CSS sendiri untuk tabel, kartu, tombol, notice, KPI (4–5 salinan yang mulai berbeda).
- Map hanya teks (`nuke`), padahal API sudah punya gambar radar per map.
- Loading hanya teks "Loading…", empty state hanya satu link.

## 2. Analisis Leetify

| Pola Leetify | Kenapa berhasil | Dipakai? |
|---|---|---|
| Tema gelap (latar ±#1c1b22, kartu sedikit lebih terang), satu warna aksen | Angka berwarna (hijau/merah) menonjol, cocok dengan dunia game, enak untuk sesi malam dan konten | **Ya** |
| Sidebar kiri dengan ikon, dikelompokkan, item aktif diberi pill berwarna | Navigasi selalu terlihat, ikon mempercepat scanning | **Ya** |
| Tabel match: ikon map + nama, skor diwarnai hasil, sel berisi bar (Aim/Utility), baris tinggi, garis pemisah tipis | Satu baris = satu match bisa dibaca sekilas | **Ya** |
| Angka diwarnai lebih baik/buruk + bintang untuk yang terbaik | Perbandingan langsung terlihat tanpa membaca angka pembanding | **Ya**, dibandingkan dengan donk FACEIT |
| Hero match: gambar map diblur, "VICTORY 13:8" besar, chip map, info tanggal | Halaman match punya identitas; hasil terbaca pertama kali | **Ya**, latar dari gambar radar |
| Tab dalam halaman match (Overview, Match details, …) dengan garis bawah aksen | Halaman panjang dipecah | **Sebagian**: navigasi seksi sticky (anchor), bukan tab, karena review dibaca berurutan setelah main |
| Tile statistik: nilai besar + panah naik/turun berwarna + "Previous period" di bawah | Arah perubahan terbaca tanpa menghitung | **Ya**: "vs donk" menggantikan "previous period" |
| Segmented control (Overall / T side / CT side) berwarna aksen | Filter cepat, satu klik | **Ya**, untuk pilihan metrik di Progress |
| Baris filter berlabel di atas halaman | Filter terkumpul di satu tempat | **Ya** (Me vs donk, Replay) |
| Grafik area dengan garis rata-rata, isi di atas/bawah berbeda warna | Tren dan posisi terhadap acuan terbaca sekaligus | **Ya**: garis + area tipis, acuan donk putus-putus |
| Label kualitatif (Poor, Subpar, Good) + lingkaran rating | Angka mentah diterjemahkan | **Tidak**: butuh ambang definisi baru; aturan proyek: angka dari kode yang bisa dicek. Pakai selisih vs donk saja |
| Focus Areas: "My rating vs Goal" + materi latihan | Mengubah data jadi tindakan | **Nanti** (cocok dengan Phase 7 Game Review); di sini cukup tile gap vs donk |
| Banner promo, GET PRO, search player, notifikasi, avatar, badge rank | Kebutuhan SaaS | **Tidak** (tool satu orang) |

## 3. Keputusan desain

**Identitas.** Tetap "Road to donk", bukan tiruan Leetify: aksen **emas** (`#f2b134`, "level 10"), bukan pink. Warna grup tidak berubah (jkowi biru `#257de0`, donk FACEIT oranye `#f47230`, donk turnamen hijau `#00b894`) supaya sama dengan grafik matplotlib dan tampilan OBS. Ketiganya lolos validator palet (dataviz skill) di permukaan gelap `#1d1c24`: CVD ΔE 12,6, normal ΔE 28,1, kontras ≥ 3:1. Aksen emas tidak pernah dipakai di grafik.

**Token warna (gelap saja).**
| Token | Nilai | Pakai |
|---|---|---|
| `--bg` | `#131218` | latar halaman |
| `--surface` | `#1d1c24` | kartu, tabel |
| `--surface-2` | `#25242e` | header tabel, hover, input |
| `--surface-3` | `#302f3b` | hover input, track bar |
| `--line` | `rgba(255,255,255,.07)` | garis pemisah |
| `--ink` / `--ink-2` / `--ink-3` | `#f1f0f5` / `#a3a1b1` / `#6e6c7c` | teks |
| `--accent` | `#f2b134` | tombol utama, nav aktif, fokus |
| `--c-good` / `--c-critical` | `#3ccf6a` / `#ff5d5d` | lebih baik / lebih buruk dari donk, menang / kalah. Selalu disertai teks atau ikon panah |

**Huruf.** Inter (variable, self-hosted lewat `@fontsource-variable/inter`) untuk teks dan angka tabular; Rajdhani (`@fontsource/rajdhani`) untuk angka besar dan judul hero, memberi rasa HUD game. Self-hosted: aplikasi lokal tetap tanpa request ke luar.

**Ikon.** `lucide-react` (MIT, tree-shaken).

**Gambar map.** Radar dari `/api/maps/{map}/radar.png` sebagai thumbnail bulat di tabel dan latar blur di hero match. Dipasang sebagai CSS `background-image` (bukan `<img>`): dekoratif, dan test markup memastikan tidak ada `<img>` dari input.

**Komponen bersama (`web/src/ui/`).** `PageHeader`, `Card`, `StatTile` (nilai + panah + pembanding), `Segmented`, `SelectField`, `Notice` (info/warning/error/success, ikon + teks), `ResultBadge`, `MapBadge`, `Meter` (bar di dalam sel), `DeltaText`, `Loading` (skeleton), `EmptyState`. CSS tabel, tombol, caption jadi satu modul (`ui.module.css`), menggantikan salinan per halaman.

**Per halaman.**
- **Shell:** sidebar kiri (Review: Match, Review match, Radar replay; Berkembang: Progres, Saya vs donk; Data: Ingest demo), logo, pemilih bahasa di bawah. Di layar < 900 px sidebar jadi bar atas.
- **Match:** header + 4 tile (TTD dan tembakan pertama dengan panah vs donk). Tabel: thumbnail map, skor diwarnai hasil, badge W/L, kolom crosshair/TTD/akurat diwarnai lebih baik/buruk dari donk FACEIT, duel menang sebagai meter, penyebab kematian sebagai chip.
- **Review match:** hero (latar radar blur, "MENANG 13-8", chip map, tanggal, link FACEIT, pemilih match), nav seksi sticky, tile, tabel mekanik dengan baris donk sebagai pembanding berwarna, strip ronde dengan warna sisi CT/T, kartu kematian dengan chip tag.
- **Progres / Saya vs donk:** kartu gelap, segmented control, baris filter, grafik tema gelap (grid redup, tooltip gelap, area tipis di bawah garis).
- **Radar replay:** kontrol dengan ikon (play/pause, ±5 s), baris pemilih gaya filter bar.
- **Ingest:** kartu dengan ikon, dropzone untuk upload, pill status dengan ikon.
- **OBS:** tidak diubah secara visual; tetap memakai token grup dan font. ChartBox OBS tetap jalan karena tema grafik sudah gelap.

## 4. Langkah kerja (commit kecil per langkah)

1. Fondasi: dependensi (lucide, font), token gelap, CSS global, komponen `ui/`, tema grafik gelap, shell sidebar.
2. Halaman Match.
3. Halaman Review match.
4. Progres dan Saya vs donk.
5. Radar replay dan Ingest.
6. Cek: `npm test`, `npm run lint`, `npm run build`, tangkapan layar tiap halaman, tampilan OBS tidak berubah.

Kriteria selesai: semua halaman memakai komponen bersama, test dan build lulus, teks UI baru ada di EN dan ID, tidak ada warna sebagai satu-satunya penanda (selalu teks/ikon/panah).

## 5. Hasil (15 Des 2026)

Langkah 1–6 selesai, satu commit per langkah (`UI polish 1` … `5`, lalu dokumen ini).
- Semua halaman (Match, Review match, Radar replay, Progres, Saya vs donk, Ingest demo) memakai `web/src/ui/` dan token gelap. Salinan CSS tabel/kartu/tombol/notice per halaman dihapus.
- Match: tile dengan panah vs donk, rekor M/K, thumbnail radar per map, skor diwarnai hasil, meter untuk duel menang dan tembakan pertama akurat, sel crosshair/TTD/akurat diwarnai vs donk FACEIT dengan tooltip nilai donk.
- Review match: hero dengan radar map sebagai latar, navigasi seksi, tile vs donk di map ini, baris "Match ini" di tabel mekanik diwarnai vs donk, strip ronde dengan sisi CT/T dan jeda pergantian sisi, kartu kematian dengan chip tag.
- Progres: kontrol segmented, tile "match terakhir vs donk", area tipis di bawah garis. Elo pindah ke bawah karena FACEIT API masih ditunda.
- Radar replay: toolbar dengan ikon, pemilih gaya filter bar, opsi ghost berbentuk pill.
- Ingest: kartu berikon, drop zone (seluruh area adalah input file), pill status berikon.
- Cek: 117 test lulus, `tsc -b` dan `oxlint` bersih, `npm run build` jalan, tangkapan layar tiap halaman dalam EN dan ID. Tampilan OBS tetap jalan; perubahan yang terlihat di OBS hanya font (Inter) dan tema grafik yang sudah gelap.
- Bundle: setiap halaman dan tampilan OBS dimuat sebagai chunk terpisah (lazy route di `App.tsx`, Suspense di `Layout`). Bundle awal turun dari ±507 kB (gzip 159 kB, kena peringatan Vite > 500 kB) ke ±402 kB (gzip 129 kB); chunk terbesar kini Recharts (±396 kB), yang sudah lazy sejak 6.2.

# Phase 9: Review match dengan tab, statistik mekanik lengkap, dan satu review AI yang ringkas

_Disusun 17 Des 2026 dari permintaan Zidan. Rencana kerja untuk Claude Code. Keputusan ringkasnya ada di log keputusan `docs/roadmap.md`; dokumen ini berisi alasan, desain, definisi statistik, dan tahapan._

## 1. Tujuan

Halaman Review match sekarang satu halaman panjang: KPI, AI coach, AI Game Review, Mekanik, Ronde, Penyebab kematian, Kematian. Tiga masalah:

1. **Dua review AI berbayar yang tumpang tindih.** AI coach (3 kesalahan, momen, latihan) dan AI Game Review (ronde kunci, pola, fokus) sama-sama menulis "apa yang salah dan apa yang dilatih". Bersama ±$0,09 per match (Sonnet 5.5) dan ±7.000 karakter teks: terlalu panjang untuk dibaca habis main.
2. **Mekanik terlalu tipis.** Satu tabel tujuh kolom (duel, crosshair, TTD, TTS, counter-strafe, tepi layar, menang duel). Tidak ada statistik umum (ADR, KAST), utility, trade, atau clutch.
3. **Satu halaman panjang.** Tiap bagian butuh tempatnya sendiri: tab bar, bukan daftar section.

## 2. Keputusan (Zidan, 17 Des 2026)

| Pertanyaan | Jawaban | Akibat |
|---|---|---|
| Dua review AI? | **Digabung jadi satu** review ringkas. "Jelaskan ronde ini" tetap tombol terpisah per ronde, ikut diringkas | Satu panggilan per match ±$0,03 (Sonnet). AI coach lama (`coach.py`) tidak lagi tampil di UI (9.5) |
| Baris tabel mekanik? | **Kamu vs rujukan**: match ini, match lain kamu, donk FACEIT di map ini, donk FACEIT semua map, donk pro | Tidak perlu analisis ray-cast untuk 8 pemain lain. Tabel kecil, fokus ke perbandingan dengan donk |
| Model default review AI? | **Sonnet 5.5** (bisa diganti ke Haiku 5.5 di pengaturan AI) | Sesuai log keputusan Phase 4: Sonnet menulis review yang lebih jujur |

Gambar rujukan: tab "Match Details" Leetify (General, Aim, Utility, Trades, Clutches; satu tabel per tab).

## 3. Kondisi awal (diukur 17 Des 2026)

| Ukuran | Nilai |
|---|---|
| Demo | 68: 17 FACEIT jkowi, 12 FACEIT donk, 39 pro donk |
| AI coach (`data/coach/`, Sonnet) | input ±5.700–7.200 token, output ±1.500–2.700 token, teks ±3.500–4.100 karakter |
| AI Game Review (`data/ai_review/*/summary`, Sonnet) | input ±8.900–22.500 token (semua ronde dan semua momen), output ±1.300–1.700 token, teks ±2.800–3.300 karakter |
| Engagement ray-cast | hanya untuk pemain target demo (`meta.targets`: jkowi di FACEIT-nya, donk di demo donk) |
| Tabel parse yang dipakai statistik baru | `kills` (`is_trade`, `victim_traded`, `traded_death_tick`, `assist_flash`, `headshot`), `damages` (`hitgroup`, `health_pre/post`, senjata `hegrenade`/`inferno`), `shots` (setiap peluru), `blinds` (`duration` detik), `smokes`, `ticks` (setiap tick: `util_*`, `health`), `rounds`, `economy` |

Semua statistik baru dihitung dari Parquet yang sudah ada: **tidak ada perubahan parse**, tidak butuh file demo.

## 4. Desain

### 4.1 Tab

Tab bar di bawah hero menggantikan navigasi anchor. Tab aktif ada di URL (`/match/<demo>?player=&tab=mechanics&view=aim`), jadi link bisa dibagikan dan tombol Back bekerja.

| Tab | Isi |
|---|---|
| Ringkasan (default) | KPI tiles, strip ronde, tile death summary |
| Review AI | review AI gabungan (4.3) dan "Jelaskan ronde ini" |
| Mekanik | sub-tab General, Aim, Utility, Trades, Clutches (4.2) |
| Kematian | tabel penyebab kematian dan daftar kematian (label, rujukan pro, link replay) |

- Komponen bersama `Tabs` di `web/src/ui/` (pola WAI-ARIA tabs: `role="tablist"`, panah kiri/kanan, Home/End; hanya panel aktif yang dirender). Komponen ini sedang ditambahkan oleh pekerjaan halaman Growth (Progress + Vs donk jadi satu halaman bertab, belum di-commit per 17 Des 2026); 9.1 memakainya, tidak membuat yang kedua. Dipakai untuk tab utama dan sub-tab Mekanik.
- Hanya panel aktif yang dirender. Rujukan pro (`useReferences`) baru diambil saat tab Kematian dibuka.
- Link `#death-N` dari tile death summary pindah ke tab Kematian lalu scroll ke kartunya.

### 4.2 Statistik mekanik per tab

Satu modul baca baru, `match_stats.py`. Per demo per pemain ia menghitung **penghitung mentah** (jumlah ronde, kill, damage, peluru, peluru kena, dan seterusnya), bukan rasio. Baris kelompok (match lain kamu, donk FACEIT, donk pro) = jumlah penghitung semua demo kelompok itu, lalu rasionya dihitung sekali. Sama dengan baris mekanik sekarang ("gabungan semua engagement, bukan rata-rata per match").

Cache per demo: `data/parsed/<demo_id>/stats_<player>.json` dengan `STATS_VERSION` sendiri (pola cache `moments`), dibuat saat pertama dibaca. Tidak menaikkan `ANALYSIS_VERSION`, jadi ray-cast tidak diulang.

Baris tabel: Match ini · Kamu, match lain · donk FACEIT di map ini · donk FACEIT semua map · donk pro (abu-abu). Sel "Match ini" diwarnai terhadap donk FACEIT di map ini, atau semua map bila sampel map terlalu kecil (aturan yang sama dengan tabel sekarang). Statistik dengan sampel kecil (clutch, opening) ditulis sebagai `menang/coba` dan tidak diwarnai di bawah `STATS_MIN_N`. Setiap judul kolom punya tooltip definisi (en/id).

Definisi (✱ = dari engagement ray-cast; hanya ada untuk jkowi dan donk, yang memang satu-satunya baris tabel):

**General**

| Kolom | Definisi | Sumber |
|---|---|---|
| Kill/ronde, Death/ronde | kill musuh / ronde dimainkan (team kill tidak dihitung) | `kills`, `rounds` |
| ADR | damage ke musuh per ronde, dipotong sisa HP (`health_pre − health_post`) | `damages` |
| KAST % | % ronde dengan kill, assist, selamat, atau kematian yang di-trade | `kills` |
| HS kill % | % kill dengan headshot | `kills` |
| Ronde multi-kill % | % ronde dengan ≥ 2 kill | `kills` |
| Opening duel | kill/death pertama di ronde yang melibatkan pemain: `menang/total` dan % | `kills` |
| Selamat % | % ronde pemain masih hidup di akhir ronde | `kills`, `rounds` |

**Aim**

| Kolom | Definisi | Sumber |
|---|---|---|
| Crosshair placement ✱ | median crosshair error saat musuh pertama terlihat (yang sudah ada) | `metrics_*` |
| Time to damage ✱ | median TTD (yang sudah ada; perkiraan sisi server, bukan reaction time) | `metrics_*` |
| Counter-strafe ✱ | % tembakan pertama engagement di kecepatan akurat (yang sudah ada) | `metrics_*` |
| Menang duel ✱ | % engagement yang dimenangkan (yang sudah ada) | `engagements_*` |
| Akurasi (semua) | peluru kena musuh / peluru ditembakkan (senjata api; shotgun dihitung per tembakan) | `shots`, `damages` |
| Akurasi peluru pertama | akurasi tembakan yang tidak didahului tembakan sendiri dalam `SPRAY_GAP_MS` | `shots`, `damages` |
| Akurasi spray | akurasi tembakan berikutnya dalam satu spray | `shots`, `damages` |
| Akurasi kepala | % peluru kena yang mengenai kepala | `damages` |
| HS kill % | % kill dengan headshot | `kills` |

Peluru "kena" = ada `damages` dari pemain itu ke musuh di tick yang sama (atau tick berikutnya) dengan senjata yang sama. Ini perkiraan; diuji di 9.2 dengan membandingkan jumlah hit cocok vs jumlah baris `damages` senjata api per demo (selisih harus kecil dan dicatat).

**Utility**

| Kolom | Definisi | Sumber |
|---|---|---|
| Flash/ronde | flash dilempar per ronde (stok `util_flash` turun saat hidup) | `ticks` |
| Musuh di-flash/flash | musuh buta ≥ `FLASH_MIN_BLIND_S` per flash | `blinds` |
| Durasi buta musuh/flash | total detik buta musuh per flash | `blinds` |
| Rekan di-flash/flash | rekan buta ≥ `FLASH_MIN_BLIND_S` per flash | `blinds` |
| Flash assist/ronde | kill rekan dengan `assist_flash` dari pemain | `kills` |
| Damage utility/ronde | damage HE dan api ke musuh per ronde | `damages` |
| Smoke/ronde | smoke dilempar per ronde | `smokes` |
| Utility tak terpakai saat mati | rata-rata jumlah granat di tangan saat mati | `ticks` |

**Trades**

| Kolom | Definisi | Sumber |
|---|---|---|
| Trade kill/ronde | kill yang membalas kematian rekan (`is_trade`) | `kills` |
| Waktu trade | median ms dari kematian rekan sampai trade kill (`tick − traded_death_tick`) | `kills` |
| Kematian di-trade % | % kematian pemain yang dibalas rekan (`victim_traded`) | `kills` |
| Kesempatan trade ✱ | rekan dibunuh musuh X, lalu pemain melihat X (ray-cast) dalam `TRADE_SECONDS`: `berhasil/kesempatan` | `kills`, `pairs_*` |

**Clutches**

| Kolom | Definisi | Sumber |
|---|---|---|
| Clutch | ronde saat pemain jadi satu-satunya yang hidup di timnya dan musuh masih hidup: `menang/coba` dan % | `kills`, `rounds` |
| 1v1, 1v2, 1v3+ | `menang/coba` per jumlah musuh saat clutch dimulai | `kills`, `rounds` |
| Kill saat clutch/clutch | kill sejak clutch dimulai | `kills` |
| Selamat setelah clutch kalah % | ronde clutch yang kalah tapi pemain hidup (save) | `kills`, `rounds` |

Pemain yang hidup dihitung dari roster ronde (`economy`) dikurangi kematian (`kills`). Konstanta baru (`SPRAY_GAP_MS`, `FLASH_MIN_BLIND_S`, `STATS_MIN_N`; jendela trade memakai `TRADE_SECONDS` yang sudah ada) masuk `config.py`.

Statistik ini juga masuk input review AI (4.3) dalam bentuk ringkas: baris "Match ini" dan donk FACEIT.

Di luar cakupan: rating gabungan ala HLTV/Leetify (rumusnya tidak terbuka; angka buatan sendiri akan menyesatkan), tabel 10 pemain.

### 4.3 Satu review AI yang ringkas

Menggantikan AI coach dan ringkasan AI Game Review dengan satu jenis hasil baru di `review_ai.py` (kind `match`, skema baru, `AI_INPUT_VERSION` 3, `AI_PROMPT_VERSION` 2). Aturan yang ada tetap: angka harus ada di input (`check_*`), hindsight terpisah, bayar hanya setelah konfirmasi biaya di UI, cache per bahasa, retry sekali.

**Input (target ≤ ±8.000 token, sekarang 9–22 ribu + 6–7 ribu):**

- header match, death summary, jumlah label (sudah ada);
- mekanik dan tag kematian dari AI coach (baris match ini, match lain, donk), ditambah statistik 4.2 versi ringkas;
- ronde: **hanya** ronde dengan momen berlabel blunder/mistake/great, atau perubahan peluang menang besar; tiap ronde hanya teks momen berlabel itu, tanpa baris kartu ronde lain;
- rujukan pro hanya untuk kematian berlabel mistake/blunder;
- daftar kematian untuk tautan tonton ulang (round, waktu, tick, tag).

**Output (target ±1.000 karakter, sekarang ±7.000):**

| Field | Isi | Batas (dicek, ditolak bila lewat) |
|---|---|---|
| `verdict` | inti match dalam 1–2 kalimat | ≤ 280 karakter |
| `points` | tepat 3 poin: `kind` (`fix`/`keep`), `title`, `detail` dengan angka dari input, `rounds` | title ≤ 60, detail ≤ 220 karakter |
| `drills` | 1–2 latihan: `name`, `how`, `for_point` | how ≤ 160 karakter |
| `rewatch` | 2–3 kematian: ronde, tick, `look_for` | look_for ≤ 100 karakter |
| `hindsight` | 0–2 baris dari bagian hindsight saja | ≤ 160 karakter per baris |

Batas karakter dicek kode seperti aturan angka: lewat batas = masalah, retry sekali dengan daftar masalahnya.

"Jelaskan ronde ini" ikut diringkas: `summary` ≤ 2 kalimat, satu catatan ≤ 1 kalimat per momen penting, `takeaway` 1 kalimat.

**Pengaturan AI.** Mode yang ada tetap dan sekarang juga berlaku untuk review gabungan: `off` (default, $0) = hanya petunjuk; `match_summary` = tombol review; `round_on_demand` = juga "Jelaskan ronde ini". Model default Sonnet 5.5. Perkiraan biaya ditampilkan sebelum konfirmasi, seperti sekarang.

**Hasil lama.** Review AI coach (`data/coach/`) dan ringkasan lama (`data/ai_review/*/summary.*.v2.json`) tetap di disk, tidak dihapus. UI hanya menampilkan review gabungan; match yang belum punya review gabungan menunjukkan tombol buat review. CLI `coach` tetap jalan sampai diputuskan di 9.5.

**Biaya diukur, bukan ditebak.** Di 9.4 satu panggilan berbayar per bahasa untuk satu match (±$0,03–0,06 total, dengan izin Zidan) untuk mengukur token sebenarnya dan memperbarui `AI_EST_OUTPUT_TOKENS`.

## 5. Tahapan

| Langkah | Isi | Selesai bila |
|---|---|---|
| 9.0 | Dokumen ini, tautan dari roadmap dan `CLAUDE.md` | di-commit |
| 9.1 | Halaman Review match (komponen `Tabs` dari pekerjaan Growth) jadi tab (URL `tab`/`view`), panel malas, link `#death-N` | semua bagian lama ada di tab-nya, test frontend lolos, dicek di browser |
| 9.2 | `match_stats.py`: penghitung per demo per pemain, cache, baris kelompok; cek hit-matching; API `GET /api/matches/<demo>/stats` + tipe OpenAPI | test unit dengan demo kecil buatan, angka satu match dicek manual vs scoreboard FACEIT (K/D/A, ADR, HS%) |
| 9.3 | Sub-tab Mekanik: 5 tabel, warna vs donk, tooltip definisi en/id | dicek di browser untuk 1 match jkowi |
| 9.4 | Review AI gabungan: input ringkas, skema dan cek panjang, UI tab Review AI, "Jelaskan ronde ini" diringkas; 1 panggilan ukur | test lolos (tanpa API), token dan biaya terukur dicatat |
| 9.5 | Bersih-bersih: bagian AI coach dihapus dari UI, nasib CLI `coach` diputuskan, log keputusan, `CLAUDE.md`, roadmap | dokumen sesuai kode |

Setiap langkah commit kecil dan hasilnya ditunjukkan sebelum lanjut.

## 6. Risiko

- **Hit-matching peluru ke damage** bisa meleset (penetrasi, beberapa korban satu peluru, peluru kena tick berikutnya). Diuji per demo; bila selisih besar, kolom akurasi ditandai "perkiraan" atau ditunda.
- **Sampel donk FACEIT kecil** (12 demo; per map lebih kecil lagi). Baris donk per map hanya dipakai untuk warna bila jumlah ronde ≥ ambang; selain itu warna memakai donk semua map.
- **Review terlalu pendek kehilangan isi.** Batas karakter bisa dilonggarkan setelah Zidan membaca 2–3 review; batasnya konstanta, bukan angka di prompt saja.

## 7. Hasil

**9.1 (17 Des 2026).** Tab Ringkasan (KPI, harga kematian, strip ronde), Review AI, Mekanik, Kematian (`web/src/match/tabs.ts`, URL `?tab=`, ganti tab memakai `replace` seperti halaman Growth). Tile kematian termahal di Ringkasan menuju `?tab=deaths#death-N` dan kartu itu di-scroll ke layar. Rujukan pro baru diambil saat tab Kematian dibuka. Ganti match di pemilih tetap di tab yang sama. Bug kecil komponen `Tabs` bersama ikut diperbaiki (scrollbar vertikal di tab bar). Dicek di browser (Edge headless).

**9.5 (17 Des 2026).** Bagian AI coach dihapus dari frontend (`CoachSection.tsx`, hook `useCoach`/`useCoachMutation`, helper `coachError`/`localizeCost`/`deathNumber`/`paragraphs`, teks `coach.*`). Backend AI coach **tetap**: `coach.py`, CLI `road-to-donk coach`, dan `GET/POST /api/matches/<demo>/coach` (review lama di `data/coach/` tetap bisa dibaca dan dibandingkan lewat CLI). Bisa dihapus penuh nanti bila Zidan setuju. Ringkasan AI lama (`data/ai_review/*/summary.*.v2.json`) tetap di disk tapi tidak tampil (cache review gabungan bernama `v3`).

**9.4 (17 Des 2026).** `review_ai` kind `match` = review gabungan (`MatchReview`: verdict, 3 poin fix/keep, 1–2 latihan, 2–3 kematian tonton ulang dengan link replay dan `demo_gototick`, 0–2 hindsight). Batas panjang `config.AI_MAX_CHARS` dicek kode dan disebut di prompt; "Jelaskan ronde ini" ikut diringkas (2 kalimat, catatan 1 kalimat). `AI_INPUT_VERSION` 3, `AI_PROMPT_VERSION` 2. Input match: statistik 9.2 (match ini, biasanya, donk), tag kematian, daftar kematian, hanya ronde dengan momen great/mistake/blunder (tanpa kartu ronde), rujukan pro hanya untuk kematian mistake/blunder. Ukuran input nyata 6 match jkowi: 7.100–19.500 karakter, perkiraan 4.200–8.100 token, ±$0,029–0,037 per review di Sonnet 5.5 (sebelumnya dua panggilan ±$0,09). `max_tokens` tetap 16.000 (batas atas termasuk thinking; biaya dihitung dari token yang dipakai). Tab Review AI: satu kartu.

**Pengukuran berbayar (17 Des 2026, izin Zidan).** Satu review `0ac8e2e3` (en, Sonnet 5.5): lolos cek di percobaan pertama, 11 dtk, input 12.230 token (3.067 tulis cache), output 792 token, **$0,034** (perkiraan $0,037; dua review lama ±$0,09). Teks 1.430 karakter. Perkiraan dikalibrasi: `AI_CHARS_PER_TOKEN` 3,2 → 2,1 (8 hasil AI tersimpan: 2,0–2,5 karakter per token) dan output review 2.000 → 1.000 token. Review itu menulis nama tag mentah ("seen_from_edge"): prompt kini meminta kata biasa dan cek kode menolak kunci snake_case di teks (`AI_PROMPT_VERSION` 3, jadi review pertama ini tampil sebagai versi lama). Ronde di poin kini diurutkan di UI.

**Review Indonesia (17 Des 2026, izin Zidan).** Review `0ac8e2e3` (id): jawaban pertama ditolak karena satu teks "tonton ulang" 101 karakter (batas 100), retry lolos; total **$0,067** (dua panggilan). Bahasa Indonesia butuh lebih banyak huruf, jadi batasnya kini 15% lebih panjang (`config.AI_LANG_LENGTH`, `review_ai.max_chars`): mis. verdict 322, look_for 115, title 69. Batas Indonesia disebut di prompt bahasa (`LANGUAGE["id"]`) dan dicek kode; bahasa Inggris tidak berubah. `AI_PROMPT_VERSION` tidak dinaikkan (batas hanya dilonggarkan), jadi review yang sudah ada tetap terkini.

**9.3 (17 Des 2026).** Tab Mekanik: sub-tab Umum, Aim, Utility, Trade, Clutch (`?view=`), satu tabel per sub-tab (`web/src/match/MechanicsTabs.tsx`), baris match ini, match lain, donk FACEIT di map ini, donk FACEIT, donk pro; di bawah nama baris jumlah match dan ronde. Hanya "Match ini" yang diwarnai, terhadap baris donk dari API (`compare_row`, baris itu diberi garis oranye). Tooltip definisi di setiap judul kolom (en/id; id kolom bertipe dari locale, jadi kolom tanpa terjemahan tidak bisa di-build). Sampel kecil tidak diwarnai di bawah `STATS_MIN_N` (5): menang/coba, kill per clutch (per clutch), dan kolom per flash (per flash; API kini juga mengirim jumlah `flashes`). Tabel mekanik lama dihapus (kolomnya pindah ke Aim; HS kill % hanya di Umum). Dicek di browser (en dan id).

**9.2 (17 Des 2026).** `match_stats.py` (`count_tables` murni atas tabel, cache `stats_<player>.json`, `STATS_VERSION` 1), `GET /api/matches/<demo>/stats`, tipe OpenAPI. Konstanta baru di `config.py`: `SPRAY_GAP_MS` 400, `FLASH_MIN_BLIND_S` 1,0, `STATS_MIN_N` 5, `STATS_MIN_MAP_ROUNDS` 100.

- Hit-matching: nama senjata di `shots` berawalan `weapon_` (di `damages` tidak), dibuang dulu. Setelah itu 99–100% event damage senjata api cocok dengan tembakan di tick yang sama (4 demo, FACEIT dan pro); toleransi 0–2 tick hasilnya sama.
- Granat dari stok `util_*` di `ticks`: 101 smoke dilempar vs 92 detonasi di tabel `smokes` (demo `0ac8e2e3`); selisihnya granat dijatuhkan. Smoke memakai tabel `smokes`, flash/HE/molotov memakai stok (perkiraan).
- Waktu: 0,1 dtk per demo; tabel lengkap satu match (68 demo, cache kosong) 7,7 dtk, dari cache 0,5 dtk.
- Kill, death, dan jumlah ronde "Match ini" sama persis dengan daftar match untuk 17 match jkowi dan 51 match donk (`tests/test_api_data.py::test_every_match_stats`). Unit test: satu match buatan 3 ronde, semua penghitung dihitung tangan (`tests/test_match_stats.py`).
- Angka masuk akal dibanding Leetify: akurasi semua jkowi (match lain) 24,9%, akurasi kepala 13,1% (screenshot Leetify Zidan: 26% dan 13% untuk satu match). Match di screenshot (Dust 2, kalah 14:16, 13 Des) tidak ada di data, jadi belum dibandingkan per match.
- Clutch didominasi 1v3+: donk pro 49 percobaan, 36 di antaranya 1v3+ (menang 1); 1v1 4/7. UI harus menampilkan 1v1/1v2/1v3+, bukan hanya persen gabungan.
- Belum: cek manual K/D/A, ADR, HS% satu match vs scoreboard FACEIT oleh Zidan.


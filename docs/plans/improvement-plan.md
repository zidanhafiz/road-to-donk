# Phase 7: Game Review (replay 2D ala chess.com) dan death summary

_Disusun 15 Des 2026, direvisi di hari yang sama setelah diskusi dengan Zidan. Dokumen kerja untuk Claude Code, lanjutan `docs/roadmap.md`. UI dibangun di atas radar replay React Phase 6.3 (`docs/plans/migration-plan.md`). Prinsip di roadmap bagian 1 tetap berlaku._

_Revisi ini menggantikan versi awal (track A/B/C). Klip video, anotasi in-game, overlay di CS2, dan coach GSI **tidak dikerjakan untuk sekarang** (lihat bagian 9). Item versi awal yang tetap ada dipetakan ulang ke ID G di bagian 6._

_Revisi kedua (15 Des 2026), setelah rencana dicek terhadap kode dan data: Phase 6.4 sudah selesai (bagian 4); G2 dibangun dari tabel event, tidak butuh G1, dan mendapat bucket waktu serta pengecekan FACEIT vs pro (G2); urutan prioritas label G3 ditetapkan; kandidat G5 disaring seperti titik keputusan; G9 dikirim dalam dua tahap; urutan kerja di bagian 7 diubah._

## 1. Tujuan

Zidan me-replay match-nya seperti **Game Review di chess.com**:

- Setiap ronde, menang atau kalah, punya **review**: grafik peluang menang ("eval bar"), daftar momen penting berlabel (great … blunder), dan teks coaching.
- Untuk momen yang salah, review menjawab **"seharusnya apa?"** dengan rujukan: apa yang dilakukan donk dan pro lain di situasi serupa, dan pilihan mana yang paling sering berhasil.
- Setiap match punya **death summary**: kematian diurutkan menurut biayanya (turunnya peluang menang), dengan penyebab dan saran.

| chess.com | road-to-donk |
|---|---|
| Eval bar | Peluang menang tim sepanjang ronde (G2) |
| Daftar langkah | Momen per ronde: duel, kill, kematian, trade, plant, granat (G3) |
| Klasifikasi langkah | `great` / `good` / `inaccuracy` / `mistake` / `blunder` / `neutral` dari perubahan peluang menang + kualitas eksekusi (G3) |
| "Best move" | Pilihan yang paling sering berhasil di situasi serupa (donk dan pro lain), dengan contoh ghost (G5) |
| Penjelasan coach | Teks per ronde dan per momen dari template; AI opsional (G7, G8) |
| Ringkasan game | Death summary + jumlah tiap label per match (G9) |

**Bedanya dengan chess:** CS tidak punya engine yang menghitung langkah terbaik. "Best move" di sini adalah **rujukan empiris** (apa yang dilakukan pro dan seberapa sering berhasil), bukan jawaban pasti, dan teksnya harus mengatakan itu.

## 2. Prinsip hemat dan efektif (keputusan)

1. **Tanpa machine learning untuk sekarang.** Peluang menang = tabel lookup empiris. Situasi serupa = nearest neighbor brute force NumPy (seperti ghost donk). Pilihan yang dibuat pro = aturan. Rekomendasi = hitungan dan rata-rata per pilihan. Semua deterministik, bisa dicek, gratis. Model ML baru dipertimbangkan bila data sudah ratusan demo dan cara sederhana terbukti gagal.
2. **LLM opsional.** Semua teks review bisa dibuat dari template tanpa LLM ($0). LLM hanya untuk ringkasan match atau penjelasan per ronde bila diminta (G8), dengan aturan angka `check_review`.
3. **Hitung sekali, cache, baca malas.** Tabel turunan dibuat saat ingest (atau dari cache dengan versi sendiri), disimpan Parquet, dibaca per ronde oleh API.
4. **Tidak ada ray-cast tambahan untuk pemain pro.** Rujukan pro memakai info yang diketahui pemain: posisi, radar (flag spotted tim), jam, jumlah hidup, granat, ekonomi tim. Semua sudah ada di `ticks` untuk semua pemain. Ray-cast tetap hanya untuk pemain target (Zidan, donk).
5. **Hanya info yang diketahui pemain** untuk menentukan situasi (titik keputusan). Hasil dan hindsight (posisi musuh yang tidak terlihat) boleh dipakai untuk evaluasi, tapi teks memisahkannya secara eksplisit.
6. **Jujur soal bukti.** Setiap rujukan menampilkan n dan tingkat kemiripan. Bila kasus serupa terlalu sedikit, review mengatakan "kasus serupa belum cukup" alih-alih menebak.

## 3. Data yang tersedia (15 Des 2026)

| Sumber | Demo | Ronde |
|---|---|---|
| jkowi FACEIT | 10 | 210 |
| donk FACEIT | 12 | 248 |
| donk pro (HLTV) | 39 | 838 |

Total 1.301 ronde. Per map (demo jkowi / donk): Mirage 3/13, Nuke 2/8, Anubis 2/8, Ancient 1/8, Dust 2 1/8, Inferno 1/0, Cache 0/6.

- `ticks`: **semua pemain, setiap tick (64 Hz)** selama ronde live: posisi, kecepatan, pitch/yaw, HP, flash, `spotted_mask` (siapa yang sudah melihat pemain ini = info radar), granat yang dibawa.
- `pairs_<player>` / `seen_by_<player>`: visibility ray-cast per tick, **hanya untuk pemain target** (jkowi, donk).
- `rounds` (`winner`, `winner_side`), `kills`, `damages`, `shots`, `economy` (equipment per pemain saat freeze end), `bomb` (plant; awpy 3.7 tanpa defuse/meledak).
- `engagements`/`metrics`/`deaths`: first-seen, kecepatan saat tembak, crosshair error, `appear_type`, `outcome`, 6 tag kematian.
- Pemain lain di demo pro adalah pemain pro juga: **10 pro per demo** bisa dipakai sebagai rujukan, bukan hanya donk.

## 4. Hubungan dengan Phase 6

- **Bagian inti** (modul Python, Parquet, CLI, report Markdown) tidak bergantung pada UI dan boleh dikerjakan kapan saja.
- **Bagian UI** hanya di React: halaman Replay (6.3, sudah jadi) mendapat mode Game Review (G10); halaman Review match (6.4) mendapat death summary (G9). Tidak ada UI baru di Streamlit.
- API mengirim **kunci stabil berbahasa Inggris** + parameter angka (mis. `label: "blunder"`, `template: "solo_peek_outnumbered"`, `params: {...}`); teks en/id ada di `web/src/locales/`. Kode, docstring, dan komentar berbahasa Inggris (aturan `CLAUDE.md`).
- Identitas pemain dibaca dari `config.PLAYERS`, tidak di-hardcode (persiapan 6.8).
- Phase 6.4 (halaman Review match React) sudah selesai 15 Des 2026. UI ✓/✗ G0 dan UI G9 langsung masuk ke halaman itu; G9 mengganti urutan prioritas kematian berbasis `DEATH_TAG_WEIGHTS` dengan `wp_lost` (G2).

## 5. Arsitektur

```
ingest (sudah ada) ─► ticks, kills, rounds, economy, bomb, engagements, deaths
        │
        ├─► G2 winprob         dari kills/bomb/economy/rounds: tabel lookup + backoff ─► wp per momen, eval bar
        ├─► G1 snapshots       state tiap pemain, 2 Hz, semua demo (info yang diketahui pemain)
        ├─► G4 duel facts      peek/hold, saw_first, prefire (pemain target)
        ├─► G3 moments         momen per ronde + label (wp + eksekusi)
        ├─► G5 references      titik keputusan → NN atas snapshot pro → pilihan → hasil → saran
        └─► G7 review          kunci template + parameter per ronde/momen   (G8: AI opsional)
                │
API: /api/review/{demo_id}[/{round}]  ─►  React: Replay (G10), Review match (G9)
```

Semua tabel turunan punya versi sendiri (`SNAPSHOT_VERSION`, `WINPROB_VERSION`, `REVIEW_VERSION`) seperti `GHOST_CONTEXT_VERSION`, supaya bisa dibuat ulang tanpa parse ulang demo. `PIPELINE_VERSION` hanya naik bila tabel hasil parse/engagement berubah (G4).

## 6. Item

Ringkasan dan urutan ada di bagian 7. Pemetaan dari versi awal: A0 → G0, A1 → G4, A2 → G6, A3 → G2, A4 dan B1 → bagian 8 (nanti).

### G0. Validasi tag kematian dan label

**Kenapa dulu.** Label momen (G3) dan death summary (G9) bergantung pada tag. Cek manual ±20 kematian (kriteria Phase 2) belum dikerjakan.

- `labels/death_tags.csv` (`demo_id`, `round_num`, `death_tick`, `tag`, `verdict`, `note`, `labeled_at`). Di luar `data/` karena tidak bisa dibuat ulang; tanpa nickname, jadi di-commit sebagai backup.
- Nanti diperluas ke label momen (G3) dan rujukan (G5): `labels/moments.csv` dengan kolom yang sama ditambah `label`/`choice`.
- Modul `labels.py` + endpoint `GET/PUT /api/matches/{demo_id}/labels`. UI ✓/✗ di halaman Review match React (6.4, sudah ada), di daftar kematian yang sudah tampil di sana.
- Presisi per tag di `summary.md`.

**Selesai bila:** ≥20 kematian dilabeli; tag dengan presisi < 70% dicatat untuk diperbaiki.

### G1. Snapshot state semua pemain

Tabel `snapshots.parquet` per demo, **semua pemain**, diturunkan ke `SNAPSHOT_HZ` (2 Hz) dari `ticks`. Kolom (semuanya info yang diketahui pemain itu):

- identitas: `demo_id`, `round_num`, `tick`, `steamid`, `side`, `source`, `map`
- posisi `x, y, z`, kecepatan horizontal, HP
- `clock`: detik sejak freeze end; `bomb_planted` dan detik sejak plant
- `alive_own`, `alive_enemy`
- `team_equip` (rata-rata tim sendiri saat freeze end)
- granat yang dibawa (`util_he`, `util_flash`, `util_smoke`, `util_fire`)
- `mates_near`: rekan hidup dalam `MATE_NEAR_UNITS`
- `enemies_known`: musuh yang sedang/baru terlihat di radar tim (dari `spotted_mask`, jendela `RADAR_MEMORY_SECONDS`), plus jarak ke yang terdekat. Dihitung di level tim (OR bit semua rekan hidup), sama seperti radar in-game

Ukuran: ±44 ribu baris per demo (±22 ronde × ±100 dtk × 2 Hz × 10 pemain), ±1,7 juta untuk 39 demo pro, ±250 ribu per (map, side). Pencarian NumPy brute force di ukuran ini: milidetik.

**Tugas:** modul `snapshots.py`, cache dengan `SNAPSHOT_VERSION`, unit test dengan data sintetis, ukur waktu dan RAM tambahan per demo saat ingest. Snapshot dibuat dari `ticks` yang sudah ada (tanpa parse ulang), jadi bisa diisi untuk 61 demo tanpa ingest ulang.

### G2. Peluang menang (tabel lookup) dan biaya momen

**Sumber.** Dibangun langsung dari tabel event `kills`, `bomb`, `economy`, `rounds`; **tidak butuh G1**. Karena itu G2 bisa dikerjakan pertama.

**Definisi awal**
- Kunci state: `alive_ct`, `alive_t` (0–5), `bomb_planted`, **bucket waktu**, kelas buy tiap tim dari equipment saat freeze end (`eco` / `force` / `full`, ambang di `config.py`).
- Bucket waktu (`WP_TIME_BUCKETS` di `config.py`): sebelum plant dari detik sejak freeze end (awal / tengah / akhir ronde); setelah plant dari detik sejak plant (sisa waktu bom). Alasannya: 2v2 tanpa plant di awal ronde dan 10 detik sebelum habis sangat berbeda untuk T.
- Nilai: persentase ronde yang dimenangkan CT dari semua titik state dengan kunci itu, dari **semua 1.301 ronde** (state tim tidak bergantung pada pemain target). Titik state diambil di freeze end dan setelah setiap kill/plant (tidak sama dengan snapshot 2 Hz G1).
- **Backoff** bila n sel < `WP_MIN_CELL`: buang bucket waktu, lalu kelas buy, lalu status bom, sampai sel cukup. Simpan n dan tingkat backoff.
- **Tanpa bocoran demo sendiri:** tabel disimpan sebagai hitungan (menang CT, total) per sel; saat menilai sebuah demo, hitungan demo itu dikurangi dulu (leave-one-demo-out yang sama dengan validasi, murah karena hanya pengurangan).
- **FACEIT vs pro:** tabel gabungan dipakai dulu. Bila validasi menunjukkan kalibrasi FACEIT jelas lebih buruk dengan tabel gabungan (Brier lebih tinggi dari tabel khusus FACEIT), `source` (`faceit`/`pro`) ditambahkan ke kunci dengan backoff ke tabel gabungan. Keputusannya dicatat di log keputusan.
- `wp_before`/`wp_after` setiap kill, kematian, dan plant untuk tim pemain; `wp_lost` per kematian, `wp_added` per kill.
- Eval bar per ronde: deret bertingkat yang berubah di setiap kill/plant.

**Catatan.** Tabel ini memakai ekonomi musuh dan jumlah musuh hidup. Tidak melanggar aturan informasi, karena ini evaluasi, bukan konteks keputusan. Dicatat di log keputusan.

**Validasi:** leave-one-demo-out, Brier score dibandingkan baseline (selisih jumlah hidup saja) dan versi tanpa bucket waktu, plot kalibrasi; FACEIT dan pro dicek terpisah (tabel gabungan vs tabel per source). Tampilan dibulatkan ke 5% dan menampilkan n sel di tooltip.

**Tugas:** `winprob.py` (bangun tabel, simpan `data/models/winprob.parquet` dengan `WINPROB_VERSION`), laporan `output/winprob.md`, kolom `wp_lost`/`wp_added`.

### G3. Momen dan klasifikasi per ronde

**Momen** per ronde untuk pemain target: duel (`engaged`), kill, kematian, trade (memberi/menerima), plant, lempar granat (jumlah granat turun), dan "ronde tanpa kontak".

Setiap momen membawa: tick, `wp_before`, `wp_after`, fakta eksekusi (kecepatan saat tembak, akurat atau tidak, crosshair error, `appear_type`, `peek_type`/`prefire` dari G4), tag kematian.

**Label awal** (ambang di `config.py`, dikalibrasi di match Zidan, divalidasi lewat G0). Aturan dicek **berurutan dari atas; aturan pertama yang cocok menang**, jadi setiap momen punya tepat satu label:

| Urutan | Label | Aturan awal |
|---|---|---|
| 1 | `blunder` | `wp_lost` ≥ 0,25 dengan ≥1 penyebab yang bisa dihindari |
| 2 | `mistake` | `wp_lost` 0,10–0,25 dengan ≥1 penyebab yang bisa dihindari |
| 3 | `inaccuracy` | ada kesalahan eksekusi (tembak sambil bergerak, musuh dari tepi, tembakan pertama lambat) atau penyebab yang bisa dihindari, tapi biayanya kecil (`wp_lost` < 0,10, atau momen bukan kematian/duel kalah) |
| 4 | `neutral` | kematian/duel kalah tanpa penyebab yang terdeteksi, berapa pun `wp_lost`-nya ("tidak terlihat kesalahan jelas") |
| 5 | `great` | `wp_added` ≥ 0,20 dan eksekusi bersih |
| 6 | `good` | sisanya: hasil positif/netral tanpa kesalahan eksekusi |

"Penyebab yang bisa dihindari" = tag `lost_first_sight`, `moving_shot`, `seen_from_edge`, `crossfire`, atau (setelah G5) pilihan yang jelas lebih buruk dari rujukan. `not_traded` dan `flashed` tidak cukup sendirian.

**Catatan.** Peluang menang mengukur hasil, bukan kualitas keputusan. Karena itu label menggabungkan hasil dan eksekusi: kill sambil bergerak tetap `inaccuracy` meski menang duel.

**Tugas:** `moments.py` dengan `REVIEW_VERSION`, bagian baru di match report Markdown (daftar momen per ronde), unit test.

### G4. Fakta duel: peek vs hold, saw_first, prefire

Definisi sama dengan versi awal (dulu A1), untuk pemain target:
- `peek_type` di `first_seen_tick` dari kecepatan pemain dan musuh dalam `PEEK_WINDOW_SECONDS`: `peek`, `hold`, `both_moving`, `both_still`.
- `saw_first`: pemain melihat musuh (`pairs`) sebelum musuh melihat pemain (`seen_by`), plus selisih tick.
- `prefire`: tembakan dalam `[first_seen − PREFIRE_SECONDS, first_seen)` yang arahnya ≤ `PREFIRE_MAX_DEG` dari dada musuh; `wallbang_before_seen` dari damage.

`PIPELINE_VERSION` 7, ingest ulang semua 61 demo (ukur total waktunya dulu di 2–3 demo dan catat), catat di log keputusan. Benchmark win rate per `peek_type` jkowi vs donk. Fakta ini dipakai G3 (eksekusi) dan G7 (teks).

### G5. Titik keputusan dan rujukan pro ("seharusnya apa?")

Inti Phase 7, dan bagian yang belum ada di tool lain. Berlaku untuk kematian dan duel kalah berlabel `mistake`/`blunder` (nanti juga momen lain).

**1. Titik keputusan.** Saat terakhir pemain masih aman sebelum berkomitmen. Definisi awal: tick terakhir dalam `DECISION_LOOKBACK_SECONDS` (4 dtk) sebelum `first_seen_tick` di mana kecepatan pemain < `HOLD_MAX_SPEED` (sebelum mulai bergerak ke kontak); bila tidak ada, `first_seen_tick − 2 dtk`. Dicek manual di ±20 kasus.

**2. Situasi.** Snapshot G1 pemain di titik keputusan: hanya info yang diketahui saat itu. Crossfire di balik sudut yang belum terlihat **tidak** termasuk situasi; itu hindsight dan ditulis terpisah.

**3. Kandidat.** Snapshot G1 semua pemain di demo pro (dan donk FACEIT), map + side + status bom sama. Jarak berbobot gaya ghost: posisi /300 (z ×2), jam /20 dtk, jumlah hidup /1,5, kelas buy, granat, `mates_near`, `enemies_known`. Ambil `REF_K` terdekat di bawah `REF_MAX_DISTANCE`. Satu kandidat per (demo, ronde, pemain) supaya satu momen panjang tidak mendominasi.

   **Saringan kandidat = syarat titik keputusan.** Snapshot kandidat hanya dipakai bila kandidat juga sedang "aman dan belum berkomitmen", dengan syarat yang sama seperti titik keputusan pemain: kecepatan < `HOLD_MAX_SPEED` dan tidak ada kontak dengan musuh (`spotted_mask` dua arah) dalam `REF_NO_CONTACT_SECONDS` (±1–2 dtk) sebelumnya. Tanpa saringan ini kandidat bisa diambil di tengah duel atau saat sedang lari lewat, sehingga porsi hold vs peek bergeser.

**4. Pilihan kandidat** dalam `CHOICE_HORIZON_SECONDS` (±4 dtk) berikutnya, dengan aturan:

| Pilihan | Aturan awal |
|---|---|
| `solo_peek` | kontak dengan musuh (bit kandidat muncul di `spotted_mask` musuh) sambil bergerak, tanpa rekan yang kontak dalam ±1 dtk |
| `team_peek` | kontak dan ada rekan yang kontak dalam ±1 dtk atau berada dalam jarak trade |
| `utility_first` | melempar granat (jumlah granat turun) sebelum kontak |
| `hold` | perpindahan < `HOLD_RADIUS` |
| `fall_back` | bergerak ≥ `FALL_BACK_UNITS` menjauh dari titik kontak pemain |

Flag spotted telat ±170–300 ms dibanding ray-cast. Untuk klasifikasi pilihan dalam jendela 4 detik keterlambatan ini cukup kecil; dicatat di log keputusan. Pilihan pemain sendiri dihitung dengan aturan yang sama supaya sebanding.

**5. Hasil per kandidat:** perubahan peluang menang tim (G2) dari titik keputusan sampai `OUTCOME_HORIZON_SECONDS` (±10 dtk), selamat atau tidak, dapat kill/damage, ronde menang.

**6. Agregasi dan saran**
- Kelompokkan kandidat menurut pilihan: porsi, n, rata-rata perubahan peluang menang, tingkat selamat.
- **Bandingkan semua pilihan, bukan hanya contoh yang berhasil** (menghindari survivorship bias). Saran = pilihan dengan hasil terbaik bila n-nya ≥ `REF_MIN_PER_CHOICE` dan selisihnya jelas (interval bootstrap tidak tumpang tindih banyak); selain itu "tidak ada pilihan yang jelas lebih baik".
- **Pelebaran bertahap** bila kasus kurang: L1 map + side + radius posisi kecil → L2 radius lebih besar → L3 lintas map dengan situasi abstrak (selisih jumlah hidup, sendirian atau tidak, granat, musuh yang diketahui) tanpa posisi. Teks menyebut level yang dipakai.
- Total kasus < `REF_MIN_CASES` (±15): "kasus serupa belum cukup", tanpa saran.
- **Contoh:** 2–3 kandidat yang berhasil dari pilihan yang disarankan, donk lebih dulu bila ada. Diputar sebagai ghost di replay, disinkronkan di titik keputusan (perluasan `replay.ghost_to_replay_tick`, yang sekarang menyinkronkan di first-seen).

**Contoh hasil** (ilustrasi, bukan data asli):

> **Yang kamu lakukan:** solo peek short (3 musuh hidup, posisi tidak diketahui). Peluang menang 46% → 18%. **Blunder.**
> **Situasi serupa:** 47 (12 di antaranya donk), Mirage CT, mid, level L1.
> Hold 51% → +4% · Granat dulu 21% → +2% · Mundur 11% → −1% · **Solo peek 17% → −19%**
> **Saran:** tahan short bersama rekan, atau flash dulu sebelum peek.
> **Hindsight:** dua musuh menunggu di posisi crossfire yang belum terlihat dari tempatmu.

**Batasan yang ditulis di UI:** pro punya komunikasi dan suara yang tidak ada di demo; saran berarti "yang biasanya berhasil", bukan jawaban pasti.

**Tugas:** spike titik keputusan + aturan pilihan di Mirage (cek ±20 kasus di replay) → `references.py` (NN, pilihan, hasil, agregasi, pelebaran) → cache per match → bagian di match report.

### G6. Peta pre-aim "mata donk" (lebih belakangan)

Definisi sama dengan versi awal (dulu A2): distribusi arah pandang donk per sel grid saat belum kontak, `donk_cover` dan flag `missed_common_angle` per engagement. Di Game Review menambah kalimat seperti "donk menjaga sudut ini 70% waktunya dari sini" dan lapisan kerucut di replay. Dikerjakan setelah G10 karena G5 sudah memberi saran yang lebih langsung.

### G7. Teks review per ronde dan per momen (template)

- **Setiap ronde punya teks**, menang atau kalah:
  - kartu ronde: side, kelas buy, hasil, momen penentu (perubahan peluang menang terbesar);
  - ronde menang dengan kesalahan: `inaccuracy` tetap disebut ("berhasil kali ini, tapi…");
  - ronde tanpa kontak: teks singkat soal posisi dan waktu (hipotesis, bukan vonis).
- **Setiap momen berlabel** punya teks dari template + parameter (angka dari kode), termasuk hasil G5 dan baris hindsight.
- API mengirim kunci template + parameter; frontend menerjemahkan (en/id). Template diuji: setiap kunci ada di kedua bahasa, setiap parameter terisi.

### G8. AI opsional

Tiga tingkat, dipilih di pengaturan:
- **Mati** (bisa jadi default): hanya teks template, $0.
- **Ringkasan match:** satu panggilan per match dari JSON review (G3, G5, G9). Haiku ±$0,003, Sonnet ±$0,03. Batch API (hemat 50%) bila tidak perlu instan; prompt caching untuk definisi yang tetap.
- **Penjelasan ronde sesuai permintaan:** tombol "jelaskan ronde ini", satu panggilan hanya saat diklik.

Aturan lama tetap: semua angka harus ada di input (`check_review`), bahasa mengikuti UI (6.4), review di-cache per model dan bahasa. Input AI memisahkan fakta yang diketahui pemain dari hindsight.

### G9. Death summary per match

Dikirim dalam dua tahap supaya hasil terlihat lebih awal:

**G9a (setelah G2).**
- Semua kematian diurutkan menurut `wp_lost` (G2), menggantikan bobot tag manual `DEATH_TAG_WEIGHTS` di halaman Review match.
- Per kematian: `wp_before` → `wp_after`, tag dan penyebab yang sudah ada, tautan replay, `demo_gototick`.
- Ringkasan match: total peluang menang yang hilang dari kematian, 3 kematian termahal.

**G9b (setelah G3, lalu G5).**
- Per kematian ditambah label (G3) dan saran rujukan singkat (G5) atau "kasus serupa belum cukup"; tautan replay ke titik keputusan.
- Ringkasan match ditambah jumlah tiap label dan total peluang menang yang hilang dari kematian bisa-dihindari.

Inti: bagian di match report Markdown + endpoint. UI: halaman Review match React (6.4, sudah ada).

### G10. Mode Game Review di replay React

Dibangun di halaman Replay (6.3):
- **Eval bar**: peluang menang tim sepanjang ronde, sinkron dengan timeline.
- **Panel momen**: daftar momen ronde dengan ikon label, klik untuk loncat.
- **Mode coaching**: replay melambat dan berhenti sendiri di momen penting; kartu coaching (yang kamu lakukan, situasi serupa, saran, hindsight). Tombol lanjut / momen berikutnya / ronde berikutnya.
- **Contoh rujukan**: putar kandidat G5 sebagai ghost (memakai mekanisme ghost yang ada).
- **Kabut perang** ("pandanganmu" vs "kenyataan"):
  - terlihat olehmu (ray-cast `pairs`, pemain target),
  - diketahui lewat radar (flag spotted tim), ditampilkan di posisi terakhir yang diketahui,
  - tidak diketahui: hanya tampil di mode "kenyataan", ditandai sebagai hindsight.
- **Kartu ronde** di awal ronde.
- Endpoint: `GET /api/review/{demo_id}` (ringkasan match, momen semua ronde, death summary) dan `GET /api/review/{demo_id}/{round}` (momen, rujukan, kunci teks). Data kabut perang ditambahkan ke payload replay sebagai bitmask per sampel 16 Hz.
- Tampilan tetap bisa dibuka lewat URL (seperti 6.3), jadi bisa dipakai sebagai browser source OBS.

## 7. Urutan dan perkiraan

| Urutan | Item | Perkiraan | Butuh |
|---|---|---|---|
| 1 | G0 validasi tag (UI ✓/✗ di halaman Review match) | 0,5–1 hari | – |
| 2 | G2 peluang menang (dengan bucket waktu) | 2–3 hari | – (tabel event) |
| 3 | G9a death summary urut `wp_lost` (inti, report, UI Review match) | 1 hari | G2 |
| 4 | G1 snapshot | 1–2 hari | – |
| 5 | G4 fakta duel (+ ingest ulang 61 demo) | 2–3 hari | – |
| 6 | G3 momen + label | 2–3 hari | G2, G4 |
| 7 | G5 rujukan pro | 6–9 hari (spike 3–4, modul 2–3, validasi 1–2) | G1, G2, G3 |
| 8 | G9b death summary: label + saran rujukan | 0,5–1 hari | G3, G5, G9a |
| 9 | G7 teks template | 2 hari | G3, G5 |
| 10 | G10 UI Game Review | 5–7 hari | G7 |
| 11 | G8 AI opsional | 1–2 hari | G7 |
| 12 | G6 pre-aim | 4–6 hari | – |

Total G0–G10 ±23–34 hari efektif. G2 dan G9a didahulukan karena paling murah dan langsung terlihat di halaman Review match; G1 baru dibutuhkan oleh G5. Langkah 1–9 adalah inti Python (kecuali UI kecil G0 dan G9a di halaman Review match yang sudah ada). Phase 6 tinggal uji OBS dan 6.8 (ditunda), jadi tidak ada yang menghalangi. Setiap item: satu commit per tugas, tunjukkan hasil, catat definisi di log keputusan.

**Selesai (Game Review v1) bila:**
- Untuk match baru, setiap ronde punya eval bar, momen berlabel, dan teks; kematian `mistake`/`blunder` punya saran rujukan atau "kasus serupa belum cukup".
- Semua jalan **tanpa LLM** dengan biaya $0 per match; tambahan waktu ingest per demo diukur dan dicatat.
- Zidan sudah memvalidasi ≥20 label momen dan ≥10 saran rujukan sebagai masuk akal.

### Hasil Phase 7 (15–16 Des 2026)

Semua item G0–G10 dikerjakan dalam satu malam, dalam empat gelombang agen Claude Code paralel (masing-masing di worktree sendiri, membaca `data/` utama lewat junction), di-merge satu per satu dengan semua test dijalankan setelah tiap merge: wave 1 G0, G1, G2, G4 → ingest ulang 61 demo (v7, ±19 menit) → wave 2 G9a, G3, spike G5 → wave 3 modul G5, G7 di replay + mode coaching, G6, G8 → wave 4 G9b + rujukan di kartu coaching + ghost contoh, lalu penyambungan akhir. Definisi dan angka per item ada di log keputusan `docs/roadmap.md`.

| Item | Hasil | Angka utama |
|---|---|---|
| G0 | `labels.py`, `labels/death_tags.csv`, tombol ✓/✗ per tag di Review match, presisi per tag di `summary.md` | Belum ada label (menunggu Zidan) |
| G1 | `snapshots.py`, 2 Hz semua pemain, radar tim dengan posisi terakhir yang diketahui, `RADAR_MEMORY_SECONDS` 10 | 1,64 juta baris, 23,9 MB, ±0,4 dtk per demo; query NN median 15 ms |
| G2 | `winprob.py`, tabel lookup dengan bucket waktu, smoothing hierarkis (k = 15), clip [1%, 99%], leave-own-demo-out | Brier 0,150 vs baseline selisih hidup 0,162; tabel gabungan FACEIT + pro |
| G3 | `moments.py`, momen per ronde dengan label berurutan dan kunci alasan | jkowi: blunder 5%, mistake 9%, inaccuracy 37%; donk mirip di kematian (lihat batasan) |
| G4 | `peek_type`, `saw_first`, `prefire`, `PIPELINE_VERSION` 7 | jkowi menang 26% duel `both_still` vs donk 52–58% |
| G5 | `references.py` + `references_match.py`, semua map, L1/L2/L3, dikondisikan kontak, baris "menghindari kontak", contoh ghost | 155 kasus jkowi: suggest 20, no_clear 135, not_enough 0; L1 37, L2 46, L3 72 |
| G6 | `preaim.py`, lapisan "mata donk" di replay, `donk_cover`, `missed_common_angle` | jkowi menang 14% (n = 14) saat melewatkan sudut umum donk vs 42% saat menjaganya |
| G7 | `review_text.py` + namespace `review` en/id, test kontrak dua arah | ±90 kunci; angka hanya dari parameter |
| G8 | `review_ai.py`, pengaturan AI (default `off`), ringkasan match + jelaskan ronde dengan konfirmasi biaya | ±$0,056 Sonnet / ±$0,003 Haiku per ringkasan (input v2 dengan rujukan G5 dan kalimat pre-aim); tidak ada panggilan berbayar selama pengerjaan |
| G9 | Death summary urut `wp_lost` (G9a) + label, rujukan pro, link titik keputusan, total hilang dari kematian bisa-dihindari (G9b) | Input AI coach tetap identik (dicek 61 demo) |
| G10 | Replay: eval bar, panel momen dengan kalimat G7, kabut perang (default "pandanganmu"), kartu ronde, mode coaching, rujukan + ghost di kartu coaching, opsi OBS | Payload replay +2% |

**Status kriteria selesai.** (1) Terpenuhi: setiap ronde punya eval bar, momen berlabel, dan teks; setiap kematian (bukan hanya mistake/blunder) punya hasil rujukan, tidak ada yang "kasus serupa belum cukup" sejak L3. (2) Terpenuhi: semua jalan tanpa LLM dengan biaya $0; tambahan ingest per demo ±0,5 dtk (snapshot), cache turunan lain dibuat malas atau di-prebuild setelah antrean ingest kosong. (3) **Belum**: menunggu validasi Zidan (≥20 label, `output/moments_check.md`, `output/g5_spike.md`, `output/preaim.md`).

**Batasan yang diketahui.**
- Label G3 belum membedakan jkowi dari donk di kematian (mistake + blunder 39% vs 41–44%); `crossfire` dan `seen_from_edge` sering muncul juga di pro. Diputuskan setelah label manual.
- `inaccuracy` didominasi `moving_shot` (45% kill jkowi).
- L3 (lintas map tanpa posisi) dipakai di 46% kasus; Inferno seluruhnya L3. Data pro tambahan (bagian 8) akan menggeser kasus ke L1/L2.
- Kebanyakan kasus G5 "tidak ada pilihan yang jelas lebih baik" (aturan interval 90% sengaja ketat).
- `prefire` melewatkan spray yang ditarik turun (sudut mata tanpa recoil).
- Ambang G6 (25% sudut umum, 15° meleset) belum dicek manual.
- 3 dari 4 review AI coach tersimpan dibuat dari data sebelum ingest ulang v7.

## 8. Nanti (tidak dijadwalkan)

- **Data pro tambahan (disarankan, keputusan Zidan):** demo HLTV dari tim top lain, bukan hanya match donk, diunduh manual per match lewat browser seperti sebelumnya. Membuat rujukan G5 lebih padat dan satu-satunya cara menutup Inferno. Nama file mengikuti aturan demo pro yang ada.
- Loop latihan drill → metrik → hasil (dulu A4).
- Donk Gap Index (dulu B1).
- Tanya demo dengan bahasa natural (dulu C1), analisis spray (C3), disiplin suara langkah (C4).

## 9. Tidak dikerjakan untuk sekarang

Keputusan Zidan, 15 Des 2026: fokus ke replay 2D dan death summary.
- Klip MP4/GIF dari replay dan klip in-game dengan anotasi (dulu B2, dan rencana B5).
- Overlay di atas CS2 saat memutar demo (netcon + GSI).
- Coach antar ronde lewat GSI saat match (dulu C2).

Alasannya: butuh CS2 sebagai renderer (HLAE atau OBS + netcon), sinkronisasi tick yang belum terbukti, waktu render per klip, dan risiko anti-cheat. Replay 2D sudah ada (6.3), murah, dan bisa menampilkan hampir semua isi review. Bila dibuka lagi nanti, daftar skenario (G3/G5) bisa dipakai ulang sebagai sumbernya.

## 10. Risiko

- **Sampel kecil.** Kasus serupa per (map, side, posisi) bisa sedikit; mitigasi: pelebaran bertahap, ambang `REF_MIN_CASES`, n selalu tampil, data pro tambahan (bagian 8).
- **Hasil ≠ keputusan.** Peluang menang mengukur hasil. Mitigasi: label menggabungkan eksekusi; teks menyebut saran sebagai rujukan, bukan jawaban.
- **Informasi tersembunyi.** Komunikasi dan suara tidak ada di demo; pro mungkin tahu sesuatu yang tidak terlihat. Mitigasi: ditulis di UI; keputusan non-duel (rotasi, timing) diberi bahasa hipotesis.
- **Aturan pilihan salah.** Mitigasi: spike dan cek manual sebelum modul penuh; label `choice` di `labels/moments.csv`.
- **Definisi bergeser.** Mitigasi: versi per tabel turunan, log keputusan.
- **Waktu dan RAM ingest.** Snapshot semua pemain menambah kerja per demo. Mitigasi: dihitung per ronde dari `ticks` yang sudah ada, diukur di G1.

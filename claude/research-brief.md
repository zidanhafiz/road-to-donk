# CS2 Road to Donk: research brief & spike plan

_Hasil riset 14 Des 2026, diperbarui 15 Des 2026 dengan hasil spike. Konteks untuk sesi Claude Code berikutnya._

## Tujuan
- Challenge konten: naik FACEIT dari level 3–4 (751–1050 Elo) ke level 10 (2001+ Elo).
- Bangun tool analisis pribadi ala Leetify yang membandingkan permainan Zidan dengan donk (Team Spirit).
- Tool ini untuk satu orang dan untuk konten, bukan SaaS. Diferensiasinya ada di perbandingan dengan donk dan perjalanannya yang terdokumentasi, bukan di "AI coach" (my-csmanager, ReplayDojo, dan DAK Studio sudah ada).

## Sumber data
| Data | Sumber | Catatan |
|---|---|---|
| Statistik match FACEIT | FACEIT Data API (API key gratis, data publik) | docs.faceit.com/docs/data-api |
| Demo FACEIT sendiri | Download manual dari match room | Demo tersimpan ±60 hari (dicek 15 Des 2026: match 17 Okt masih bisa diunduh, 15 Okt ke bawah tombol Watch demo hilang). Downloads API harus mendaftar (fce.gg/downloads-api-application, balasan ±30 hari, harga tidak disebutkan). Opsi otomatisasi: ekstensi browser sendiri (pola CSNADES.gg → Leetify). |
| **Demo FACEIT donk (akun `donk666`)** | Download manual dari match room, sama seperti demo sendiri | **Sumber utama untuk perbandingan** (dipakai di spike). Server, tick rate (64), dan format rekaman sama dengan demo Zidan, dan konteksnya sama-sama pug 5v5. Retensi ±60 hari yang sama berlaku, jadi unduh rutin. Catatan konten: ini donk saat pug, bukan saat turnamen. |
| Demo donk 2024 s.d. Mei 2026 | ~~Hugging Face `KEDevO/CounterQuant-CS2-Demos`~~ | **Tidak bisa diakses** (dicek 14 Des 2026: API mengembalikan 401 dan dataset tidak muncul di pencarian publik). Kemungkinan dihapus, dijadikan privat, atau namanya keliru. Belum ada pengganti yang diperiksa isi dan lisensinya. |
| Demo donk turnamen (kapan pun) | HLTV, download manual (halaman match → GOTV Demo, `.rar` per match) | JANGAN scrape (Cloudflare, risiko IP ban). Server LAN/turnamen berbeda dengan FACEIT, jadi jangan dicampur dengan demo FACEIT untuk metrik level milidetik. |
| Leetify Public API | Opsional | Wajib atribusi. Tidak mengembalikan data non-user, jadi data donk kemungkinan tidak tersedia. |

donk main sekitar 140-an map di 2026 (per Okt, dari rekap forum, perkiraan).

## Stack
- Parser: **awpy 3.7.0** (Python ≥3.11, Polars, inti Rust). Alternatif: `demoparser2` (Python/Node).
- Terukur di spike: parse satu demo FACEIT (event + tick semua pemain) 3–6 detik di laptop. VPS Contabo 4 vCPU/8 GB cukup. Parse hanya kolom yang dibutuhkan supaya RAM aman.
- Demo FACEIT terunduh sebagai `.dem.zst` (130–260 MB, jadi 180–350 MB setelah diekstrak). Ekstrak dengan paket `zstandard`.
- Jebakan awpy 3.7 `Demo.ticks()`: alias `pitch`, `yaw`, `spotted`, `is_alive`, dan sejenisnya **tidak error, tapi kolomnya kosong semua (null)**. Selalu cek jumlah non-null. Nama field yang terbukti terisi:
  - `m_angEyeAngles` → string `QAngle(pitch, yaw, roll)`, perlu di-parse
  - `m_entitySpottedState.m_bSpotted` dan `m_entitySpottedState.m_bSpottedByMask.0000` (bitmask Int64; bit = slot pemain, bukan steamid)
  - `m_vecViewOffset.m_vecZ` (tinggi mata), `m_pMovementServices.m_bDucked`, `m_bIsScoped`, `m_flFlashDuration`
  - Alias `X/Y/Z`, `velocity_x/y/z`, `health`, `team_num` berfungsi normal.
- Visibility awpy 3.7: `VisibilityChecker(map)` memakai mesh `.mesh` dari awpy-data yang diunduh otomatis (bukan `.tri` lagi). `is_visible_many` sangat cepat (1 juta ray ≈ 0,09 detik), jadi semua tick bisa dicek tanpa sampling.
- Event `kills`, `damages`, dan `shots` sudah menyertakan posisi, dan `shots` juga pitch/yaw. Sudut di `shots` cocok persis dengan `m_angEyeAngles` di tick yang sama.
- Storage: Postgres (engagement, kematian, agregat) + Parquet (data tick) di VPS atau Cloudflare R2. File .dem dihapus setelah di-parse.
- Referensi open source: CS Demo Manager (akiver, MIT, TypeScript; statistik dan 2D viewer), sparkoo/csgo-2d-demo-viewer.
- LLM coach: Haiku 5.5 (sekitar $0,003/review) atau Sonnet 5.5 (sekitar $0,05/review). Estimasi 300 match: kurang dari $1 s.d. sekitar $15.

## Unit data inti: engagement
Momen kontak dengan musuh, dari pertama kali musuh terlihat sampai ada yang mati, kena damage, atau kontak putus.
- Konteks: map, zona, side, waktu ronde, ekonomi, pemain hidup, utility (HANYA info yang diketahui pemain saat itu).
- Mekanik: crosshair error saat musuh terlihat, time-to-damage, kecepatan badan saat menembak, akurasi.
- Hasil: menang/kalah duel, ter-trade atau tidak, dampak ke ronde.

Definisi yang dipakai di spike (`src/road_to_donk/visibility.py`): engagement = rangkaian tick kontak (ray-cast terlihat ATAU flag spotted) antara target dan satu musuh dalam satu ronde. Kontak putus kalau jedanya lebih dari 1 detik. Untuk metrik mekanik, hanya engagement di mana target menembak atau memberi damage yang dihitung.

## Risiko teknis utama: visibility (sudah divalidasi di spike)
- **Terbukti: flag spotted terlambat dan tidak bisa dipakai sebagai first-seen.** Dari 177 engagement yang terdeteksi oleh kedua metode, flag spotted menyala setelah ray-cast di 95% kasus. Jedanya: median 234 ms (p25 109, p75 391); donk 172 ms, Zidan 297 ms.
- Di 42% engagement di mana donk memberi damage (Zidan: 23%), damage terjadi **sebelum** flag spotted menyala. Dengan ray-cast, angka ini hanya 2–5%.
- Kalau dihitung dari flag spotted, time-to-damage donk dan Zidan tampak hampir sama (219 vs 234 ms). Padahal dari ray-cast selisihnya ~170 ms. Flag ini menutupi justru perbedaan yang mau diukur.
- Server spotting memperhitungkan FOV: flag hampir tidak pernah menyala ketika musuh terlihat (LOS) tapi berada di luar FOV.
- **Solusi yang dipakai:** ray-cast `VisibilityChecker` dari mata target ke kepala ATAU dada musuh, ditambah:
  - blokir smoke berbentuk bola (jari-jari 144 u, pusat 64 u di atas titik ledak, dari dataset `smokes`)
  - cek frustum FOV 4:3 (±45° horizontal, ±36,9° vertikal)
- Celah yang tersisa:
  - FOV per pemain belum diketahui (4:3 vs 16:9 mengubah horizontal ±45° menjadi ±53°).
  - FOV saat scope belum dimodelkan.
  - Pintu yang bergerak, flash, dan wallbang belum dimodelkan.
  - Ada 10 engagement yang hanya terdeteksi spotted (kemungkinan ray-cast false negative).
- Demo merekam sudut pandang server pada 64 tick (resolusi 15,6 ms), jadi metrik level milidetik hanya perkiraan. Time-to-damage bukan reaction time.
- Jebakan atribusi: pada one-tap, musuh sudah tercatat health 0 di tick tembakan. Pakai keadaan 1 tick sebelum tembakan, kalau tidak, tembakan pertama pemain yang sering one-tap (donk) hilang. Di spike, bug ini sempat menghilangkan 35 tembakan pertama donk.

## Kelayakan per modul
| Modul | Kelayakan |
|---|---|
| Ingest + parse | Tinggi (download FACEIT masih manual) |
| Benchmark aim vs donk | Tinggi; visibility ray-cast + FOV sudah terbukti layak di spike |
| Death review + tag otomatis | Tinggi |
| AI coach (LLM) | Tinggi, murah |
| Ghost donk (retrieval situasi mirip) | Sedang |
| ML berat (behavior cloning) | Rendah, ditunda |

## Biaya
VPS sudah ada (Rp 0 tambahan; VPS baru sekitar €5,50/bulan), R2 kurang dari $1/bulan, LLM kurang dari $25 untuk seluruh challenge. Biaya utama adalah waktu: MVP sekitar 2–3 minggu, visibility dan ghost sekitar 3–4 minggu lagi.

## Spike: selesai (14–15 Des 2026)
Kriteria sukses terpenuhi: angka masuk akal dan selisih flag spotted vs ray-cast terukur.

**Data:** 3 demo FACEIT Zidan (nick `jkowi`: Ancient, Mirage, Inferno) dan 3 demo FACEIT donk (`donk666`: Dust2, Ancient, Mirage). Semuanya 64 tick. Hasilnya 80 engagement Zidan dan 119 engagement donk.

**Rumus crosshair error** (di tick first-seen ray-cast, terhadap titik kepala musuh = posisi kaki + view offset):
- `d = kepala_musuh − mata`
- `f = (cos p·cos y, cos p·sin y, −sin p)`, dengan konvensi Source: yaw 0 = +X, pitch positif = menunduk
- **θ = arccos(f·d / |d|)**
- Komponen horizontal: `Δyaw = wrap180(atan2(d_y, d_x) − yaw)`
- Komponen vertikal: `Δpitch = −atan2(d_z, √(d_x² + d_y²)) − pitch` (positif = crosshair di atas kepala)

**Hasil:**

| Metrik | Zidan (jkowi) | donk |
|---|---|---|
| Crosshair error median / p75 | 3,8° / 19,6° | 2,7° / 7,2° |
| Engagement dengan error < 5° | 56% | 67% |
| Engagement dengan error ≥ 30° | ~18% | ~7% |
| Time-to-damage median | 547 ms | 375 ms |
| Time-to-first-shot median | 406 ms | 281 ms |
| Kecepatan horizontal saat tembakan pertama (median) | 52 u/s | 39 u/s |
| Tembakan pertama di kecepatan "akurat" (≤ 34% kecepatan maks senjata) | 67% | 82% |

**Kesimpulan untuk konten:**
- Di engagement "normal", crosshair placement hanya beda ~1°.
- Jarak yang sebenarnya ada di tiga tempat:
  - ekor distribusi: musuh muncul jauh dari crosshair, terutama di Mirage, di mana median error Zidan 18° dan hampir seluruhnya horizontal
  - kecepatan eksekusi: ~170 ms lebih lambat sampai memberi damage
  - disiplin berhenti sebelum menembak
- Di Ancient, placement Zidan setara donk, tapi time-to-damage-nya tetap ~230 ms lebih lambat.
- Sampel masih kecil dan map-nya hanya sebagian yang sama, jadi angka ini indikatif, bukan kesimpulan.

**Kode dan output** (proyek uv di root repo):
- `src/road_to_donk/`: `parse.py`, `visibility.py`, `metrics.py`.
- `scripts/`: `decompress.py`, lalu `step3_parse.py` sampai `step6_report.py`, dijalankan berurutan.
- `output/`: `summary.md`, CSV, `comparison_overview.png`, dan satu PNG per metrik.
- Data antara: `data/parsed/<pemain>_<map>_<id>/` (Parquet) dan `data/*.parquet`.
- Python 3.12 dipasang oleh uv di `D:\tools\uv-python`, karena instalasi ke `AppData\Roaming\uv` gagal di app desktop.

## Langkah berikutnya (setelah spike)
1. **Perbesar sampel:** minimal 10 demo per pemain di map yang sama. Unduh demo donk666 secara rutin karena retensinya ±60 hari.
2. **Validasi manual ray-cast:** tonton ~20 engagement di demo viewer CS2 dan cocokkan tick first-seen-nya, termasuk 10 kasus yang hanya terdeteksi spotted.
3. **Rapikan visibility:**
   - FOV per pemain: cari tahu aspect ratio Zidan dan donk, karena tidak terekam di demo.
   - FOV saat scope.
   - Tandai kill wallbang (kolom `penetrated`) dan kill melalui smoke (`thrusmoke`).
4. **Tambah konteks engagement:** side, waktu ronde, ekonomi, pemain hidup, zona/callout (`awpy.callouts`), dan senjata. Lalu bandingkan per situasi yang setara, bukan hanya agregat.
5. **Pindahkan ke storage target:** Parquet untuk tick, Postgres untuk engagement. Siapkan ingest dari FACEIT Data API.

## Rencana konten (ringkas)
Format yang bisa diulang: main → review AI → stat vs donk → latihan → main lagi. Episode 1: baseline level sekarang + perbandingan crosshair placement vs donk + target level 10. Ghost donk jadi episode spesial (misalnya saat tembus level 5–6). Tampilkan tool-nya, bukan kodenya. Devlog teknis dibuat terpisah.

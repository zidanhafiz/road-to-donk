# jkowi vs donk (tanpa filter)

## Definisi

- **Engagement**: satu rentang kontak visual (ray-cast + FOV 4:3) antara pemain dan satu musuh
  dalam satu ronde; jeda > 1 detik memulai engagement baru. Definisi lengkap di
  `src/road_to_donk/engagement.py`.
- **Engaged**: pemain menembak ke musuh itu atau memberi damage. Ini set analisis untuk metrik mekanik.
- **appear_type**: `crosshair` bila musuh muncul <= 30 deg horizontal dari crosshair,
  selain itu `edge`. Crosshair error resmi hanya dihitung dari `crosshair`.
- **weapon_class**: kelas senjata tembakan pertama (atau damage pertama): rifle, sniper, pistol, smg, heavy.
- Angka milidetik adalah perkiraan sudut pandang server, bukan reaction time.
- **peek_type**: dari kecepatan rata-rata pemain dan musuh dalam 0.5 detik sampai
  first_seen; bergerak = > 100 u/s. `peek` = pemain bergerak, musuh diam; `hold` = pemain diam,
  musuh bergerak; `both_moving` / `both_still`.
- **saw_first**: pemain melihat musuh (ray-cast + FOV pemain) sebelum musuh melihat pemain (ray-cast + FOV
  musuh) di kontak yang sama; musuh yang tidak pernah melihat pemain dihitung `saw_first`.
- **prefire**: tembakan dalam 0.5 detik sebelum first_seen yang arahnya <= 5 deg
  dari dada musuh. **wallbang_before_seen**: damage senjata ke musuh dalam 1 detik sebelum first_seen.

## Ringkasan

| group | demo | engagement | engaged | pct_edge_semua | pct_duel_win | kematian |
|---|---|---|---|---|---|---|
| jkowi | 10 | 474 | 324 | 11 | 41 | 156 |
| donk FACEIT | 12 | 683 | 446 | 6 | 57 | 165 |
| donk pro | 39 | 1977 | 1252 | 9 | 52 | 573 |

## Mekanik (set engaged)

Kolom `n_*` = jumlah engagement yang punya nilai metrik itu.

| group | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed | pct_edge | pct_duel_win |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | 324 | 297 | 3.2 | 7.6 | 64 | 245 | 500 | 318 | 375 | 56 | 318 | 60 | 8 | 41 |
| donk FACEIT | 446 | 423 | 2.6 | 6.5 | 68 | 338 | 406 | 419 | 297 | 36 | 419 | 83 | 5 | 57 |
| donk pro | 1252 | 1168 | 2.7 | 6.8 | 68 | 929 | 344 | 1209 | 266 | 48 | 1209 | 77 | 7 | 52 |

## Penyebab kematian (% kematian oleh musuh dengan tag)

Definisi tag di `src/road_to_donk/deaths.py`. Satu kematian bisa punya beberapa tag.

| group | kematian | pct_lost_first_sight | pct_moving_shot | pct_seen_from_edge | pct_crossfire | pct_flashed | pct_not_traded | priority_rata2 |
|---|---|---|---|---|---|---|---|---|
| jkowi | 155 | 8 | 10 | 29 | 17 | 2 | 67 | 2 |
| donk FACEIT | 163 | 7 | 6 | 25 | 22 | 8 | 64 | 1.8 |
| donk pro | 566 | 7 | 8 | 28 | 25 | 12 | 72 | 2.1 |

## Duel: peek vs hold (set engaged)

`pct_of_engaged` = bagian duel kelompok itu dengan peek_type tersebut.

| group | peek_type | engaged | pct_of_engaged | pct_duel_win | pct_duel_loss |
|---|---|---|---|---|---|
| jkowi | peek | 81 | 25 | 47 | 26 |
| jkowi | hold | 98 | 30 | 40 | 36 |
| jkowi | both_moving | 103 | 32 | 43 | 26 |
| jkowi | both_still | 42 | 13 | 26 | 26 |
| donk FACEIT | peek | 122 | 27 | 56 | 25 |
| donk FACEIT | hold | 106 | 24 | 59 | 20 |
| donk FACEIT | both_moving | 161 | 36 | 57 | 17 |
| donk FACEIT | both_still | 57 | 13 | 58 | 28 |
| donk pro | peek | 316 | 25 | 49 | 26 |
| donk pro | hold | 294 | 23 | 47 | 26 |
| donk pro | both_moving | 461 | 37 | 57 | 20 |
| donk pro | both_still | 181 | 14 | 52 | 28 |

## Fakta duel (set engaged)

Penglihatan pertama dibagi tiga: pemain lebih dulu (`saw_first`), tick yang sama, atau musuh lebih dulu. LOS simetris, jadi sebagian besar duel mulai di tick yang sama. `pct_win_*` = win rate di subset itu.

| group | engaged | pct_saw_first | pct_same_tick | pct_enemy_first | pct_win_saw_first | pct_win_same_tick | pct_win_enemy_first | pct_enemy_never_saw | pct_prefire | pct_win_prefire | pct_wallbang_before_seen |
|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | 324 | 16 | 77 | 6 | 49 | 39 | 35 | 7 | 0 | 100 | 0 |
| donk FACEIT | 446 | 17 | 77 | 6 | 59 | 58 | 44 | 7 | 2 | 56 | 1 |
| donk pro | 1252 | 17 | 76 | 7 | 61 | 51 | 43 | 5 | 4 | 44 | 1 |

## Tren jkowi per match

`match_no` = urutan perkiraan (build game, lalu waktu unduh demo). Kolom tag = jumlah kematian dengan tag itu.

| match_no | demo_id | map | skor | engaged | xh_med_deg | ttd_med_ms | pct_acc_speed | pct_duel_win | kematian | lost_first_sight | moving_shot | seen_from_edge |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 3f23d3ec | inferno | 9-13 | 33 | 3.3 | 469 | 62 | 42 | 19 | 1 | 2 | 5 |
| 2 | 364184f1 | mirage | 13-9 | 25 | 2.6 | 672 | 64 | 16 | 15 | 1 | 1 | 6 |
| 3 | 20c1789b | ancient | 5-13 | 23 | 2.4 | 562 | 74 | 35 | 16 | 1 | 1 | 2 |
| 4 | 252cfb11 | dust2 | 13-5 | 23 | 6.3 | 688 | 71 | 48 | 13 | 0 | 2 | 4 |
| 5 | d91613da | anubis | 13-4 | 31 | 4.5 | 438 | 66 | 45 | 11 | 0 | 2 | 1 |
| 6 | 81191f78 | mirage | 11-13 | 41 | 3.1 | 469 | 46 | 41 | 18 | 4 | 2 | 9 |
| 7 | 83f5186f | anubis | 7-13 | 34 | 2.6 | 500 | 45 | 35 | 17 | 2 | 3 | 4 |
| 8 | d24f8c74 | nuke | 13-11 | 42 | 2.4 | 453 | 57 | 52 | 16 | 1 | 1 | 5 |
| 9 | 44a6da78 | mirage | 11-13 | 42 | 2.5 | 391 | 69 | 31 | 17 | 2 | 1 | 6 |
| 10 | ad978595 | nuke | 13-8 | 30 | 4.7 | 516 | 53 | 57 | 13 | 1 | 1 | 3 |

## Mekanik per kelas senjata (set engaged)

| group | weapon_class | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed | pct_edge | pct_duel_win |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | pistol | 71 | 69 | 3.2 | 7 | 62 | 53 | 500 | 70 | 375 | 70 | 70 | 53 | 3 | 28 |
| jkowi | rifle | 210 | 192 | 3 | 7.7 | 65 | 163 | 500 | 207 | 375 | 53 | 207 | 63 | 9 | 48 |
| jkowi | smg | 40 | 33 | 4.5 | 11 | 55 | 28 | 477 | 38 | 430 | 74 | 38 | 50 | 18 | 28 |
| jkowi | sniper | 3 | 3 | 1.5 | 2.2 | 100 | 1 | 484 | 3 | 328 | 0 | 3 | 100 | 0 | 33 |
| donk FACEIT | heavy | 2 | 2 | 9.5 | 11.1 | 0 | 0 |  | 2 | 781 | 26 | 2 | 100 | 0 | 0 |
| donk FACEIT | other | 1 | 1 | 4.1 | 4.1 | 100 | 1 | 5000 | 0 |  |  | 0 |  | 0 | 100 |
| donk FACEIT | pistol | 126 | 118 | 2.4 | 6.1 | 69 | 81 | 406 | 119 | 281 | 45 | 119 | 72 | 6 | 44 |
| donk FACEIT | rifle | 295 | 281 | 2.7 | 6.5 | 68 | 242 | 406 | 280 | 297 | 35 | 280 | 86 | 5 | 63 |
| donk FACEIT | smg | 4 | 4 | 3.1 | 3.1 | 75 | 2 | 484 | 4 | 305 | 70 | 4 | 75 | 0 | 0 |
| donk FACEIT | sniper | 18 | 17 | 2.2 | 4.9 | 76 | 12 | 289 | 14 | 289 | 8 | 14 | 100 | 6 | 61 |
| donk pro | pistol | 308 | 287 | 2.4 | 6.6 | 68 | 188 | 391 | 302 | 266 | 54 | 302 | 69 | 7 | 34 |
| donk pro | rifle | 906 | 846 | 2.7 | 6.8 | 67 | 712 | 344 | 870 | 266 | 46 | 870 | 80 | 7 | 58 |
| donk pro | smg | 28 | 25 | 4.1 | 6.8 | 64 | 21 | 312 | 27 | 203 | 96 | 27 | 37 | 11 | 39 |
| donk pro | sniper | 10 | 10 | 1.2 | 6.9 | 70 | 8 | 227 | 10 | 227 | 7 | 10 | 100 | 0 | 70 |

## Mekanik per appear_type (set engaged)

| group | appear_type | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed | pct_edge | pct_duel_win |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | crosshair | 297 | 297 | 3.2 | 7.6 | 64 | 226 | 484 | 291 | 375 | 57 | 291 | 59 | 0 | 41 |
| jkowi | edge | 27 | 0 |  |  |  | 19 | 719 | 27 | 469 | 52 | 27 | 63 | 100 | 37 |
| donk FACEIT | crosshair | 423 | 423 | 2.6 | 6.5 | 68 | 324 | 406 | 396 | 297 | 36 | 396 | 83 | 0 | 58 |
| donk FACEIT | edge | 23 | 0 |  |  |  | 14 | 547 | 23 | 359 | 31 | 23 | 78 | 100 | 43 |
| donk pro | crosshair | 1168 | 1168 | 2.7 | 6.8 | 68 | 879 | 344 | 1127 | 266 | 48 | 1127 | 78 | 0 | 53 |
| donk pro | edge | 84 | 0 |  |  |  | 50 | 578 | 82 | 375 | 61 | 82 | 61 | 100 | 39 |

## Mekanik per map (set engaged)

| group | map | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed | pct_edge | pct_duel_win |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | ancient | 23 | 23 | 2.4 | 7 | 74 | 18 | 562 | 23 | 375 | 54 | 23 | 74 | 0 | 35 |
| jkowi | anubis | 65 | 64 | 3.3 | 7.3 | 64 | 48 | 484 | 62 | 375 | 64 | 62 | 55 | 2 | 40 |
| jkowi | dust2 | 23 | 23 | 6.3 | 14.5 | 39 | 18 | 688 | 21 | 578 | 52 | 21 | 71 | 0 | 48 |
| jkowi | inferno | 33 | 30 | 3.3 | 13.3 | 67 | 27 | 469 | 32 | 391 | 52 | 32 | 62 | 9 | 42 |
| jkowi | mirage | 108 | 91 | 2.6 | 7.6 | 66 | 73 | 453 | 108 | 383 | 56 | 108 | 59 | 16 | 31 |
| jkowi | nuke | 72 | 66 | 3.3 | 7.3 | 64 | 61 | 484 | 72 | 352 | 57 | 72 | 56 | 8 | 54 |
| donk FACEIT | ancient | 79 | 75 | 2.7 | 5.1 | 73 | 61 | 391 | 75 | 281 | 39 | 75 | 84 | 5 | 57 |
| donk FACEIT | anubis | 30 | 30 | 1.9 | 5.4 | 70 | 22 | 328 | 27 | 234 | 35 | 27 | 67 | 0 | 60 |
| donk FACEIT | cache | 119 | 110 | 2 | 6.4 | 69 | 88 | 406 | 115 | 312 | 39 | 115 | 83 | 8 | 59 |
| donk FACEIT | dust2 | 95 | 90 | 3.2 | 7.2 | 63 | 77 | 469 | 85 | 312 | 32 | 85 | 87 | 5 | 59 |
| donk FACEIT | mirage | 82 | 78 | 2.1 | 6.7 | 71 | 61 | 406 | 77 | 297 | 39 | 77 | 82 | 5 | 57 |
| donk FACEIT | nuke | 41 | 40 | 3.4 | 7.2 | 62 | 29 | 391 | 40 | 297 | 37 | 40 | 82 | 2 | 46 |
| donk pro | ancient | 192 | 176 | 2 | 5.6 | 72 | 141 | 328 | 183 | 250 | 49 | 183 | 74 | 8 | 51 |
| donk pro | anubis | 210 | 202 | 2.9 | 6.5 | 68 | 158 | 297 | 202 | 242 | 44 | 202 | 79 | 4 | 55 |
| donk pro | cache | 96 | 89 | 2.9 | 8 | 62 | 69 | 422 | 94 | 281 | 47 | 94 | 78 | 7 | 52 |
| donk pro | dust2 | 173 | 157 | 2.8 | 7.2 | 64 | 115 | 375 | 169 | 281 | 51 | 169 | 73 | 9 | 41 |
| donk pro | mirage | 346 | 325 | 2.7 | 6.6 | 68 | 270 | 359 | 333 | 281 | 46 | 333 | 78 | 6 | 55 |
| donk pro | nuke | 235 | 219 | 3 | 7.5 | 67 | 176 | 375 | 228 | 258 | 48 | 228 | 77 | 7 | 54 |

## Flag spotted vs ray-cast (semua engagement yang punya flag spotted)

spotted - first_seen (ms); positif = flag spotted lebih telat.

| group | n_ada_spotted | p25_ms | med_ms | p75_ms | pct_spotted_lebih_telat |
|---|---|---|---|---|---|
| jkowi | 329 | 125 | 250 | 406.25 | 95 |
| donk FACEIT | 362 | 93.75 | 218.75 | 359.375 | 96 |
| donk pro | 926 | 93.75 | 218.75 | 375 | 96 |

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

## Ringkasan

| group | demo | engagement | engaged | pct_edge_semua | pct_duel_win | kematian |
|---|---|---|---|---|---|---|
| jkowi | 10 | 474 | 324 | 11 | 41 | 156 |
| donk FACEIT | 7 | 367 | 252 | 6 | 60 | 85 |
| donk pro | 3 | 163 | 95 | 10 | 48 | 46 |

## Mekanik (set engaged)

Kolom `n_*` = jumlah engagement yang punya nilai metrik itu.

| group | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed | pct_edge | pct_duel_win |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | 324 | 297 | 3.2 | 7.6 | 64 | 245 | 500 | 318 | 375 | 56 | 318 | 60 | 8 | 41 |
| donk FACEIT | 252 | 241 | 2.4 | 6.7 | 68 | 198 | 391 | 235 | 281 | 35 | 235 | 81 | 4 | 60 |
| donk pro | 95 | 88 | 2.3 | 6.6 | 69 | 68 | 320 | 89 | 250 | 49 | 89 | 65 | 7 | 48 |

## Penyebab kematian (% kematian oleh musuh dengan tag)

Definisi tag di `src/road_to_donk/deaths.py`. Satu kematian bisa punya beberapa tag.

| group | kematian | pct_lost_first_sight | pct_moving_shot | pct_seen_from_edge | pct_crossfire | pct_flashed | pct_not_traded | priority_rata2 |
|---|---|---|---|---|---|---|---|---|
| jkowi | 155 | 8 | 10 | 29 | 17 | 2 | 67 | 2 |
| donk FACEIT | 84 | 5 | 4 | 26 | 25 | 8 | 68 | 1.8 |
| donk pro | 46 | 9 | 11 | 28 | 24 | 13 | 72 | 2.2 |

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
| donk FACEIT | pistol | 58 | 52 | 2.6 | 7.1 | 65 | 37 | 406 | 54 | 281 | 44 | 54 | 65 | 10 | 45 |
| donk FACEIT | rifle | 188 | 183 | 2.3 | 6.1 | 69 | 159 | 391 | 176 | 281 | 32 | 176 | 86 | 3 | 65 |
| donk FACEIT | smg | 2 | 2 | 3.1 | 3.1 | 100 | 1 | 438 | 2 | 305 | 146 | 2 | 50 | 0 | 0 |
| donk FACEIT | sniper | 1 | 1 | 3.4 | 3.4 | 100 | 0 |  | 1 | 328 | 11 | 1 | 100 | 0 | 0 |
| donk pro | pistol | 34 | 31 | 1.4 | 5.9 | 71 | 19 | 328 | 33 | 281 | 71 | 33 | 61 | 9 | 35 |
| donk pro | rifle | 56 | 53 | 2.9 | 7.4 | 70 | 44 | 328 | 51 | 250 | 46 | 51 | 69 | 5 | 54 |
| donk pro | smg | 3 | 2 | 3.6 | 6.8 | 50 | 3 | 203 | 3 | 203 | 80 | 3 | 33 | 33 | 67 |
| donk pro | sniper | 2 | 2 | 4.9 | 8.5 | 50 | 2 | 227 | 2 | 227 | 14 | 2 | 100 | 0 | 100 |

## Mekanik per appear_type (set engaged)

| group | appear_type | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed | pct_edge | pct_duel_win |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | crosshair | 297 | 297 | 3.2 | 7.6 | 64 | 226 | 484 | 291 | 375 | 57 | 291 | 59 | 0 | 41 |
| jkowi | edge | 27 | 0 |  |  |  | 19 | 719 | 27 | 469 | 52 | 27 | 63 | 100 | 37 |
| donk FACEIT | crosshair | 241 | 241 | 2.4 | 6.7 | 68 | 192 | 391 | 224 | 281 | 36 | 224 | 81 | 0 | 61 |
| donk FACEIT | edge | 11 | 0 |  |  |  | 6 | 539 | 11 | 359 | 31 | 11 | 91 | 100 | 27 |
| donk pro | crosshair | 88 | 88 | 2.3 | 6.6 | 69 | 63 | 297 | 82 | 242 | 46 | 82 | 68 | 0 | 50 |
| donk pro | edge | 7 | 0 |  |  |  | 5 | 531 | 7 | 312 | 117 | 7 | 29 | 100 | 29 |

## Mekanik per map (set engaged)

| group | map | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed | pct_edge | pct_duel_win |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | ancient | 23 | 23 | 2.4 | 7 | 74 | 18 | 562 | 23 | 375 | 54 | 23 | 74 | 0 | 35 |
| jkowi | anubis | 65 | 64 | 3.3 | 7.3 | 64 | 48 | 484 | 62 | 375 | 64 | 62 | 55 | 2 | 40 |
| jkowi | dust2 | 23 | 23 | 6.3 | 14.5 | 39 | 18 | 688 | 21 | 578 | 52 | 21 | 71 | 0 | 48 |
| jkowi | inferno | 33 | 30 | 3.3 | 13.3 | 67 | 27 | 469 | 32 | 391 | 52 | 32 | 62 | 9 | 42 |
| jkowi | mirage | 108 | 91 | 2.6 | 7.6 | 66 | 73 | 453 | 108 | 383 | 56 | 108 | 59 | 16 | 31 |
| jkowi | nuke | 72 | 66 | 3.3 | 7.3 | 64 | 61 | 484 | 72 | 352 | 57 | 72 | 56 | 8 | 54 |
| donk FACEIT | ancient | 47 | 45 | 2.2 | 5.6 | 71 | 39 | 344 | 43 | 281 | 35 | 43 | 84 | 4 | 62 |
| donk FACEIT | anubis | 30 | 30 | 1.9 | 5.4 | 70 | 22 | 328 | 27 | 234 | 35 | 27 | 67 | 0 | 60 |
| donk FACEIT | cache | 33 | 31 | 1.7 | 6.5 | 68 | 24 | 430 | 32 | 320 | 26 | 32 | 84 | 6 | 64 |
| donk FACEIT | dust2 | 60 | 56 | 3.2 | 6.1 | 66 | 51 | 453 | 54 | 320 | 36 | 54 | 89 | 7 | 62 |
| donk FACEIT | mirage | 41 | 39 | 2.2 | 6.7 | 72 | 33 | 391 | 39 | 281 | 42 | 39 | 74 | 5 | 63 |
| donk FACEIT | nuke | 41 | 40 | 3.4 | 7.2 | 62 | 29 | 391 | 40 | 297 | 37 | 40 | 82 | 2 | 46 |
| donk pro | ancient | 44 | 42 | 1.2 | 4.4 | 79 | 36 | 328 | 41 | 234 | 49 | 41 | 66 | 5 | 55 |
| donk pro | dust2 | 21 | 19 | 2.3 | 6.3 | 74 | 11 | 234 | 20 | 242 | 67 | 20 | 55 | 10 | 43 |
| donk pro | mirage | 30 | 27 | 4.7 | 15.9 | 52 | 21 | 391 | 28 | 312 | 44 | 28 | 71 | 10 | 43 |

## Flag spotted vs ray-cast (semua engagement yang punya flag spotted)

spotted - first_seen (ms); positif = flag spotted lebih telat.

| group | n_ada_spotted | p25_ms | med_ms | p75_ms | pct_spotted_lebih_telat |
|---|---|---|---|---|---|
| jkowi | 329 | 125 | 250 | 406.25 | 95 |
| donk FACEIT | 202 | 109.375 | 210.938 | 328.125 | 97 |
| donk pro | 72 | 125 | 218.75 | 343.75 | 94 |

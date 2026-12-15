# jkowi vs donk

## Definisi

- **Engagement**: satu rentang kontak visual (ray-cast + FOV 4:3) antara pemain dan satu musuh
  dalam satu ronde; jeda > 1 detik memulai engagement baru. Definisi lengkap di
  `src/road_to_donk/engagement.py`.
- **Engaged**: pemain menembak ke musuh itu atau memberi damage. Ini set analisis untuk metrik mekanik.
- **appear_type**: `crosshair` bila musuh muncul <= 30 deg horizontal dari crosshair,
  selain itu `edge`. Crosshair error resmi hanya dihitung dari `crosshair`.
- Angka milidetik adalah perkiraan sudut pandang server, bukan reaction time.

## Ringkasan (semua engagement)

| group | demo | engagement | engaged | pct_edge_semua | pct_edge_engaged | pct_menang_engaged |
|---|---|---|---|---|---|---|
| jkowi | 10 | 474 | 324 | 11.0 | 8.0 | 41.0 |
| donk FACEIT | 7 | 367 | 252 | 6.0 | 4.0 | 60.0 |
| donk pro | 3 | 163 | 95 | 10.0 | 7.0 | 48.0 |

## Mekanik (set engaged)

Kolom `n_*` = jumlah engagement yang punya nilai metrik itu.

| group | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | 324 | 297 | 3.2 | 7.6 | 64.0 | 245 | 500.0 | 318 | 375.0 | 56.0 | 318 | 60.0 |
| donk FACEIT | 252 | 241 | 2.4 | 6.7 | 68.0 | 198 | 391.0 | 235 | 281.0 | 35.0 | 235 | 81.0 |
| donk pro | 95 | 88 | 2.3 | 6.6 | 69.0 | 68 | 320.0 | 89 | 250.0 | 49.0 | 89 | 65.0 |

## Mekanik per appear_type (set engaged)

| group | appear_type | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | crosshair | 297 | 297 | 3.2 | 7.6 | 64.0 | 226 | 484.0 | 291 | 375.0 | 57.0 | 291 | 59.0 |
| jkowi | edge | 27 | 0 |  |  |  | 19 | 719.0 | 27 | 469.0 | 52.0 | 27 | 63.0 |
| donk FACEIT | crosshair | 241 | 241 | 2.4 | 6.7 | 68.0 | 192 | 391.0 | 224 | 281.0 | 36.0 | 224 | 81.0 |
| donk FACEIT | edge | 11 | 0 |  |  |  | 6 | 539.0 | 11 | 359.0 | 31.0 | 11 | 91.0 |
| donk pro | crosshair | 88 | 88 | 2.3 | 6.6 | 69.0 | 63 | 297.0 | 82 | 242.0 | 46.0 | 82 | 68.0 |
| donk pro | edge | 7 | 0 |  |  |  | 5 | 531.0 | 7 | 312.0 | 117.0 | 7 | 29.0 |

## Mekanik per map (set engaged)

| group | map | engaged | n_xh | xh_med_deg | xh_p75_deg | pct_xh_lt5 | n_ttd | ttd_med_ms | n_tts | tts_med_ms | speed_shot_med | n_acc | pct_acc_speed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jkowi | ancient | 23 | 23 | 2.4 | 7.0 | 74.0 | 18 | 562.0 | 23 | 375.0 | 54.0 | 23 | 74.0 |
| jkowi | anubis | 65 | 64 | 3.3 | 7.3 | 64.0 | 48 | 484.0 | 62 | 375.0 | 64.0 | 62 | 55.0 |
| jkowi | dust2 | 23 | 23 | 6.3 | 14.5 | 39.0 | 18 | 688.0 | 21 | 578.0 | 52.0 | 21 | 71.0 |
| jkowi | inferno | 33 | 30 | 3.3 | 13.3 | 67.0 | 27 | 469.0 | 32 | 391.0 | 52.0 | 32 | 62.0 |
| jkowi | mirage | 108 | 91 | 2.6 | 7.6 | 66.0 | 73 | 453.0 | 108 | 383.0 | 56.0 | 108 | 59.0 |
| jkowi | nuke | 72 | 66 | 3.3 | 7.3 | 64.0 | 61 | 484.0 | 72 | 352.0 | 57.0 | 72 | 56.0 |
| donk FACEIT | ancient | 47 | 45 | 2.2 | 5.6 | 71.0 | 39 | 344.0 | 43 | 281.0 | 35.0 | 43 | 84.0 |
| donk FACEIT | anubis | 30 | 30 | 1.9 | 5.4 | 70.0 | 22 | 328.0 | 27 | 234.0 | 35.0 | 27 | 67.0 |
| donk FACEIT | cache | 33 | 31 | 1.7 | 6.5 | 68.0 | 24 | 430.0 | 32 | 320.0 | 26.0 | 32 | 84.0 |
| donk FACEIT | dust2 | 60 | 56 | 3.2 | 6.1 | 66.0 | 51 | 453.0 | 54 | 320.0 | 36.0 | 54 | 89.0 |
| donk FACEIT | mirage | 41 | 39 | 2.2 | 6.7 | 72.0 | 33 | 391.0 | 39 | 281.0 | 42.0 | 39 | 74.0 |
| donk FACEIT | nuke | 41 | 40 | 3.4 | 7.2 | 62.0 | 29 | 391.0 | 40 | 297.0 | 37.0 | 40 | 82.0 |
| donk pro | ancient | 44 | 42 | 1.2 | 4.4 | 79.0 | 36 | 328.0 | 41 | 234.0 | 49.0 | 41 | 66.0 |
| donk pro | dust2 | 21 | 19 | 2.3 | 6.3 | 74.0 | 11 | 234.0 | 20 | 242.0 | 67.0 | 20 | 55.0 |
| donk pro | mirage | 30 | 27 | 4.7 | 15.9 | 52.0 | 21 | 391.0 | 28 | 312.0 | 44.0 | 28 | 71.0 |

## Flag spotted vs ray-cast (semua engagement yang punya flag spotted)

spotted - first_seen (ms); positif = flag spotted lebih telat.

| group | n_ada_spotted | p25_ms | med_ms | p75_ms | pct_spotted_lebih_telat |
|---|---|---|---|---|---|
| jkowi | 329 | 125.0 | 250.0 | 406.25 | 95.0 |
| donk FACEIT | 202 | 109.375 | 210.9375 | 328.125 | 97.0 |
| donk pro | 72 | 125.0 | 218.75 | 343.75 | 94.0 |

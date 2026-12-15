# Cek momen dan label (G3)

_Dibuat oleh `road-to-donk moments --check`, REVIEW_VERSION 1. Definisi: `moments.py`, ambang: `config.py` (blok G3)._

Ambang: blunder wp_lost ≥ 0.25, mistake ≥ 0.1 (keduanya butuh penyebab yang bisa dihindari), great wp_added ≥ 0.2; tembakan pertama lambat > 600 ms (appear crosshair); saw_first / lost_first_sight butuh selisih ≥ 2 tick; lempar granat = jumlah granat turun + event tembak granat ≤ 0.5 dtk sebelumnya.

Data: 61 (demo, pemain), 5031 momen, 2612 dinilai. Waktu bangun per demo (termasuk baca tabel winprob): median 0.12 dtk, maks 0.17 dtk, total 7 dtk.

## Distribusi label per grup (momen yang dinilai: duel, kill, mati, tanam bom)

| grup | n | blunder | mistake | inaccuracy | neutral | great | good |
|---|---|---|---|---|---|---|---|
| jkowi FACEIT | 418 | 22 (5%) | 39 (9%) | 154 (37%) | 68 (16%) | 32 (8%) | 103 (25%) |
| donk FACEIT | 546 | 20 (4%) | 47 (9%) | 140 (26%) | 73 (13%) | 64 (12%) | 202 (37%) |
| donk pro | 1648 | 67 (4%) | 185 (11%) | 414 (25%) | 243 (15%) | 194 (12%) | 545 (33%) |

## Label per tipe momen

| grup | tipe | n | blunder | mistake | inaccuracy | neutral | great | good |
|---|---|---|---|---|---|---|---|---|
| jkowi FACEIT | duel | 98 | 0 | 0 | 63 | 0 | 0 | 35 |
| jkowi FACEIT | kill | 142 | 0 | 0 | 64 | 0 | 30 | 48 |
| jkowi FACEIT | death | 156 | 22 | 39 | 27 | 68 | 0 | 0 |
| jkowi FACEIT | plant | 22 | 0 | 0 | 0 | 0 | 2 | 20 |
| donk FACEIT | duel | 97 | 0 | 0 | 42 | 0 | 0 | 55 |
| donk FACEIT | kill | 278 | 0 | 0 | 73 | 0 | 63 | 142 |
| donk FACEIT | death | 165 | 20 | 47 | 25 | 73 | 0 | 0 |
| donk FACEIT | plant | 6 | 0 | 0 | 0 | 0 | 1 | 5 |
| donk pro | duel | 304 | 0 | 0 | 115 | 0 | 0 | 189 |
| donk pro | kill | 743 | 0 | 1 | 220 | 0 | 190 | 332 |
| donk pro | death | 573 | 67 | 184 | 79 | 243 | 0 | 0 |
| donk pro | plant | 28 | 0 | 0 | 0 | 0 | 4 | 24 |

## Alasan pada momen blunder / mistake / inaccuracy

Jumlah momen yang memuat alasan itu (satu momen bisa punya beberapa alasan).

| grup | momen berlabel salah | moving_shot | seen_from_edge | slow_first_shot | lost_first_sight | crossfire | team_kill |
|---|---|---|---|---|---|---|---|
| jkowi FACEIT | 215 | 106 | 63 | 66 | 7 | 27 | 0 |
| donk FACEIT | 207 | 73 | 56 | 65 | 4 | 36 | 0 |
| donk pro | 666 | 277 | 205 | 148 | 20 | 144 | 2 |

## Tipe momen per grup

| grup | n | duel | kill | death | plant | grenade | no_contact |
|---|---|---|---|---|---|---|---|
| jkowi FACEIT | 674 | 98 (15%) | 142 (21%) | 156 (23%) | 22 (3%) | 243 (36%) | 13 (2%) |
| donk FACEIT | 1009 | 97 (10%) | 278 (28%) | 165 (16%) | 6 (1%) | 456 (45%) | 7 (1%) |
| donk pro | 3348 | 304 (9%) | 743 (22%) | 573 (17%) | 28 (1%) | 1649 (49%) | 51 (2%) |

## Pertanyaan G4

**(a) saw_first.** Selisih tick `saw_first_ticks` di engagement engaged (positif = pemain melihat duluan). saw_first dan lost_first_sight hanya dihitung bila selisih ≥ 2 tick. Kematian bertag lost_first_sight: 65; tetap jadi penyebab setelah syarat selisih: 31.

| grup | n | <= -2 | -1 | 0 | +1 | >= +2 | musuh tidak melihat |
|---|---|---|---|---|---|---|---|
| jkowi FACEIT | 324 | 12 (4%) | 8 (2%) | 251 (77%) | 8 (2%) | 23 (7%) | 22 (7%) |
| donk FACEIT | 446 | 13 (3%) | 14 (3%) | 345 (77%) | 21 (5%) | 23 (5%) | 30 (7%) |
| donk pro | 1252 | 54 (4%) | 37 (3%) | 952 (76%) | 56 (4%) | 85 (7%) | 68 (5%) |

**(b) prefire.** Tidak ada prefire tidak pernah dihitung sebagai kesalahan eksekusi (prefire melewatkan spray yang ditarik turun, karena sudut mata tanpa recoil). Prefire hanya muncul sebagai konteks.

**(c) Kecepatan pemain saat peek** (`t_speed_peek`, rata-rata u/s dalam jendela peek, engagement engaged). Batas still/moving sekarang 100 u/s (`HOLD_MAX_SPEED`).

| grup | n | <=25 | 25-50 | 50-75 | 75-100 | 100-125 | 125-150 | 150-200 | >200 | None |
|---|---|---|---|---|---|---|---|---|---|---|
| jkowi FACEIT | 324 | 22 (7%) | 37 (11%) | 46 (14%) | 35 (11%) | 47 (15%) | 23 (7%) | 46 (14%) | 68 (21%) | 0 (0%) |
| donk FACEIT | 446 | 18 (4%) | 30 (7%) | 52 (12%) | 63 (14%) | 60 (13%) | 35 (8%) | 76 (17%) | 112 (25%) | 0 (0%) |
| donk pro | 1252 | 47 (4%) | 75 (6%) | 176 (14%) | 177 (14%) | 194 (15%) | 117 (9%) | 204 (16%) | 262 (21%) | 0 (0%) |

## Contoh untuk dicek manual

Buka demo di CS2 (`playdemo <playdemo>`), lalu salin perintah di kolom *tonton* ke console (mulai 5 detik sebelum first-seen atau momen). Isi penilaianmu di `labels/` (G0) atau catat di sini.

| # | pemain | demo_id | map | ronde | tick | waktu | momen | label | peluang menang | alasan | konteks | playdemo | tonton |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | jkowi | 20c1789b | ancient | 5 | 30406 | 0:51 | mati | blunder | 44% → 14% | musuh muncul di tepi layar | musuh lihat duluan 109 ms; tidak di-trade (3 rekan hidup) | 1-20c1789b-99b7-4457-9cd4-ddca9cc0491e-1-1 | `demo_gototick 30078` |
| 2 | jkowi | 20c1789b | ancient | 10 | 61740 | 0:21 | mati | neutral | 16% → 14% | tidak terlihat kesalahan jelas | tidak di-trade (4 rekan hidup) | 1-20c1789b-99b7-4457-9cd4-ddca9cc0491e-1-1 | `demo_gototick 61350` |
| 3 | jkowi | 20c1789b | ancient | 12 | 77414 | 0:29 | mati | mistake | 25% → 1% | crossfire (2 musuh melihatmu) | tidak di-trade (1 rekan hidup) | 1-20c1789b-99b7-4457-9cd4-ddca9cc0491e-1-1 | `demo_gototick 77063` |
| 4 | jkowi | 20c1789b | ancient | 16 | 94386 | 0:36 | kill | great | 16% → 45% | dampak besar (+29 poin) |  | 1-20c1789b-99b7-4457-9cd4-ddca9cc0491e-1-1 | `demo_gototick 93904` |
| 5 | jkowi | 252cfb11 | dust2 | 1 | 10207 | 0:16 | duel | good | 72% → 72% | - |  | 1-252cfb11-277b-4c74-abd7-8f55692f8920-1-1 | `demo_gototick 9887` |
| 6 | jkowi | 252cfb11 | dust2 | 1 | 10275 | 0:17 | mati | inaccuracy | 72% → 65% | pembunuh tidak pernah terlihat; crossfire (2 musuh melihatmu) | di-trade rekan | 1-252cfb11-277b-4c74-abd7-8f55692f8920-1-1 | `demo_gototick 9955` |
| 7 | jkowi | 252cfb11 | dust2 | 9 | 62629 | 1:16 | mati | blunder | 45% → 12% | musuh muncul di tepi layar | musuh lihat duluan 1469 ms; tidak di-trade (3 rekan hidup) | 1-252cfb11-277b-4c74-abd7-8f55692f8920-1-1 | `demo_gototick 62288` |
| 8 | jkowi | 252cfb11 | dust2 | 12 | 87985 | 0:49 | mati | mistake | 47% → 31% | tembakan terakhir sambil bergerak (121 u/s > 75, mp7) | tidak di-trade (3 rekan hidup) | 1-252cfb11-277b-4c74-abd7-8f55692f8920-1-1 | `demo_gototick 87646` |
| 9 | jkowi | 364184f1 | mirage | 2 | 13363 | 0:39 | duel | inaccuracy | 42% → 42% | musuh muncul di tepi layar | musuh tidak pernah melihatmu | 1-364184f1-3dce-46fa-bb03-e4033a037ce8-1-1 | `demo_gototick 13043` |
| 10 | jkowi | 364184f1 | mirage | 7 | 43832 | 0:41 | mati | neutral | 58% → 23% | tidak terlihat kesalahan jelas | tidak di-trade (2 rekan hidup) | 1-364184f1-3dce-46fa-bb03-e4033a037ce8-1-1 | `demo_gototick 43471` |
| 11 | jkowi | 364184f1 | mirage | 22 | 141165 | 0:28 | kill | great | 48% → 73% | dampak besar (+26 poin) |  | 1-364184f1-3dce-46fa-bb03-e4033a037ce8-1-1 | `demo_gototick 140845` |
| 12 | jkowi | 81191f78 | mirage | 15 | 96488 | 0:11 | mati | mistake | 55% → 33% | pembunuh tidak pernah terlihat | di-trade rekan | 1-81191f78-7781-43e2-8f26-589a30a1e440-1-1 | `demo_gototick 96168` |
| 13 | jkowi | ad978595 | nuke | 3 | 19825 | 0:24 | kill | inaccuracy | 72% → 80% | tembakan pertama sambil bergerak (226 u/s > 82, mac10) | lihat duluan 1031 ms | 1-ad978595-e4ac-49f5-b619-a8ca3ae098de-1-1 | `demo_gototick 19395` |
| 14 | jkowi | ad978595 | nuke | 12 | 84229 | 1:40 | mati | blunder | 97% → 68% | tembakan pertama lambat (703 ms > 600); lihat duluan 547 ms tapi kalah; crossfire (2 musuh melihatmu) | tidak di-trade (1 rekan hidup) | 1-ad978595-e4ac-49f5-b619-a8ca3ae098de-1-1 | `demo_gototick 83803` |
| 15 | donk | 2a32eda8 | nuke | 20 | 151890 | 1:35 | mati | blunder | 65% → 23% | tidak menembak pembunuh selama 781 ms setelah melihatnya | di-trade rekan | 1-2a32eda8-d721-45d8-be66-2f7ab714f48c-1-1 | `demo_gototick 151520` |
| 16 | donk | 2d04efa7 | dust2 | 6 | 38421 | 0:19 | kill | inaccuracy | 29% → 51% | tembakan pertama lambat (1047 ms > 600) | lihat duluan 109 ms | 1-2d04efa7-ee03-4f38-ae11-cc36b516011c-1-1 | `demo_gototick 38014` |
| 17 | donk | 2d04efa7 | dust2 | 8 | 51212 | 1:09 | kill | great | 37% → 80% | dampak besar (+44 poin) |  | 1-2d04efa7-ee03-4f38-ae11-cc36b516011c-1-1 | `demo_gototick 50819` |
| 18 | donk | 398e6436 | mirage | 14 | 83401 | 0:17 | mati | mistake | 74% → 54% | tembakan terakhir sambil bergerak (86 u/s > 76, m4a1_silencer) | kena flash; tidak di-trade (4 rekan hidup) | 1-398e6436-48f1-486a-887a-3d0eea3d4c4a-1-1 | `demo_gototick 83053` |

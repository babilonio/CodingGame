# CR-010 Wave 1 Gold forensics

Offline analysis of the private Code Royale Gold runs: 32 paired-screen replays, 10 ranked sample replays (`cr006_raw`), and 100 settled Gold battles of release `42109365` (`CR-005`). All opponent identities are anonymized; no nicknames or raw replay text are reproduced. Structured outputs: `empress_profile.json`, `gold_archetypes.json`, `screen_diffs.csv`.

## Method and observed vs reconstructed

- **Directly observable:** logged action/production tokens (`BUILD` site/type, `MOVE` x/y, `WAIT`, `TRAIN` site IDs), final scores, recorded turns, replay hashes/scores (32/32 verified against the paired reports), and telemetry columns/metrics.
- **Requested, not accepted:** every `BUILD`/`TOWER`/`MINE`/`BARRACKS-*` count is a requested order. A request can be repeated growth, a repair attempt, a retry, or a rejected/unfunded order; no accepted build, cash balance, or actual spawn is inferred from command text.
- **Movement geometry:** commanded MOVE target deltas only, not actual queen displacement after clamping/collisions. `TRAIN` counts are commands-with-IDs (`train_commands`) and total listed IDs (`train_site_ids`); telemetry's `trains` is commands-with-IDs.
- Cross-check: on the 10 ranked sample replays, telemetry `turns`, `moves`, `max_move_streak`, `towers`, `mines`, `barracks`, and `trains` matched parsed commands in all 70 field comparisons (0 mismatches).

Boss presence outside the screen: {'cr006_raw_boss_replays': 0, 'cr006_raw_replays': 10, 'telemetry_boss_rows_submission_42109365': 0, 'telemetry_boss_rows_all_battles': 0}. No Boss battle appears in the 10 ranked sample replays or in telemetry (all 705 battle rows checked for opponent id `1886843`).

## 1. Empress Boss fingerprint

- Sample: **8 Boss replays** from 4 paired maps (CR-007 and CR-008 baseline/candidate versions); Boss is in seat 1 in every replay.
- First build: {'BARRACKS-ARCHER': 0, 'BARRACKS-GIANT': 0, 'BARRACKS-KNIGHT': 0, 'MINE': 8, 'TOWER': 0}; first mine turn 1 (range 1–1). First barracks: median 10.5, range 10–11. First `TRAIN` with site ID: median 11.5, range 11–12. First `TOWER`: median 15.5, range 15–16.

### Exact first-40-turn build/train request order

Order tokens are derived command events, not raw replay text. Every replay opens with a MINE request on T1, then 3–6 total MINE requests, one BARRACKS-KNIGHT request (T10 or T11), and a first TOWER request on T15/T16.

| replay | seat | first-40-turn build/train requests (T: event) |
|---|---|---|
| cr007-p0-baseline | 1 | T1 BUILD 10 MINE; T5 BUILD 9 MINE; T6 BUILD 9 MINE; T10 BUILD 23 BARRACKS-KNIGHT; T15 BUILD 19 TOWER; T16 BUILD 19 TOWER; T17 BUILD 19 TOWER; T18 BUILD 19 TOWER; T21 BUILD 17 TOWER; T31 BUILD 5 TOWER; T32 BUILD 5 TOWER; T33 BUILD 5 TOWER; T34 BUILD 5 TOWER; T11 TRAIN[23]; T24 TRAIN[23] |
| cr007-p0-candidate | 1 | T1 BUILD 10 MINE; T5 BUILD 9 MINE; T6 BUILD 9 MINE; T10 BUILD 23 BARRACKS-KNIGHT; T15 BUILD 19 TOWER; T16 BUILD 19 TOWER; T17 BUILD 19 TOWER; T18 BUILD 19 TOWER; T21 BUILD 17 TOWER; T31 BUILD 5 TOWER; T32 BUILD 5 TOWER; T33 BUILD 5 TOWER; T34 BUILD 5 TOWER; T11 TRAIN[23]; T24 TRAIN[23] |
| cr007-p7-baseline | 1 | T1 BUILD 4 MINE; T4 BUILD 22 MINE; T5 BUILD 22 MINE; T6 BUILD 22 MINE; T11 BUILD 13 BARRACKS-KNIGHT; T16 BUILD 9 TOWER; T17 BUILD 9 TOWER; T18 BUILD 9 TOWER; T19 BUILD 9 TOWER; T22 BUILD 16 TOWER; T30 BUILD 14 TOWER; T37 BUILD 14 TOWER; T38 BUILD 14 TOWER; T39 BUILD 14 TOWER; T40 BUILD 14 TOWER; T12 TRAIN[13]; T19 TRAIN[13]; T39 TRAIN[13] |
| cr007-p7-candidate | 1 | T1 BUILD 4 MINE; T4 BUILD 22 MINE; T5 BUILD 22 MINE; T6 BUILD 22 MINE; T11 BUILD 13 BARRACKS-KNIGHT; T16 BUILD 9 TOWER; T17 BUILD 9 TOWER; T18 BUILD 9 TOWER; T19 BUILD 9 TOWER; T22 BUILD 16 TOWER; T30 BUILD 14 TOWER; T37 BUILD 14 TOWER; T38 BUILD 14 TOWER; T39 BUILD 14 TOWER; T40 BUILD 14 TOWER; T12 TRAIN[13]; T19 TRAIN[13]; T39 TRAIN[13] |
| cr008-p0-baseline | 1 | T1 BUILD 5 MINE; T2 BUILD 5 MINE; T3 BUILD 5 MINE; T5 BUILD 14 MINE; T6 BUILD 14 MINE; T7 BUILD 14 MINE; T11 BUILD 9 BARRACKS-KNIGHT; T16 BUILD 11 TOWER; T17 BUILD 11 TOWER; T18 BUILD 11 TOWER; T19 BUILD 11 TOWER; T21 BUILD 6 TOWER; T28 BUILD 6 TOWER; T29 BUILD 6 TOWER; T30 BUILD 6 TOWER; T31 BUILD 6 TOWER; T40 BUILD 22 TOWER; T12 TRAIN[9]; T14 TRAIN[9]; T15 TRAIN[9]; T16 TRAIN[9]; T17 TRAIN[9]; T28 TRAIN[9] |
| cr008-p0-candidate | 1 | T1 BUILD 5 MINE; T2 BUILD 5 MINE; T3 BUILD 5 MINE; T5 BUILD 14 MINE; T6 BUILD 14 MINE; T7 BUILD 14 MINE; T11 BUILD 9 BARRACKS-KNIGHT; T16 BUILD 11 TOWER; T17 BUILD 11 TOWER; T18 BUILD 11 TOWER; T19 BUILD 11 TOWER; T21 BUILD 6 TOWER; T28 BUILD 6 TOWER; T29 BUILD 6 TOWER; T30 BUILD 6 TOWER; T31 BUILD 6 TOWER; T12 TRAIN[9]; T14 TRAIN[9]; T15 TRAIN[9]; T16 TRAIN[9]; T17 TRAIN[9]; T28 TRAIN[9] |
| cr008-p7-baseline | 1 | T1 BUILD 1 MINE; T2 BUILD 1 MINE; T4 BUILD 5 MINE; T10 BUILD 17 BARRACKS-KNIGHT; T15 BUILD 22 TOWER; T16 BUILD 22 TOWER; T17 BUILD 22 TOWER; T18 BUILD 22 TOWER; T24 BUILD 20 TOWER; T25 BUILD 20 TOWER; T26 BUILD 20 TOWER; T27 BUILD 20 TOWER; T28 BUILD 20 TOWER; T35 BUILD 18 TOWER; T36 BUILD 18 TOWER; T37 BUILD 18 TOWER; T38 BUILD 18 TOWER; T39 BUILD 18 TOWER; T11 TRAIN[17]; T23 TRAIN[17] |
| cr008-p7-candidate | 1 | T1 BUILD 1 MINE; T2 BUILD 1 MINE; T4 BUILD 5 MINE; T10 BUILD 17 BARRACKS-KNIGHT; T15 BUILD 22 TOWER; T16 BUILD 22 TOWER; T17 BUILD 22 TOWER; T18 BUILD 22 TOWER; T24 BUILD 20 TOWER; T25 BUILD 20 TOWER; T26 BUILD 20 TOWER; T27 BUILD 20 TOWER; T28 BUILD 20 TOWER; T39 BUILD 18 TOWER; T11 TRAIN[17]; T23 TRAIN[17] |

### Phase aggregates over all 8 Boss replays (requested orders per game mean)

| phase | MINE | TOWER | B-KNIGHT | B-ARCHER | B-GIANT | new B sites | TRAIN cmd | TRAIN IDs | MOVE | WAIT |
|---|---|---|---|---|---|---|---|---|---|---|
| T1-50 | 4.88 | 13.88 | 1 | 0 | 0 | 1 | 4 | 4 | 30.25 | 0 |
| T51-120 | 2.88 | 25.88 | 0 | 0 | 0 | 0 | 3.88 | 3.88 | 41.25 | 0 |
| T121-180 | 3.75 | 12.38 | 0.25 | 0 | 0 | 0.25 | 3.12 | 3.12 | 43.62 | 0 |
| T181-250 | 4 | 18.75 | 0.38 | 0 | 0 | 0.38 | 3.25 | 3.25 | 45.38 | 0 |

Training request intervals (gaps between consecutive `TRAIN` commands with IDs, assigned to the later command's phase; requests only):

| phase | gap count | median | mean | min | max |
|---|---|---|---|---|---|
| T1-50 | 24 | 11.50 | 11.08 | 1 | 26 |
| T51-120 | 31 | 16 | 16.45 | 11 | 31 |
| T121-180 | 25 | 16 | 19.36 | 11 | 69 |
| T181-250 | 26 | 16.50 | 19.38 | 8 | 40 |

### Tower repair/growth request cadence (per-site TOWER request episodes)

| measure | value |
|---|---|
| unique tower sites per game (mean/range) | 8 (6–10) |
| TOWER requests per game (mean/range) | 70.88 (55–84) |
| initial establishment burst length (median/mean/max) | 5/4.78/7 |
| revisit burst length (median/mean/max) | 1/2.78/15 |
| episode return gap turns (median/mean/p75) | 24.50/38.55/64 |
| revisit orders share of all TOWER requests | 0.4603 (306 initial burst + 261 revisit orders across 8 games) |
| episodes per tower site (median/mean/max) | 2/2.47/16 |

**Giant/Archer usage:** 0 `BARRACKS-ARCHER` and 0 `BARRACKS-GIANT` build requests across all 8 games (0/8 replays). The Boss fingerprint is exclusively MINE/TOWER/BARRACKS-KNIGHT at the requested-order level.

### Boss MOVE geometry (commanded targets only)

| measure | median | mean | min | max |
|---|---|---|---|---|
| commanded step between successive MOVE targets | 59.21 | 59.63 | 33.97 | 98.49 |
| commanded step on consecutive-turn MOVEs | 59.23 | 59.53 | 49.74 | 98.49 |
| move share of turns (per game) | 0.62 | 0.65 | 0.59 | 0.72 |
| MOVE commands per game | 155.50 | 160.50 | 147 | 175 |
| max MOVE streak per game | 20 | 20.62 | 13 | 33 |

Zero commanded steps: 0; WAIT commands per game mean 0 (max 0). Mean target distance from map center is 664.48.

### What distinguished CR-005 wins vs losses against Boss

Four CR-005 baseline Boss games (2W–2L) are on different map pairs; descriptive only, not a controlled contrast. `CR-005` and `Boss` columns below are per-game requested-order values.

| replay | result | CR005-Boss HP | C MINE | C TOWER | C B-KN | C B-GI | C uB | C TRAIN cmd | C TRAIN IDs | C MOVE | C WAIT | B TOWER | B uT | B TRAIN cmd | B MINE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cr007-p0-baseline | won | 39–27 | 71 | 66 | 13 | 4 | 3 | 17 | 17 | 94 | 2 | 62 | 6 | 11 | 12 |
| cr007-p7-baseline | lost | 12–68 | 86 | 50 | 5 | 0 | 1 | 9 | 9 | 103 | 6 | 83 | 9 | 15 | 14 |
| cr008-p0-baseline | won | 55–0 | 80 | 78 | 3 | 8 | 3 | 16 | 18 | 66 | 3 | 55 | 7 | 13 | 9 |
| cr008-p7-baseline | lost | 36–75 | 106 | 43 | 1 | 0 | 1 | 9 | 9 | 99 | 1 | 65 | 9 | 15 | 25 |

Wins averaged CR-005 3 unique barracks sites and 16.50 TRAIN commands (values [17, 16]) vs 1 site and 9 TRAIN commands (values [9, 9]) in losses. Wins also requested Giant barracks ([4, 8]) while losses requested none ([0, 0]); wins requested fewer mines ([71, 80]) than losses ([86, 106]) and more towers ([66, 78] vs [50, 43]). Boss requested mean 12 TRAIN commands in CR-005 wins vs 15 in losses, requested mean mines 10.50 vs 19.50, and its tower sites averaged 6.50 in wins vs 9 in losses. CR-005 in wins also issued mean MOVEs 80 and WAITs 2.50 vs 101 MOVEs and 3.50 WAITs in losses.

## 2. Non-Boss Gold opponent taxonomy (anonymized)

Sample: **34 opponent streams** from **15 unique opponents**: 24 non-Boss screen streams (9 opponents) plus 10 ranked sample streams (8 opponents; 2 overlap). No nicknames or numeric opponent IDs are emitted.

Primary clusters are deterministic rules applied in order (see `gold_archetypes.json` for full per-stream feature rows and quantile distributions):

| cluster | rule | streams | unique opponents | MINE mean (med) | TOWER mean (med) | barracks req mean (med) | TRAIN cmd mean (med) | late T181 TRAIN cmd mean |
|---|---|---|---|---|---|---|---|---|
| high_economy_constructor | mine_build_requests >= 45 | 7 | 4 | 59.71 (61) | 76.57 (65) | 14.14 (16) | 10.43 (11) | 1.57 |
| early_knight_rush | not high_economy_constructor; first_barracks_turn <= 4 and barracks_build_requests_total >= 10 | 2 | 1 | 9 (9) | 39 (39) | 12.50 (12.50) | 12.50 (12.50) | 0 |
| tower_fortress | not above; tower_build_requests >= 50 or build_share_tower >= 0.70 | 16 | 9 | 16.88 (17) | 60.19 (59) | 1.75 (1) | 11.81 (10) | 2.62 |
| light_skirmish | all remaining streams | 9 | 6 | 18.44 (19) | 35.33 (40) | 2.44 (3) | 12.89 (10) | 1.56 |

Exact segment counts across all 34 streams (the same stream can carry multiple non-exclusive tags):

| segment | counts |
|---|---|
| unit mix | giant_archer_siege=5, knight_only=20, single_giant_request=9 |
| archer barracks requested | 2 |
| giant barracks requested | 13 |
| giant >=2 requests | 4 |
| opening speed (first TRAIN) | fast_le_12=10, medium_13_19=15, slow_ge_20=9 |
| late tempo (T181-250 TRAIN commands) | high_ge_3=12, low_1_2=9, none_0=13 |
| tower request band | 40_59=13, 60_79=8, ge80=5, lt40=8 |
| mine request band | 20_34=12, ge45=7, lt20=15 |
| barracks request band | 3_6=9, 7_9=2, ge10=7, le2=16 |

Full per-cluster distributions and stream membership are in `gold_archetypes.json`; shared opponent families inferred only from requested build/train signatures are still **anonymized stream clusters**, not player identity claims.

## 3. CR-005 vs CR-007 and CR-005 vs CR-008 paired failure forensics

### CR-007 vs CR-005 (cr007)

Screen verdict FAIL, mean gain -0.125, improved/unchanged/worsened [0, 7, 1]. Own terminal HP 214→365 (+151); enemy HP 316→375 (+59).

Total requested orders, CR-005 → candidate (delta):

| side | MINE | TOWER | B-KNIGHT | B-ARCHER | B-GIANT | MOVE | WAIT | TRAIN cmd | TRAIN IDs |
|---|---|---|---|---|---|---|---|---|---|
| own | 611→584 (-27) | 475→581 (+106) | 43→44 (+1) | 0→0 (+0) | 15→2 (-13) | 684→646 (-38) | 24→41 (+17) | 93→94 (+1) | 101→105 (+4) |
| opponent | 138→129 (-9) | 407→434 (+27) | 11→12 (+1) | 0→0 (+0) | 5→2 (-3) | 1291→1321 (+30) | 0→0 (+0) | 103→97 (-6) | 103→97 (-6) |

Per-phase own deltas (candidate − CR-005):

| phase | mine | tower | barracks_knight | barracks_archer | barracks_giant | move | wait | train_commands | train_site_ids |
|---|---|---|---|---|---|---|---|---|---|
| T1-50 | -29 | +0 | +0 | +0 | +0 | +30 | -1 | +2 | +2 |
| T51-120 | -21 | +42 | +7 | +0 | +0 | -41 | +13 | +0 | +1 |
| T121-180 | +5 | -27 | +1 | +0 | -13 | +2 | +9 | +1 | +3 |
| T181-250 | +18 | +91 | -7 | +0 | +0 | -29 | -4 | -2 | -2 |

Per-phase opponent-response deltas (candidate − CR-005):

| phase | mine | tower | barracks_knight | barracks_archer | barracks_giant | move | wait | train_commands | train_site_ids |
|---|---|---|---|---|---|---|---|---|---|
| T1-50 | -5 | +10 | +0 | +0 | +0 | -5 | +0 | +1 | +1 |
| T51-120 | +5 | +6 | +1 | +0 | -3 | -9 | +0 | -1 | -1 |
| T121-180 | -19 | -6 | -1 | +0 | +0 | +3 | +0 | -7 | -7 |
| T181-250 | +10 | +17 | +1 | +0 | +0 | +41 | +0 | +1 | +1 |

Pair-level outcome and HP deltas (Boss pairs flagged):

| pair | seat | boss | CR-005 result/HP | candidate result/HP | own ΔHP | enemy ΔHP |
|---|---|---|---|---|---|---|
| 0 | 0 | yes | won 39–27 | lost 57–70 | +18 | +43 |
| 1 | 1 | no | lost 0–75 | lost 0–82 | +0 | +7 |
| 2 | 0 | no | lost 18–26 | lost 22–26 | +4 | +0 |
| 3 | 1 | no | lost 11–79 | lost 84–85 | +73 | +6 |
| 4 | 0 | no | won 88–0 | won 94–0 | +6 | +0 |
| 5 | 1 | no | lost 0–19 | lost 13–21 | +13 | +2 |
| 6 | 1 | no | won 46–22 | won 64–21 | +18 | -1 |
| 7 | 0 | yes | lost 12–68 | lost 31–70 | +19 | +2 |

### CR-008 vs CR-005 (cr008)

Screen verdict FAIL, mean gain 0.0, improved/unchanged/worsened [3, 2, 3]. Own terminal HP 231→254 (+23); enemy HP 192→323 (+131).

Total requested orders, CR-005 → candidate (delta):

| side | MINE | TOWER | B-KNIGHT | B-ARCHER | B-GIANT | MOVE | WAIT | TRAIN cmd | TRAIN IDs |
|---|---|---|---|---|---|---|---|---|---|
| own | 602→470 (-132) | 467→481 (+14) | 48→49 (+1) | 0→0 (+0) | 42→44 (+2) | 655→752 (+97) | 39→42 (+3) | 97→78 (-19) | 101→79 (-22) |
| opponent | 297→271 (-26) | 513→576 (+63) | 46→47 (+1) | 0→4 (+4) | 4→9 (+5) | 993→931 (-62) | 0→0 (+0) | 103→114 (+11) | 115→117 (+2) |

Per-phase own deltas (candidate − CR-005):

| phase | mine | tower | barracks_knight | barracks_archer | barracks_giant | move | wait | train_commands | train_site_ids |
|---|---|---|---|---|---|---|---|---|---|
| T1-50 | -11 | +7 | +0 | +0 | +0 | +3 | +1 | -1 | -1 |
| T51-120 | -44 | -6 | +8 | +0 | +27 | +13 | +2 | -4 | -3 |
| T121-180 | -16 | -5 | -11 | +0 | -31 | +59 | -12 | -6 | -8 |
| T181-250 | -61 | +18 | +4 | +0 | +6 | +22 | +12 | -8 | -10 |

Per-phase opponent-response deltas (candidate − CR-005):

| phase | mine | tower | barracks_knight | barracks_archer | barracks_giant | move | wait | train_commands | train_site_ids |
|---|---|---|---|---|---|---|---|---|---|
| T1-50 | -2 | -9 | +0 | +0 | +0 | +11 | +0 | +0 | +0 |
| T51-120 | +16 | +3 | +1 | +0 | +2 | -22 | +0 | -3 | -10 |
| T121-180 | -35 | +59 | +0 | +0 | +3 | -43 | +0 | +10 | +9 |
| T181-250 | -5 | +10 | +0 | +4 | +0 | -8 | +0 | +4 | +3 |

Pair-level outcome and HP deltas (Boss pairs flagged):

| pair | seat | boss | CR-005 result/HP | candidate result/HP | own ΔHP | enemy ΔHP |
|---|---|---|---|---|---|---|
| 0 | 0 | yes | won 55–0 | lost 53–73 | -2 | +73 |
| 1 | 1 | no | lost 14–28 | won 70–27 | +56 | -1 |
| 2 | 0 | no | lost 22–28 | won 25–24 | +3 | -4 |
| 3 | 1 | no | lost 0–11 | won 43–0 | +43 | -11 |
| 4 | 0 | no | won 66–33 | lost 53–71 | -13 | +38 |
| 5 | 1 | no | lost 0–7 | lost 0–7 | +0 | +0 |
| 6 | 1 | no | won 38–10 | lost 0–46 | -38 | +36 |
| 7 | 0 | yes | lost 36–75 | lost 10–75 | -26 | +0 |

### Where offensive pressure was surrendered

- **CR-007 / screen 7:** enemy HP +59 is concentrated in pairs 0 (+43), 1 (+7), 3 (+6), 5 (+2); Boss pair 0 alone is +43. Own requests moved from CR-005 to CR-007 by MINE -27, TOWER +106 (T181-250 TOWER +91), B-GIANT -13, WAIT +17, and TRAIN IDs +4 (T181-250 -2). Opponents responded with TOWER +27 and late MOVE +41.
- **CR-008 / screen 8:** enemy HP +131 is concentrated in pairs 0 (+73), 4 (+38), 6 (+36); Boss pair 0 alone is +73. Own requests moved by MINE -132 (T181-250 -61), TOWER +14, MOVE +97, TRAIN commands -19 and TRAIN IDs -22 (T181-250 -10). Opponents responded with TOWER +63 (T121-180 +59) and more late TRAIN commands (+10 in T121-180).
- These are correlated command-stream shifts, not proof that one order caused the HP difference; opponent responses and truncated trajectories reactive to the changed own play are included in `screen_diffs.csv`.

## 4. CR-005 (`42109365`) 100-battle Gold loss breakdown

Telemetry: 59W–40L–1D in 100 Gold battles, 53 unique opponents; no Boss row (Boss rows: 0). Local release row records score 23.33 and Boss score 26.92 (task context cites 23.33 vs 26.77; 26.92 is the local DB value).

Loss breakdown by seat and ending:

| seat | games W/L/D | loss rate | loss endings | early deaths |
|---|---|---|---|---|
| 0 | 60 35/25/0 | 41.7% | {'queen destroyed': 9, 'HP at turn limit': 16} | 0 |
| 1 | 40 24/15/1 | 37.5% | {'HP at turn limit': 4, 'queen destroyed': 11} | 2 |

| loss ending | n | seats | turns median/mean | towers mean | mines mean | barracks mean | trains mean | moves mean | max MOVE streak mean |
|---|---|---|---|---|---|---|---|---|---|
| HP at turn limit | 20 | {'1': 4, '0': 16} | 250/250 | 67.90 | 84.95 | 8 | 12.95 | 86.65 | 14.60 |
| queen destroyed | 20 | {'0': 9, '1': 11} | 192.50/172.80 | 37.60 | 48.05 | 6.25 | 7.30 | 77.55 | 19.35 |

Loss duration buckets:

| duration | n | seats | endings | early deaths |
|---|---|---|---|---|
| T1-50 | 1 | {'1': 1} | {'queen destroyed': 1} | 1 |
| T51-100 | 1 | {'1': 1} | {'queen destroyed': 1} | 1 |
| T101-150 | 2 | {'0': 1, '1': 1} | {'queen destroyed': 2} | 0 |
| T151-200 | 11 | {'0': 5, '1': 6} | {'queen destroyed': 11} | 0 |
| T201-250 | 25 | {'1': 6, '0': 19} | {'HP at turn limit': 20, 'queen destroyed': 5} | 0 |

Early vs late: 2 early deaths (T<=100, both seat 1; turns [47, 88]), 18 late queen destroyed (>100), and 20 HP-at-turn-limit losses. Opponent type: 0 Boss losses / 40 non-Boss losses in telemetry.
Opponent concentration: 23 distinct opponents account for the 40 losses; loss rate against opponents played once is 17.6% (6/34) vs 51.5% (34/66) for opponents played 2+ times.

Contrasts for full-250-turn games and overall (mean requested-order/telemetry metrics):

| contrast (A → B) | n A vs B | MOVE | max MOVE streak | towers | mines | barracks | trains |
|---|---|---|---|---|---|---|---|
| losses vs clean wins | 53 vs 40 | 58.42 → 82.10 | 11.47 → 16.98 | 71.34 → 52.75 | 64.34 → 66.50 | 11.66 → 7.12 | 13.34 → 10.12 |
| HP-limit losses vs HP-limit wins | 26 vs 20 | 73.77 → 86.65 | 13.35 → 14.60 | 81.58 → 67.90 | 79.77 → 84.95 | 11.58 → 8 | 14.96 → 12.95 |
| queen-destroyed losses vs enemy-queen-destroyed wins | 27 vs 20 | 43.63 → 77.55 | 9.67 → 19.35 | 61.48 → 37.60 | 49.48 → 48.05 | 11.74 → 6.25 | 11.78 → 7.30 |

Loss synthesis: **20/40 (50.0%) losses are queen-destroyed** (mean 172.80 turns, {'0': 9, '1': 11} by seat). They requested fewer towers (37.60 vs 61.48 in QD wins), fewer trains (7.30 vs 11.78), and longer MOVE streaks (19.35 vs 9.67); the two early deaths requested only 7.50 towers / 13.50 mines with streak 25.50.
Another **20/40 (50.0%) are HP-at-turn-limit losses** at 250 turns (seat 0: 16, seat 1: 4). Versus HP-limit wins, they requested more mines (84.95 vs 79.77) and MOVEs (86.65 vs 73.77), but fewer barracks (8 vs 11.58) and trains (12.95 vs 14.96), finishing 36.30–55.55 on average. Thus CR-005's 40 losses are roughly half defensive collapse under pressure and half late-game HP/production conversion failure; Boss is a separate 2W–2L sample in the paired screens.

Anomalies: {'opponent_fault_wins': 6, 'negative_enemy_score_rows': 6, 'minimum_turns': 1, 'maximum_turns': 250, 'manifest_summary_note': "The ranked replay manifest's per-seat summary lists zero losses in both seats, but the battle rows show 25 seat-0 losses and 15 seat-1 losses; this analysis uses the battle rows."}

## 5. Ranked Wave-2 single-mechanism hypotheses

| rank | id | single mechanism | falsifiable prediction (short) | expected Gold→Legend impact |
|---|---|---|---|---|
| 1 | H1_second_knight_barracks_floor | Require a second ready Knight barracks (rebuild/request it when the first is lost or when cash allows) instead of running a single-site training queue through mid/late game. | In paired simulator runs on the screen maps and reserved-style panel, forcing a second Knight barracks raises TRAIN commands/site IDs in loss-like games and reduces enemy HP or loss rate; if train counts do not rise or survival/HP worsens, reject this mechanism. | High: addresses both telemetry loss modes and CR-008's observed single-site training collapse; directly scales pressure against stronger opponents. |
| 2 | H2_giant_siege_trigger_against_tower_walls | Request/build a Giant barracks and fund Giants at a lower enemy-tower threshold (e.g., two or more enemy tower sites/requests) instead of waiting for a high hostile/tower count. | Lowering the Giant trigger should increase Giant-barracks requests and Giant TRAIN orders against Boss/tower-fortress streams and reduce enemy HP or tower-sites; reject if no enemy-HP reduction or if economy/survival regresses in non-fortress clusters. | High: Boss and tower-fortress requests dominate Gold replay opponents and Boss is the benchmark opponent; siege conversion is likely needed against stronger Legend defenses. |
| 3 | H3_conditional_defensive_tower_floor | When enemy Knight pressure is detected and own requested tower-site count is below a floor, force an emergency tower build/conversion instead of taking another economy/production action. | Raising a conditional tower floor under enemy-barracks/Knight pressure should reduce queen-destroyed losses without reducing HP-limit win rate; reject if QD losses do not fall or HP-limit economy/offense degrades. | High: queen-destroyed deaths are half of all losses (20/40), including all early deaths and a seat-1 concentration; stronger opponents pressure defense harder. |
| 4 | H4_dodge_move_wait_streak_budget | Limit consecutive MOVE or WAIT turns selected by threat-avoidance search (or force an economic/defensive action after a short budget) so the queen cannot spend long runs only repositioning. | A hard/soft streak budget should shorten MOVE/WAIT runs in loss-like traces and increase productive actions (mines/towers/train) without raising early deaths; reject if queen deaths or HP-limit losses rise. | Medium-high: strong across-game association with losses and both screen failures, though displacement can be a response to pressure rather than its sole cause. |
| 5 | H5_conditional_tower_repair_growth_cap | Cap repeat BUILD TOWER requests on already-requested tower sites above an armor/health threshold (or outside immediate threat), freeing turns for barracks/Giant/training while preserving initial tower creation. | Capping repeat repair/growth requests should cut TOWER requests while raising barracks/Giant/train actions and lowering enemy HP on maps where the cap binds; reject if defensive tower losses/QD deaths spike or enemy HP does not improve. | Medium: explains a large screen-7 action sink and opponent response, but is not a universal CR-005 loss correlate; needs conditional gating. |
| 6 | H6_hp_deficit_late_economy_cutoff | When own HP is below enemy HP after turn 180, halt new mine-build/growth requests and redirect the action to production/defense/offense. | Disabling new mine-build requests only in late HP-deficit states should raise late training/offense actions and convert some HP-limit losses without hurting economy when ahead; reject if own HP/enemy HP margin worsens or income collapse increases. | Medium: targets half of losses, but the mine-count association is modest and may partly reflect map/opponent style; keep gated and test separately from mine-expansion policy. |

### H1 · Maintain a second Knight barracks / ready producer floor (`H1_second_knight_barracks_floor`)

- **Single mechanism:** Require a second ready Knight barracks (rebuild/request it when the first is lost or when cash allows) instead of running a single-site training queue through mid/late game.
- **Evidence:** Telemetry losses request a mean 7.12 barracks BUILD orders vs 11.66 for clean wins; HP-limit losses mean 8 vs 11.58 for HP-limit wins.
- **Evidence:** Telemetry queen-destroyed losses average 6.25 barracks requests and 7.30 TRAIN commands vs 11.74 and 11.78 for enemy-queen-destroyed wins.
- **Evidence:** CR-005 Boss wins average 3 unique barracks sites and 16.50 TRAIN commands vs 1 site and 9 TRAIN commands in its Boss losses.
- **Evidence:** CR-008's live screen cut own TRAIN requests from 97 to 78 commands and site-ID requests 101 to 79; its late T181-250 site-ID requests fell 23 to 13.
- **Falsifiable prediction:** In paired simulator runs on the screen maps and reserved-style panel, forcing a second Knight barracks raises TRAIN commands/site IDs in loss-like games and reduces enemy HP or loss rate; if train counts do not rise or survival/HP worsens, reject this mechanism.
- **Proposed test:** One-factor ablation on top of 42109365: lower/remove the second-barracks income gate and hold a 2-barracks floor; compare paired W/D/L, HP-limit losses and enemy HP on same maps.
- **Expected impact:** High: addresses both telemetry loss modes and CR-008's observed single-site training collapse; directly scales pressure against stronger opponents.

### H2 · Lower Giant-barracks trigger / preserve Giant siege vs stacked towers (`H2_giant_siege_trigger_against_tower_walls`)

- **Single mechanism:** Request/build a Giant barracks and fund Giants at a lower enemy-tower threshold (e.g., two or more enemy tower sites/requests) instead of waiting for a high hostile/tower count.
- **Evidence:** All 8 Empress Boss streams are tower fortresses by request: 8 unique tower sites and 70.88 TOWER requests per game, with 0.46 of TOWER requests in revisit bursts; Boss requested 0 Giant/Archer barracks.
- **Evidence:** CR-005 Boss wins requested Giant barracks [4, 8] times vs [0, 0] in losses; their TRAIN commands were [17, 16] vs [9, 9].
- **Evidence:** CR-007's live screen cut own Giant-barracks requests 15 to 2 while enemy HP rose +59; in Boss pair 0 enemy HP rose +43 with Giant requests 4 to 0.
- **Evidence:** CR-008's losing screen pair 4 changed Giant requests 9 to 0 and enemy HP rose +38; across non-Boss streams, 16 of 34 were tower_fortress and 13 requested any Giant barracks.
- **Falsifiable prediction:** Lowering the Giant trigger should increase Giant-barracks requests and Giant TRAIN orders against Boss/tower-fortress streams and reduce enemy HP or tower-sites; reject if no enemy-HP reduction or if economy/survival regresses in non-fortress clusters.
- **Proposed test:** Single-factor sweep of the Giant trigger (hostile tower count and income gate) against Boss and tower_fortress segments, keeping opening and repair logic fixed.
- **Expected impact:** High: Boss and tower-fortress requests dominate Gold replay opponents and Boss is the benchmark opponent; siege conversion is likely needed against stronger Legend defenses.

### H3 · Conditional defensive tower floor / emergency conversion under pressure (`H3_conditional_defensive_tower_floor`)

- **Single mechanism:** When enemy Knight pressure is detected and own requested tower-site count is below a floor, force an emergency tower build/conversion instead of taking another economy/production action.
- **Evidence:** Telemetry losses split into 20 queen-destroyed deaths (mean 172.80 turns) and 20 HP-limit losses; queen-destroyed losses requested mean towers 37.60 vs 61.48 in enemy-queen-destroyed wins.
- **Evidence:** Queen-destroyed losses also show lower trains (7.30 vs 11.78) and longer MOVE streaks (19.35 vs 9.67), while mines are similar (48.05 vs 49.48).
- **Evidence:** The two early deaths (T<=100) requested only 7.50 towers and 13.50 mines on average, with max MOVE streak 25.50.
- **Evidence:** Opponent taxonomy includes 2 early_knight_rush streams (first barracks T<=4, >=10 barracks requests) and 7 high-economy streams that combine high mines and multi-barracks pressure. CR-005 baseline first tower median is 14.50 vs 16.50 for non-Boss opponents and 15.50 for Boss; the hypothesis is therefore conditional mid-game defense, not a later opening.
- **Falsifiable prediction:** Raising a conditional tower floor under enemy-barracks/Knight pressure should reduce queen-destroyed losses without reducing HP-limit win rate; reject if QD losses do not fall or HP-limit economy/offense degrades.
- **Proposed test:** Single-factor emergency tower-floor threshold test in the simulator and on recorded ranked-sample seeds, stratified by queen-destroyed vs HP-limit outcomes.
- **Expected impact:** High: queen-destroyed deaths are half of all losses (20/40), including all early deaths and a seat-1 concentration; stronger opponents pressure defense harder.

### H4 · Cap consecutive dodge MOVE/WAIT/search streaks (`H4_dodge_move_wait_streak_budget`)

- **Single mechanism:** Limit consecutive MOVE or WAIT turns selected by threat-avoidance search (or force an economic/defensive action after a short budget) so the queen cannot spend long runs only repositioning.
- **Evidence:** Across all losses, mean MOVE commands are 82.10 vs 58.42 for clean wins, and mean max MOVE streak 16.98 vs 11.47.
- **Evidence:** Queen-destroyed losses have max MOVE streak 19.35 vs 9.67 for QD wins; early deaths average streak 25.50.
- **Evidence:** CR-007 increased own WAIT commands 24 to 41 on screen; CR-008 increased own MOVE commands 655 to 752 while enemy HP rose +131.
- **Evidence:** Boss movement is high-request (0.65 move share; median commanded step 59.21) with zero WAIT commands, so movement budgets interact directly with how pressure is answered.
- **Falsifiable prediction:** A hard/soft streak budget should shorten MOVE/WAIT runs in loss-like traces and increase productive actions (mines/towers/train) without raising early deaths; reject if queen deaths or HP-limit losses rise.
- **Proposed test:** Single-factor budget on consecutive dodge moves/WAITs in the existing search policy, evaluated on the recorded loss traces and paired simulator screens; inspect both QD and HP-limit outcomes.
- **Expected impact:** Medium-high: strong across-game association with losses and both screen failures, though displacement can be a response to pressure rather than its sole cause.

### H5 · Conditional cap on repeat TOWER repair/growth requests (`H5_conditional_tower_repair_growth_cap`)

- **Single mechanism:** Cap repeat BUILD TOWER requests on already-requested tower sites above an armor/health threshold (or outside immediate threat), freeing turns for barracks/Giant/training while preserving initial tower creation.
- **Evidence:** CR-007 vs CR-005 on screen increased own TOWER requests 475 to 581 (+106), including +91 in T181-250; own WAIT rose 24 to 41 and enemy HP rose +59.
- **Evidence:** In CR-007 Boss pair 0, enemy HP rose +43 while own Giant requests changed by -4 (4 to 0) and TRAIN site IDs changed by -5; opponent TOWER requests rose +27 across screen 7 and +63 across screen 8.
- **Evidence:** CR-008 opponent towers rose +63 (with +59 in T121-180), while CR-008's own trains/site IDs fell 97->78 / 101->79.
- **Evidence:** Telemetry caution: HP-limit losses actually have fewer TOWER requests than HP-limit wins (67.90 vs 81.58), so a blanket repair cut is not supported; the change must be conditional on excess repair/growth or threat state.
- **Falsifiable prediction:** Capping repeat repair/growth requests should cut TOWER requests while raising barracks/Giant/train actions and lowering enemy HP on maps where the cap binds; reject if defensive tower losses/QD deaths spike or enemy HP does not improve.
- **Proposed test:** Single-factor cap on repeated TOWER commands per site/turn block, measured separately on CR-005 (where tower counts are lower in losses) and on CR-007-style repair-heavy trajectories.
- **Expected impact:** Medium: explains a large screen-7 action sink and opponent response, but is not a universal CR-005 loss correlate; needs conditional gating.

### H6 · Stop late mine growth/expansion when trailing in HP after T180 (`H6_hp_deficit_late_economy_cutoff`)

- **Single mechanism:** When own HP is below enemy HP after turn 180, halt new mine-build/growth requests and redirect the action to production/defense/offense.
- **Evidence:** HP-limit losses (all 250 turns, n=20) requested mean mines 84.95 vs 79.77 for HP-limit wins, moves 86.65 vs 73.77, and trains 12.95 vs 14.96.
- **Evidence:** CR-005 Boss losses requested more mines [86, 106] vs wins [71, 80], with fewer TRAIN commands ([9, 9] vs [17, 16]).
- **Evidence:** CR-008's screen reduced total mine requests 602->470 (-132; -61 in T181-250) but also lost +131 enemy HP margin; a cutoff must preserve/redirect training rather than simply starving the economy.
- **Evidence:** HP-limit losses are 20 of 40 losses and are concentrated in seat 0 ({'1': 4, '0': 16}), where towers are similar to wins but barracks/trains are lower.
- **Falsifiable prediction:** Disabling new mine-build requests only in late HP-deficit states should raise late training/offense actions and convert some HP-limit losses without hurting economy when ahead; reject if own HP/enemy HP margin worsens or income collapse increases.
- **Proposed test:** Single-factor late mine-build cutoff gated on own_hp < enemy_hp at T181, evaluated on HP-limit loss traces and paired screens; compare against a pure control with identical opening and training.
- **Expected impact:** Medium: targets half of losses, but the mine-count association is modest and may partly reflect map/opponent style; keep gated and test separately from mine-expansion policy.

## 6. Caveats

- Stdout commands cannot establish actual cash, accepted builds, completed training, or tower HP; all build/train/move quantities are requested-order counts unless explicitly telemetry. Repeated requests and retries are counted.
- Screen pairs are same-options/same-seat pairings but different game trajectories; opponent responses are reactive and truncated at each death. `enemy HP +59/+131` are terminal-score sums over eight pairs, not causal effects.
- Boss CR-005 win/loss contrast has n=4 on different maps (2W/2L); treat it as descriptive. Boss absence from `cr006_raw` and telemetry is a coverage fact, not evidence that Boss-like opponents are rare on ladder.
- Telemetry opponent ids are anonymized; the 6 opponent-fault wins (including a 1-turn game with enemy_score -1) are included in raw totals and excluded from the clean-win contrast. Telemetry losses have duration confounding; full-250-turn HP-limit contrasts are the fairest comparison.
- The ranked replay manifest's per-seat summary lists zero losses in both seats, disagreeing with the battle rows (25 seat-0 and 15 seat-1 losses); this report uses the rows.
- Private replay and telemetry inputs are kept outside Git; regenerate outputs with `python3 products/code_royale/experiments/cr010_wave1/forensics/analyze_gold.py --runs-dir <runs-directory>`.

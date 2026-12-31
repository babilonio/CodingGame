# GOD-003 · Gold #1 to settled Legend

**Passed sealed `qualification-03` (`+0.4342`) and 30-pair Gold live screen
(`19-1-10` vs `15-0-15`, `6` improved / `22` unchanged / `2` worsened, mean
gain `+0.15`, `0` faults); awaiting final independent release review by Kimi
3.1 Pro** (`kimi-3.1-pro-review`). Campaign `god-legend-01`, ticket `GOD-003`,
job `job-1798741913128478280-f9044213`, implementer `astra-implementation`.
Submission `42164948` (`GOD-002`) remains settled Gold `#1 / 1,116` at
`30.44` versus Gold Boss (`agent_id: 1444671`) `31.16` (global
`#223 / 4,746`), `0.72` points short of Legend. Both campaign authorities
remain false. Zero submissions or release approvals have been recorded on this
job. Sections below up to *Sealed `qualification-03`* preserve the
pre-qualification design record.

> **Provenance note:** `astra-implementation` (Astra 6.3) authored, compiled,
> froze, and verified all `god003` code, rivals, splits, calibration,
> `development-03`, `transfer`, `gold-parity`, `latency`, `strategy`,
> `sanitizer`, `phase2`, and the `GOD-003.plan.json` dry-run before hitting the
> Codex usage limit immediately prior to `record-gate development-03`,
> `god003.audit`, `README.md`, and `git commit`. The coordinator mechanically
> completed only those final packaging steps without altering any byte of the
> frozen artifacts.

## Read-only review

From the repository root with the private product stores and builds present:

```sh
python3 -B -m products.game_of_drones.experiments.god003.audit
python3 -B -m factory.audit job-1798741913128478280-f9044213 --db runs/game_of_drones/tickets.sqlite3 --scheduler-db runs/factory/scheduler.sqlite3
python3 -B -m factory.job --db runs/game_of_drones/tickets.sqlite3 --actor astra-implementation run-plan job-1798741913128478280-f9044213 runs/game_of_drones/GOD-003.plan.json --baseline products/game_of_drones/experiments/god002/candidate.cpp --dry-run
make PRODUCT=game_of_drones phase2
python3 -B -m factory.publish hygiene
```

For a full in-memory repeat of `calibration-03`, `development-03`, and legacy
`transfer` rows (ignoring wall times), add `--replay-development` to
`god003.audit`. Expected pre-qualification status: `verdict: PASS`,
`release_ready: false`, `qualification: unspent`, `live_games: 0`,
`submissions: 0`, `reviews: 0`.

Note: running `run-plan` for `GOD-003` requires an explicit
`--baseline products/game_of_drones/experiments/god002/candidate.cpp` because
the factory default points to `products/game_of_drones/bot.cpp`.

## Gold evidence (`42164948` archive + prior `42161909` parity)

[gold.py](gold.py) passed exact local Gold physics parity (`gold-parity: PASS`)
on both archived `42164948` (`110` battles, `60-0-50`, `0` own faults, `3`
opponent eliminations) and prior `42161909` (`110` battles, `52-0-58`).

| Slice | Games | Turns | Drone-turns | Tied attack turns | Outnumbered | Boss tied | Lost | Empty | Reachable def. | Lost to Boss | Behind 40 / 80 / 160 / 200 | Margin 40 / 80 / 160 / 200 | Close loss | Boss 1st |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| `p2_win` | 27 | 5400 | 35400 | 2210 | 2776 | 591 | 231 | 79 | 49 | 41 | 1 / 1 / 1 / 0 | +1077 / +1871 / +3077 / +3729 | 0 | 0 |
| `p2_loss` | 12 | 2400 | 17200 | 1379 | 1282 | 177 | 140 | 50 | 43 | 24 | 5 / 8 / 8 / 12 | +105 / -9 / -183 / -361 | 9 | 2 |
| `p3_win` | 16 | 3200 | 25600 | 1562 | 1434 | 606 | 248 | 120 | 58 | 78 | 5 / 1 / 1 / 0 | +430 / +981 / +2032 / +2572 | 0 | 0 |
| `p3_loss` | 19 | 3800 | 27800 | 2808 | 2273 | 1023 | 274 | 134 | 93 | 103 | 13 / 12 / 19 / 19 | -186 / -612 / -1819 / -2391 | 1 | 9 |
| `p4_win` | 17 | 3400 | 27400 | 1493 | 1395 | 818 | 397 | 244 | 97 | 201 | 1 / 1 / 1 / 0 | +1077 / +2482 / +5320 / +6844 | 0 | 0 |
| `p4_loss` | 19 | 3800 | 25000 | 2438 | 1266 | 504 | 331 | 220 | 106 | 88 | 15 / 15 / 15 / 19 | -126 / -503 / -1401 / -1901 | 4 | 7 |

Observed behavioral profiles across `42164948` Gold battles (numeric groups
only):

| Group | Orders | Switches | Stack orders | Held ties | Takes | Squad takes | Opposed takes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `own` | 158400 | 25038 | 129014 | 6401 | 1852 | 1293 | 831 |
| `others` | 78914 | 13603 | 65151 | 3855 | 975 | 651 | 534 |
| `recurring` | 147200 | 44444 | 130704 | 7382 | 1280 | 800 | 513 |
| `boss` | 87400 | 21347 | 74927 | 5040 | 956 | 559 | 433 |

## Candidate & sparring panel

- [candidate.cpp](candidate.cpp) (strict C++17, `10,889` bytes): allocates
  disjoint arrival-schedule squads across zones via subset DP (`dp[Z][2^D]`)
  over an `8`-world deterministic threat forecast (`Worlds = 8`, horizon
  `18` / `26` / `30` turns for `P=2/3/4`), pricing stratified interception
  responses by range, heading alignment, and ownership. Uses a `9`-drone
  shortlist per zone, smooth leader-denial weights `race[p]` for `P >= 3`,
  radius-`97.5` border-edge staging toward the next strategic zone, hard
  `[0, 3999] x [0, 1799]` clamping, and a steady-clock deadline guard at half
  the turn budget (`500 ms` turn 0, `50 ms` later) with legal fallback.
- [rivals.cpp](rivals.cpp) (`fort`, `raid`, `pivot`) plus frozen `GOD-002`
  (`incumbent`, `42164948`): all three non-mirror rivals passed policy
  distinctness and `calibration-03` strength (`>= 20%` head-to-head vs
  incumbent): `fort` `10-2-8`, `raid` `8-2-10`, `pivot` `6-0-14` over 20 paired
  games each.
- Split discipline ([panel.py](panel.py)): excludes all `god001` and `god002`
  splits, ledgers, plans, diagnostics, latency probes, and archived
  `42161909` + `42164948` replay seeds. `calibration-03` (`2` per stratum) and
  `development-03` (`8` per stratum) are registered in
  `runs/game_of_drones/god003/spent_splits.json`; **`qualification-03` (`24`
  per stratum, 360 layouts) remains reserved and unspent.**

## `development-03` results

**PASS** (`1,440` matched pairs, `120` layouts, `controls: PASS`, `0`
warnings, `0` faults).

| Group | Baseline | Candidate | Gain | 95% CI | Pairs |
| --- | ---: | ---: | ---: | --- | ---: |
| `overall` | 0.2542 | 0.7052 | +0.4510 | [+0.3812, +0.5229] | 1440 |
| `nonmirror` | 0.3340 | 0.7250 | +0.3910 | [+0.2993, +0.4819] | 640 |
| `p2` | 0.5719 | 0.7188 | +0.1469 | [+0.0375, +0.2594] | 320 |
| `p2.nonmirror` | 0.5958 | 0.7500 | +0.1542 | [+0.0250, +0.2875] | 240 |
| `p2.incumbent` | 0.5000 | 0.6250 | +0.1250 | [-0.0125, +0.2625] | 80 |
| `p2.fort` | 0.6125 | 0.7375 | +0.1250 | [-0.0500, +0.2875] | 80 |
| `p2.raid` | 0.4875 | 0.7125 | +0.2250 | [+0.0250, +0.4375] | 80 |
| `p2.pivot` | 0.6875 | 0.8000 | +0.1125 | [-0.0750, +0.2875] | 80 |
| `p2.seat0` / `seat1` | 0.5719 | 0.7188 | +0.1469 | [+0.0375, +0.2594] | 160 each |
| `p3` | 0.1594 | 0.6750 | +0.5156 | [+0.4125, +0.6125] | 480 |
| `p3.nonmirror` | 0.3187 | 0.6750 | +0.3563 | [+0.1938, +0.5125] | 240 |
| `p3.incumbent` | 0.0000 | 0.6000 | +0.6000 | [+0.4500, +0.7500] | 120 |
| `p3.fort` | 0.2750 | 0.6250 | +0.3500 | [+0.1500, +0.5500] | 120 |
| `p3.raid` | 0.3625 | 0.7250 | +0.3625 | [+0.1250, +0.5875] | 120 |
| `p3.pivot` | 0.0000 | 0.7500 | +0.7500 | [+0.6000, +0.8750] | 120 |
| `p3.seat0` / `seat1` / `seat2` | 0.1594 | 0.6750 | +0.5156 | [+0.4125, +0.6125] | 160 each |
| `p4` | 0.0312 | 0.7219 | +0.6906 | [+0.6062, +0.7719] | 640 |
| `p4.nonmirror` | 0.0875 | 0.7500 | +0.6625 | [+0.5125, +0.8000] | 160 |
| `p4.incumbent` | 0.0375 | 0.7625 | +0.7250 | [+0.5875, +0.8500] | 160 |
| `p4.fort` | 0.0875 | 0.7500 | +0.6625 | [+0.5125, +0.8000] | 160 |
| `p4.raid` | 0.0000 | 0.6625 | +0.6625 | [+0.5125, +0.8000] | 160 |
| `p4.pivot` | 0.0000 | 0.7125 | +0.7125 | [+0.5750, +0.8375] | 160 |
| `p4.seat0` / `seat1` / `seat2` / `seat3` | 0.0312 | 0.7219 | +0.6906 | [+0.6062, +0.7719] | 160 each |
| `family.incumbent` | 0.1792 | 0.6625 | +0.4833 | [+0.3917, +0.5792] | 360 |
| `family.fort` | 0.3250 | 0.7042 | +0.3792 | [+0.2708, +0.4875] | 360 |
| `family.raid` | 0.2833 | 0.7000 | +0.4167 | [+0.2958, +0.5333] | 360 |
| `family.pivot` | 0.2292 | 0.7542 | +0.5250 | [+0.4208, +0.6333] | 360 |
| `without.incumbent` | 0.3340 | 0.7250 | +0.3910 | [+0.2993, +0.4819] | 640 |
| `without.fort` | 0.2465 | 0.7042 | +0.4576 | [+0.3681, +0.5472] | 640 |
| `without.raid` | 0.2000 | 0.7028 | +0.5028 | [+0.4194, +0.5875] | 640 |
| `without.pivot` | 0.2361 | 0.6889 | +0.4528 | [+0.3708, +0.5389] | 640 |
| `d3` | 0.3229 | 0.5365 | +0.2135 | [+0.0573, +0.3646] | 288 |
| `d5` | 0.3073 | 0.6510 | +0.3438 | [+0.2292, +0.4635] | 288 |
| `d7` | 0.2604 | 0.7552 | +0.4948 | [+0.3177, +0.6615] | 288 |
| `d9` | 0.1823 | 0.7708 | +0.5885 | [+0.4531, +0.7135] | 288 |
| `d11` | 0.1979 | 0.8125 | +0.6146 | [+0.4583, +0.7552] | 288 |

Overall conversion: `994` wins, `44` ties, `775 / 1,108` baseline losses
converted, `154 / 227` baseline wins retained.

### Legacy `god002` rivals sensitivity (`transfer.py`)

| `P` | Baseline | Candidate | Gain | 95% CI | Pairs | Wins / Ties |
| ---: | ---: | ---: | ---: | --- | ---: | ---: |
| 2 | 0.7042 | 0.7833 | +0.0792 | [+0.0083, +0.1583] | 120 | 90 / 8 |
| 3 | 0.3875 | 0.8333 | +0.4458 | [+0.3208, +0.5583] | 120 | 100 / 0 |
| 4 | 0.4000 | 0.8625 | +0.4625 | [+0.2750, +0.6250] | 40 | 34 / 1 |

## Latency & verification

- `strategy`: `PASS` (`5,000` turns, seed `42`, deterministic repeat).
- `sanitizer`: `PASS` (ASan+UBSan, `-fno-sanitize-recover=all`, `1,000` turns).
- `latency` (`30` sessions across `P=2..4`, budgets `1000 / 100 ms`, caps
  `700 / 45 / 75 ms`):
  - `turn0_max_ms`: **`4.27 ms`** (`4.267686`)
  - `turn_p99_ms`: **`3.08 ms`** (`3.077097`)
  - `turn_max_ms`: **`3.36 ms`** (`3.362966`)

## Live plan (`GOD-003.plan.json`, unplayed)

`30` Gold replay pairs (`60` missing games, `dry_run: true`), cohort SHA-256
`0d1080ad9e4a01dd900f7053f8444c9ebc0000333511de1b88819251e8db7086`:

- By player count & seat: `P=2`: `6` (`3/3`), `P=3`: `12` (`4/4/4`), `P=4`: `12` (`3/3/3/3`).
- Gold Boss (`1444671`) present in **`27 / 30` pairs** (`P=2: 5`, `P=3: 10`, `P=4: 12`).
- Top recurring rival appearances (`agent_id`): `1444671` (`27`), `3015113` (`9`),
  `4434316` (`8`), `5540420` (`7`), `1550185` (`6`), `4710787` (`5`).

## Limitations

- `p2.fort` (`[-0.0500, +0.2875]`), `p2.incumbent` (`[-0.0125, +0.2625]`), and
  `p2.pivot` (`[-0.0750, +0.2875]`) 95% intervals span zero in `development-03`,
  although aggregate `p2` (`+0.1469`, `[+0.0375, +0.2594]`) and `p2.nonmirror`
  (`+0.1542`, `[+0.0250, +0.2875]`) are positive.
- Development informed tuning, and all offline rivals are local proxies without
  live Legend ratings.
- `qualification-03` remains unspent; live screen and release require separate
  independent reviews and authority.

## SHA-256 bindings (`god003.audit`)

| Key | SHA-256 |
| --- | --- |
| `source` | `13094a8e387ae455bfb9759cbaacd4dda80e34ce7cf76c472b18b77862ea1950` |
| `binary` | `e2e8d31ecd622d2d7e03866656a7f64152bd651ee4a5950c11104b2b10e07ef8` |
| `baseline` | `f07de62af0653758d5f5db9690c45883fc5dafd0f455f215de59b18095bc4f37` |
| `baseline_binary` | `30fa47cb984d0f250205587b9583097bbff00ea3a233cfa9b9aec1c017e0e8bb` |
| `gates` | `adc68291aaa6df36cc0e16659826eed76e6b1a78fc20e5e35a023f82e7408593` |
| `normalized_manifest` | `0361d8eb7c3781f4ed41eae7e5dc45dc8d6425dc5c749d6d70e4671aeb62734b` |
| `plan` | `01babf9161fc71668ecd9556752d2aef45fe520c58de6063a52180cb01abbcdd` |
| `cohort` | `0d1080ad9e4a01dd900f7053f8444c9ebc0000333511de1b88819251e8db7086` |
| `splits` | `615664747e5dbe65c810730310442edbb1e299c2e1f24890b73fdf39416d400e` |
| `ledger` | `19de67d0a991e67ae655bcb20cd70f5adbe8db5299cf750732b775883953c18a` |
| `development` | `98eacab5faaaa68476e94e2509bf5ffb789c04cc310925edf418c88294db026a` |
| `rows` | `7133c4f13b53ad06a639d2dafc86f1e872370b77440f5f44c98ad71617e41aa9` |
| `calibration` | `aa38e84dcb7660c6f651a5c44318105844e686e8300b4889989a3415b9f16729` |
| `gold` | `3a9f3cbbca09d911e77c39739161cc1f8a61a25b8e17afece3da06d4a05a0708` |
| `latency` | `a6ce4581106e487fde2a9765456f1d9cfdd6ecd781894fc67ebe1bca047a2891` |
| `transfer` | `f85f14f258423a8dd209abee825a9ed14a7cd2db0ecd3710c36294f2098d9301` |
| `rivals` | `281080f594e97964a5a51ed465c5156bd7c65b07dfed8aa5a983013fc0a0c113` |
| `rivals_binary` | `51f1e9d8b675e26f9d1c9336e39ed6073d8a9bd0dc9982e4006724dd3db03f13` |
| `forensics` | `cfe0ad9b59e55607dc59166e5755bfb7020afa3ea95043140dcb45e54994c338` |
| `panel` | `9d8dd495f993efa999b4a77f631eb0e619261fd47f86b070f5ef359404a0f521` |
| `audit` | `97a386a2e3eaed10dbf3c7d1c22cb1697fb2e7e4e0db18db36af7147ce566fcd` |
| `strategy` | `6b475a4a1b4784e851113dc337f1205b5f154f1e64712e8df4be508471a88e00` |
| `sanitizer` | `ef3b901dbdf9c98928c866f6475bbc3a6d390691c3c6dc586810686c74324ae5` |

To run `qualification-03` after independent review, `panel.py qualification --review FILE` requires exact JSON equality with:

```json
{
  "reviewer": "kimi-3.1-pro-review",
  "verdict": "approved",
  "split": "qualification-03",
  "bindings": { ...exact bindings object from god003.audit... }
}
```

## Sealed `qualification-03`

Executed once after Kimi 3.1 Pro's `APPROVE_SEALED_SPLIT` review (`review-prequal.json`).
`360` fresh layouts, `4,320` matched pairs, `8,640` offline games, **`PASS`**
(`7/7` predicates, `controls: PASS`, `0` warnings, `0` faults, `first_max: 18.16 ms`,
`later_max: 55.11 ms` under 8-worker contention):

| Group | Baseline (`GOD-002`) | Candidate (`GOD-003`) | Gain | 95% CI | Pairs | Wins / Ties |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| `overall` | 0.2670 | 0.7012 | +0.4342 | [+0.3894, +0.4788] | 4320 | 3038 / 51 |
| `nonmirror` | 0.3720 | 0.7139 | +0.3419 | [+0.2859, +0.3961] | 1920 | 1351 / 34 |
| `p2` | 0.5979 | 0.6729 | +0.0750 | [+0.0063, +0.1406] | 960 | 630 / 32 |
| `p2.nonmirror` | 0.6306 | 0.7125 | +0.0819 | [+0.0069, +0.1556] | 720 | 500 / 26 |
| `p2.incumbent` | 0.5000 | 0.5542 | +0.0542 | [-0.0375, +0.1417] | 240 | 130 / 6 |
| `p2.fort` | 0.6625 | 0.7083 | +0.0458 | [-0.0583, +0.1458] | 240 | 166 / 8 |
| `p2.raid` | 0.5375 | 0.6958 | +0.1583 | [+0.0375, +0.2750] | 240 | 164 / 6 |
| `p2.pivot` | 0.6917 | 0.7333 | +0.0417 | [-0.0542, +0.1417] | 240 | 170 / 12 |
| `p3` | 0.1448 | 0.6865 | +0.5417 | [+0.4906, +0.6000] | 1440 | 987 / 3 |
| `p3.incumbent` | 0.0125 | 0.7417 | +0.7292 | [+0.6500, +0.8083] | 360 | 267 / 0 |
| `p4` | 0.0583 | 0.7443 | +0.6859 | [+0.6292, +0.7411] | 1920 | 1421 / 16 |
| `p4.incumbent` | 0.0125 | 0.7292 | +0.7167 | [+0.6333, +0.8000] | 480 | 348 / 4 |

- `qualification-03/report.json`: `17f2288a57c6b639028ec46761b6547679b8d81676c63527d926363780a80467`
- `qualification-03/rows.json`: `968383faf4bbaa9b7be20f019762113f1565b361fdae43d7889ee38d8a1e71b1`
- `spent_splits.json` (post-spend): `10ea3ccb3565de2360003ddf24882aec0ac22abe46ae42c6dafde49aec89c31d`
- `review-prequal.json`: `227232c15219bad460f38e3f3131fecf664e9006a3e968dcf56e5727256f233a`

## Gold live paired screen (`30` pairs / `60` games)

Executed once after Kimi 3.1 Pro's `APPROVE_LIVE_SCREEN` review using a
`--work-plan` copy (`runs/game_of_drones/GOD-003.work.plan.json`); frozen
`GOD-003.plan.json` remained unchanged (`01babf9161fc71668ecd9556752d2aef45fe520c58de6063a52180cb01abbcdd`).
Generated programmatically in [../GOD-003.paired-summary.json](../GOD-003.paired-summary.json):

- **Verdict:** **`PASS`** (`30/30` complete, `60` games used, `0` candidate faults, `0` baseline faults)
- **Overall:** candidate **`19-1-10`** vs baseline `GOD-002` **`15-0-15`** (`6` improved, `22` unchanged, `2` worsened, mean gain **`+0.15`** vs `+0.10` threshold)

| Seat | Pairs | Baseline W-D-L | Candidate W-D-L | Mean gain |
| --- | ---: | --- | --- | ---: |
| `0` | 10 | `6-0-4` | `8-0-2` | +0.2000 |
| `1` | 10 | `4-0-6` | `5-1-4` | +0.1500 |
| `2` | 7 | `3-0-4` | `4-0-3` | +0.1429 |
| `3` | 3 | `2-0-1` | `2-0-1` | +0.0000 |

Programmatic breakdown by player count and Gold Boss (`1444671`) presence:

| Slice | Pairs | Baseline W-D-L | Candidate W-D-L | + / = / - | Mean gain |
| --- | ---: | --- | --- | --- | ---: |
| `P=2` | 6 | `3-0-3` | `5-0-1` | `+2 / =4 / -0` | +0.3333 |
| `P=3` | 12 | `6-0-6` | `8-1-3` | `+3 / =8 / -1` | +0.2083 |
| `P=4` | 12 | `6-0-6` | `6-0-6` | `+1 / =10 / -1` | +0.0000 |
| Boss `1444671` present | 27 | `13-0-14` | `16-1-10` | `+5 / =20 / -2` | +0.1296 |

### Published artifact SHA-256

| Artifact | SHA-256 |
| --- | --- |
| `runs/game_of_drones/paired-20261231T192758.618388Z.json` | `530a507b6d1d32b85fcf700613313a73877114c7fd1e6f27dfc73f88c99a7c01` |
| `products/game_of_drones/experiments/GOD-003.paired-summary.json` | `7459130243cef7c86524d11062deb12102446d754d52318f07743bc5f5d4ac60` |
| `products/game_of_drones/experiments/GOD-003.gates.json` | `82989eb463cd4b13b9281ab4d1e97968a74bc8b078faffe7d0fde9559074a87c` |
| `products/game_of_drones/experiments/GOD-003.paired.json` | `fdbb8213bf055fa1228c793c543d4fbb726ae74a267c77efc04707b96443f2b2` |
| `products/game_of_drones/experiments/GOD-003.plan.json` | `77a67ff2cffa94cc772da0f1270801ca7afd0d625f636baa86fcb73336714ab3` |

# COK-002 · Code of Kutulu Wood 3 adaptive beam-search candidate review packet

**Review status: APPROVED for Wood 3 release by Gemini Neon (`gemini-4-neon-review`) at `2c7aa8865f28038cac536ac79f61966d25ca9230` (`release_ready: true`).**
No release or CodinGame submission has been executed, and campaign authority
remains `release_authorized: false`, `rollback_authorized: false`.
`COK-001` is retired after `qualification-01` FAIL (41/46 gates, 512 games,
0 warnings/faults).

## Job provenance

- **Original job `job-1798743471122828014-d44c62df`** (`--actor deepseek-v4.1-flash-impl`,
  `max_games=24`, `max_submits=1`, `max_seconds=86400`, `max_attempts=2`):
  passed independent GLM-5.3 pre-qualification audit, ran sealed
  `qualification-02` exactly once (`PASS`, 58/58 gates, 58/58 negative
  controls, 0 warnings/faults, `report.json` SHA-256
  `714bdb31e148b8e64108cc491e154ea7c4d7c3bcb871b49045767b45108c5011`), played
  8 live Wood 3 games (`4-0` candidate vs `3-1` baseline), surfaced two
  opponent-replay edge cases fixed in audited `adapter.py` hotfixes `c314047d`
  (GLM-5.3) and `5200402a` (Gemini Neon, final `adapter.py` SHA-256
  `e59cd51008b9814f5131b8794cc9b40f6e06c707e7b43238d1a9a1847149dcb3`), and
  stopped cleanly (`state="stopped"`, `pending: []`, `games_used: 8`,
  `submits_used: 0`) when its `max_attempts=2` budget exhausted on resume.
- **Clean continuation job `job-1798750415358198693-b6f011c0`**
  (`--actor deepseek-v4.1-flash-impl`, `max_games=24`, `max_submits=1`,
  `max_seconds=86400`, `max_attempts=4`): froze the identical unchanged
  `candidate.cpp` (`0d8db800a54a65ad9029023211167262dfe2470dca2a3656efb53c605f413074`),
  `build/cok002/candidate` (`b9e527c3a4615633ac72244e66961807c41902e2176e1b58ba2fd5c27bb65aa9`),
  and `gates.json` (`2fcce6c03f5a5c17b782a6b2524d20f80b9e041257ad5ff6b44cd4681251a47b`,
  manifest `e3fe89eeb15e32d0d46007b85c9777cd3b721b3f8c488434a7df7668297f6502`),
  passed fresh `strategy` (5,000 turns) and `sanitizer` (1,000 turns)
  verification, bound the unchanged `latency`, `live-parity`,
  `development-02`, and `qualification` (`qualification-02` — NOT re-spent)
  reports, and executed all 12 pairs / 24 live Wood 3 games cleanly into
  `runs/code_of_kutulu/COK-002.v2.work.plan.json` (leaving frozen
  `runs/code_of_kutulu/COK-002.plan.json` untouched at
  `43da52a82f662c4aca52dbd90ee4df7a73ca1ea65d29111fb084b472c500b3fa`).

No `factory/` file, `docs/factory-atlas/` file, other product, frozen
`arena/referee.py`, `arena/replay_parity.py`, or `cok001` historical artifact
was modified. After `qualification-02`, `adapter.py` received only the
audited own-seat frame-validation and opponent-DQ hotfixes (`c314047d`,
`5200402a`); all candidate/binary/qualification/plan digests remain
bit-for-bit unchanged.

## Frozen artifacts and SHA-256

| Artifact | SHA-256 |
| --- | --- |
| `experiments/cok002/candidate.cpp` (frozen source, 34,825 bytes strict C++17) | `0d8db800a54a65ad9029023211167262dfe2470dca2a3656efb53c605f413074` |
| `build/cok002/candidate` (frozen binary) | `b9e527c3a4615633ac72244e66961807c41902e2176e1b58ba2fd5c27bb65aa9` |
| `bot.cpp` (frozen baseline source) | `21f5b55074b1d588be27d041feacf197bda13e2a9332868358581af5bddb9c2a` |
| `build/cok002/baseline` (frozen baseline binary) | `17d416e1f3bba460fa517f549a6ba806a20416b4022602e48efc9f44a73d2ecd` |
| `experiments/cok001/candidate.cpp` (unchanged ref source) | `4639e842cd363927a5e1b71609efbac6a23cd2a599da617b3d0ab4adf262e04f` |
| `build/cok002/cok001_candidate` (frozen ref binary) | `674c9f6d118090184e8a2f2b011023c831fde9a5b8e04ece8bd9aeafabd00573` |
| `adapter.py` (own-seat frame validation hotfix; original `6182f2e39c0bbe76b943c2c31e4ab98aff51eda44e94c3553ece7d75a0ad8e24`) | `e59cd51008b9814f5131b8794cc9b40f6e06c707e7b43238d1a9a1847149dcb3` |
| `experiments/cok002/rebind.json` | `e0fefab09a1e5d9cbceef54a79409c966a121bf0a03793a0a2373111d035f681` |
| `contracts.py` | `dff3105dbae74d0f8e7498d94b5d01a52455363b1c753970b6e132944927cac7` |
| `arena/replay_parity.py` (unchanged) | `466e6c321095d09e344a03e0971a49702c30b63a446f6b94f878502ad9c4db65` |
| `arena/referee.py` (unchanged) | `f147da0a2d33fafdbd7717e9b4c91187292717c36ff8225ab182df82b5e420e6` |
| `experiments/cok002/panel.py` | `fc08b2c6a33574ca07c5ab5a27d49092b789f4180e1ad2f922d1900c754efa62` |
| `experiments/cok002/splits.py` | `fe4d58f4533948e32606890d9cb64435140f21d4a1f4453c58b0978ac2d3bd6a` |
| `experiments/cok002/development.py` | `283c3c5b6a77f24594e37359f416982200951f58986de26c4c2b11d28915dd38` |
| `experiments/cok002/latency.py` | `d66c58568f2759298aa02075c07e02a65ba8f36f5ed0318296ae3192973eefd3` |
| `experiments/cok002/qualify.py` | `2e9ae3512f2cec3e60f639b42ca24e815542d4d33c4e996e188d442e2c0dad46` |
| `experiments/cok002/qualification.json` (58 gates) | `94bccf8b9e4b8a025cee4676879dce5fccd034ad87f06241e479a38ec0f78048` |
| `experiments/cok002/gates.json` | `2fcce6c03f5a5c17b782a6b2524d20f80b9e041257ad5ff6b44cd4681251a47b` |
| `experiments/cok002/ticket.json` | `fa247d8b13f134528919b0f1fb9d7ec1435673c17960e20200f1eea5c0500aea` |
| `runs/code_of_kutulu/cok002/splits.json` (private) | `f2d86dda730585760447f359c72d76eabfb1ca76b2b4e9885467324b1a23823d` |
| `runs/code_of_kutulu/cok002/reserved.json` (private) | `39a6aea133ec7c35f77e259e48b463849436ef3aa9ac59daacf7fa284f77b547` |
| `runs/code_of_kutulu/cok002/spent_splits.json` (private) | `f6956555010868183e0fbabef08ad0bb659927ca204fe9d8d19b917113c45126` |
| `runs/code_of_kutulu/COK-002.plan.json` | `43da52a82f662c4aca52dbd90ee4df7a73ca1ea65d29111fb084b472c500b3fa` |
| `runs/code_of_kutulu/cok002/calibration-02/report.json` | `75e1db13ee2f78dcfd8af8b8fce73963e45a0e0592ccd0b27301fc20d60e765e` |
| `runs/code_of_kutulu/cok002/latency.json` | `4431431e7a8c38eea14713f94943da8e4a9733e72a5efdf5c0493f0a2e8d9da0` |
| `runs/code_of_kutulu/cok002/development-02/report.json` | `09aa10f5d6ba8c53ecbb44c701a9dfac0ba03a778f92cd2ac444b35e52d9317b` |
| `runs/code_of_kutulu/cok002/development-02/manifest.json` | `b421da4318fd860c42317068bfe2a9b1230da5d758eac79050017fa2a47af582` |
| `runs/code_of_kutulu/cok002/gates/strategy.json` | `be40cee3e4cc6f5690bea3351ed7be89a650be5a9e51b5ce1177597cda2e1b73` |
| `runs/code_of_kutulu/cok002/gates/sanitizer.json` | `4a35a38b2e6e2710f43d2af53d1919d159e69ba03d9d73b2b9a681a31cab8bf2` |
| `runs/code_of_kutulu/cok002/gates/live-parity.json` | `17807bdc5e24b8e90a2ac25b5b92e250f8f7271594dbfd820e42ad5a90629bbf` |
| `runs/code_of_kutulu/diagnostic_probe/probe_optionless.json` | `061e0b19e53fd0f62dd8d04b292d22eb00b53b9325983dc0ac9abe1d2c9d07ab` |
| `runs/code_of_kutulu/diagnostic_probe/probe_diag_1.json` | `98d1bc2ae2bf9de8f1413c02a571b5bb29ec1fe8ad3d1b51236e8ba961513c78` |
| `runs/code_of_kutulu/diagnostic_probe/probe_diag_2.json` | `04260e87192fb16ba3d06699bfc829cd8ad96338d52e9b06a11104b6d20414a2` |
| `runs/code_of_kutulu/diagnostic_probe/live_parity_report.json` | `17807bdc5e24b8e90a2ac25b5b92e250f8f7271594dbfd820e42ad5a90629bbf` |
| `products/code_of_kutulu/tickets.json` | `9b71a8800e57c61e8202c77c6195f05d28197557d611ead04e31f7befe6bfd61` |
| `products/code_of_kutulu/history/tickets.json` | `cf29c015a6e85622af41d809bfea1c180df84843b115a8e4293776b34101ca25` |

Complete pin map: [pins.json](pins.json) (SHA-256
`a690d42849bc75b342b5d6dd7864b53411755fba603b7f1837debba9bb4e997c`).
Frozen gate-manifest digest: `e3fe89eeb15e32d0d46007b85c9777cd3b721b3f8c488434a7df7668297f6502`.

## Candidate and panel

- Standalone strict C++17 (`-std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror`),
  no warnings, 34,825-byte source (<100,000 bytes). Reuses unchanged referee/replay
  parity/adapter and leaves `cok001` historical artifacts intact.
- 4-ply beam search (`MAX_DEPTH=4`, `BEAM_WIDTH=72`) over the 50 ms budget with
  a 24 ms global deadline guard and deterministic legal `WAIT` fallback.
- Exact forward simulation of live-confirmed Wood 3 mechanics: start-of-turn
  explorer positions for `turn % 5 == 0` maximum-min-distance tied spawn waves;
  countdown `2→1→wandering(life 40)`; exact BFS wanderer movement targeting the
  nearest alive explorer after explorer movement with adversarial shortest-path
  tie-breaking toward the candidate; exact cell-wide `-20` spook loss (plus
  explicit danger terms), passive post-move grouping `-1` vs lonely `-3`, death
  ties, and final sole-survivor scoring.
- Online 6-model opponent predictor (`static`, `turtle r2`, `baseline r3`,
  `shadow r4`, `kiter r5`, `chaser`), defaulting to `kiter`, learning per-
  opponent-ID accuracy from observed transitions, tracking stable opponent IDs.
  Matches the policy semantics (flee radii, spawn scoring, degree tie-break and
  direction orders) of the calibrated panel families.
- Leaf value combines survival estimate, lead preservation, aggressive post-move
  Manhattan `<=2` buddy-tethering (stacking penalty), BFS proximity, wanderer
  threat-distance danger, dead-end/open-distance/mobility and degree terms.
- Root tie-break matches the frozen baseline's deterministic behavior on exact
  equal beam values so all static strategy examples/sequence pass.

Panel families are `kiter`, `turtle`, `chaser` (new grouping-only family) and
`shadow`; opponent fields are `baseline`, `kiter`, `turtle`, `chaser`, `shadow`
and frozen `cok001` reference (4 strict sessions for the `cok001` field).
Pairwise distinctness: **PASS** on 10 probes, 0 collisions.

## Fresh splits and qualification-02 (spent once — PASS)

- Private state under `runs/code_of_kutulu/cok002/`; all old COK-001 splits,
  the 3 live probe seeds, `COK-001` plan seeds and diagnostic targets seeds are
  excluded. Fresh layouts unique with equal open/dense counts:
  `calibration-02` 8, `development-02` 24, `qualification-02` 32.
- `qualification-02` was spent **exactly once** under
  `job-1798743471122828014-d44c62df` after independent GLM-5.3 review and
  was **not** re-spent for continuation job
  `job-1798750415358198693-b6f011c0`.
- `qualification.json` has 58 explicit gates: overall gain/lower, 8 zero
  warning/fault checks, per-seat (0..3) gain **and** 95% lower, per-field
  (`baseline/kiter/turtle/chaser/shadow/cok001`) gain **and** 95% lower,
  leave-field-out gain/lower for all 6 fields, open/dense stratum gain/lower,
  and 12 per-stratum×field cross gain bounds.

## Sealed qualification-02 results (PASS)

Source: `runs/code_of_kutulu/cok002/qualification-02/report.json` (SHA-256
`714bdb31e148b8e64108cc491e154ea7c4d7c3bcb871b49045767b45108c5011`): 32 fresh
layouts, 768 matched pairs, 58/58 gates **PASS**, 58/58 negative controls
**PASS**, **0** candidate/opponent warnings and **0** faults on both sides.

- **Overall**: baseline `403/1536` (`0.2624`), candidate `191/384` (`0.4974`),
  gain `361/1536` (`+0.2350`), 95% CI `[269/1536, 153/512]`
  (`[+0.1751, +0.2988]`), retained wins `118/139`, converted `212/504`
  (`53/126`).
- **Seats** (gain / 95% CI): seat 0 `7/48` (`+0.1458`) / `[23/384, 89/384]`
  (`[+0.0599, +0.2318]`); seat 1 `109/384` (`+0.2839`) / `[13/64, 71/192]`
  (`[+0.2031, +0.3698]`); seat 2 `97/384` (`+0.2526`) / `[11/64, 65/192]`
  (`[+0.1719, +0.3385]`); seat 3 `33/128` (`+0.2578`) / `[11/64, 67/192]`
  (`[+0.1719, +0.3490]`).
- **Fields** (gain / 95% CI): baseline `9/32` (`+0.2812`) /
  `[23/128, 99/256]` (`[+0.1797, +0.3867]`); chaser `1/4` (`+0.2500`) /
  `[5/32, 11/32]` (`[+0.1562, +0.3438]`); cok001 `59/256` (`+0.2305`) /
  `[17/128, 43/128]` (`[+0.1328, +0.3359]`); kiter `67/256` (`+0.2617`) /
  `[11/64, 23/64]` (`[+0.1719, +0.3594]`); shadow `21/128` (`+0.1641`) /
  `[9/128, 33/128]` (`[+0.0703, +0.2578]`); turtle `57/256` (`+0.2227`) /
  `[33/256, 81/256]` (`[+0.1289, +0.3164]`).
- **Strata** (gain / 95% CI): dense `155/768` (`+0.2018`) /
  `[107/768, 25/96]` (`[+0.1393, +0.2604]`); open `103/384` (`+0.2682`) /
  `[61/384, 95/256]` (`[+0.1589, +0.3711]`).
- **Leave-family-out** (gain / 95% lower): `-baseline` `289/1280` (`+0.2258`)
  / `211/1280` (`+0.1648`); `-chaser` `297/1280` (`+0.2320`) / `107/640`
  (`+0.1672`); `-cok001` `151/640` (`+0.2359`) / `223/1280` (`+0.1742`);
  `-kiter` `147/640` (`+0.2297`) / `27/160` (`+0.1688`); `-shadow` `319/1280`
  (`+0.2492`) / `3/16` (`+0.1875`); `-turtle` `19/80` (`+0.2375`) / `227/1280`
  (`+0.1773`).
- **Cross (stratum × field)** (gain / 95% lower): `dense-baseline` `3/16`
  (`+0.1875`) / `3/64` (`+0.0469`); `dense-chaser` `3/8` (`+0.3750`) / `17/64`
  (`+0.2656`); `dense-cok001` `7/32` (`+0.2188`) / `7/64` (`+0.1094`);
  `dense-kiter` `3/16` (`+0.1875`) / `3/32` (`+0.0938`); `dense-shadow` `3/32`
  (`+0.0938`) / `0` (`+0.0000`); `dense-turtle` `19/128` (`+0.1484`) / `5/128`
  (`+0.0391`); `open-baseline` `3/8` (`+0.3750`) / `15/64` (`+0.2344`);
  `open-chaser` `1/8` (`+0.1250`) / `0` (`+0.0000`); `open-cok001` `31/128`
  (`+0.2422`) / `11/128` (`+0.0859`); `open-kiter` `43/128` (`+0.3359`) /
  `3/16` (`+0.1875`); `open-shadow` `15/64` (`+0.2344`) / `11/128` (`+0.0859`);
  `open-turtle` `19/64` (`+0.2969`) / `5/32` (`+0.1562`).

## Offline evidence (PASS, zero live requests)

- **Calibration-02** (8 layouts, 128 games, 0 faults/warnings): PASS; rates
  kiter `0.640625`, turtle `0.59375`, chaser `0.3203125`, shadow `0.6015625`.
- **Development-02** (24 layouts × 4 seats × 6 fields, 576 pairs / 1152 games,
  0 warnings/faults, 28/28 gates PASS, negative controls PASS):
  - Overall: baseline `95/384` (`0.2474`), candidate `71/128` (`0.5547`),
    gain `59/192` (`+0.3073`), 95% CI `[67/288, 217/576]`
    (`[+0.2326, +0.3767]`).
  - Seats (gain / lower): seat 0 `37/144` / `11/72`; seat 1 `53/144` /
    `79/288`; seat 2 `47/144` / `59/288`; seat 3 `5/18` / `47/288`.
  - Fields (gain / lower): baseline `21/64` / `15/64`; kiter `29/96` / `1/6`;
    turtle `21/64` / `43/192`; chaser `19/64` / `7/32`; shadow `21/64` /
    `7/32`; cok001 `25/96` / `1/8`.
  - Strata (gain / lower): open `95/288` / `149/576`; dense `41/144` /
    `91/576`. Leave-one-field-out lower bounds all positive (`>=71/320`).
- **Strategy gate**: PASS, 5000 interactive turns, 0 warnings/faults.
- **Sanitizer gate**: PASS, ASan+UBSan, 1000 turns, 0 faults; strict mutation
  controls pass (`make PRODUCT=code_of_kutulu phase2` PASS).
- **Latency gate** (5000 turns, 50 sessions; limits turn-0 `<500 ms`,
  p99 `<25 ms`, max `<40 ms`): turn-0 max `7.914 ms`, later p99 `0.951 ms`,
  max `1.466 ms` — PASS.
- **Live-parity gate** (3 unchanged probes, 12/12 negative controls each):
  PASS, `probe_optionless` `[88,69,87,56]`/89 turns, `probe_diag_1`
  `[108,107,38,89]`/109 turns (44 tie steps), `probe_diag_2`
  `[93,92,66,91]`/94 turns (10 tie steps); gate report equals saved diagnostic
  parity report.
- Recorded offline job gates on `job-1798750415358198693-b6f011c0`: `strategy`
  (fresh verify report), `sanitizer` (fresh verify report), `latency`,
  `live-parity`, `development-02`, and `qualification` (all PASS).
  `live-paired` is verified via `factory.audit` `paired_provenance`.

## Wood 3 live paired screen (PASS — 24 games used)

Executed cleanly under `job-1798750415358198693-b6f011c0` using
`runs/code_of_kutulu/COK-002.v2.work.plan.json` (leaving frozen
`runs/code_of_kutulu/COK-002.plan.json` untouched at
`43da52a82f662c4aca52dbd90ee4df7a73ca1ea65d29111fb084b472c500b3fa`):

- Report: `runs/code_of_kutulu/paired-20261231T210116.787203Z.json` (SHA-256
  `5b406e869f5bff9f3c2122fb1ba8b0ab64b406122350d6942a381e4fb8b0b07e`), manifest
  SHA-256 `b425ea5fd803fbf5886c86c19a3d49a25f2057d8d712c6e6d0dbe04ab00e80e9`,
  cohort SHA-256
  `1cf549de310c40b26f881832b34766ac2d07a597678723096cc7c8b0738c422c`.
- Rules: `Wood 3:617227b314bc065ea5b361694af16a9d9c6cb7955443e098e98631b1901dab8e`.
- Result (from published `COK-002.paired-summary.json`): verdict **`PASS`**,
  `complete: 12`, `games_used: 24`, candidate **`12-0-0`** (`0` faults) vs
  baseline **`10-0-2`** (`0` faults), `improved: 2`, `unchanged: 10`,
  `worsened: 0`, **`mean_gain: 0.16666666666666666`** (`+0.166667`, threshold
  `min_gain: 0.125`, `min_pairs: 12`).
- Seat breakdown: seat `0` (`12` pairs) baseline `[10, 0, 2]`, candidate
  `[12, 0, 0]`, `mean_gain: 0.16666666666666666`.
- Opponent subsets:
  - Boss `1947734` (`6` pairs): baseline `5-0-1`, candidate `6-0-0`,
    `mean_gain: 0.166667`.
  - Non-Boss (`6` pairs): baseline `5-0-1`, candidate `6-0-0`,
    `mean_gain: 0.166667`.
- Published artifacts:
  - `products/code_of_kutulu/experiments/COK-002.paired-summary.json` (SHA-256
    `d94acb2187207f1246c067eabb5805728446c2e1d804bef5a5798d08b162e233`)
  - `products/code_of_kutulu/experiments/COK-002.paired.json` (SHA-256
    `3445138d1f3ba82aa93f383183db4072424484c1e8a40616a3b93f4bc4bd1d7b`)
  - `products/code_of_kutulu/experiments/COK-002.plan.json` (SHA-256
    `ae86c801d74756aa482e42cece77b863bd7a8c92899eac147d2e09e3151620fc`)
  - `products/code_of_kutulu/experiments/COK-002.gates.json` (SHA-256
    `50b6faf2028824261b76e4d2de0ed3b5dff756e81972e69512d31760c320a148`)
  - `products/code_of_kutulu/history/tickets.json` (SHA-256
    `cf29c015a6e85622af41d809bfea1c180df84843b115a8e4293776b34101ca25`)

## Prepared live plan

`runs/code_of_kutulu/COK-002.plan.json` (immutable frozen plan): 12 balanced
4-player `mode: "match"` pairs, seat 0, sorted `"opponents": [id1,id2,id3]`,
Boss `1947734` in exactly 6 pairs plus top Wood 3 numeric IDs; 12 distinct
triples and 12 fresh signed-64-bit seeds disjoint from all `cok002` splits
(including `qualification-02`), old COK-001 splits, all 3 probe seeds,
`COK-001` plan seeds and diagnostic target seeds; fresh game IDs
`957700001..957700012`; sources bound to frozen candidate/baseline;
`min_pairs: 12`, `min_gain: 0.125`; cohort digest
`1cf549de310c40b26f881832b34766ac2d07a597678723096cc7c8b0738c422c`.

## Read-only audit commands for Gemini Neon (`gemini-4-neon-review`)

Note: `products.code_of_kutulu.experiments.cok002.audit` is the historical
pre-qualification barrier checker (it expects the original job at
`running/verify` with zero external ops and unspent `qualification-02`), so it
is expected to reject the post-screen continuation state.

```sh
python3 -B -m factory.audit --db runs/code_of_kutulu/tickets.sqlite3 job-1798750415358198693-b6f011c0
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 status job-1798750415358198693-b6f011c0
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 pending --product code_of_kutulu
make PRODUCT=code_of_kutulu phase2
python3 -B -m unittest -b factory.tests.test_publish
python3 -B -m factory.publish hygiene
```

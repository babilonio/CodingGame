# COK-002 · Code of Kutulu Wood 3 adaptive beam-search candidate review packet

**Barrier: waiting for independent GLM-5.3 (`glm-5.3-review`) audit.**
`COK-001` is retired after `qualification-01` FAIL (41/46 gates, 512 games,
0 warnings/faults). The implementer launched **zero** live games/probes,
spent **zero** `qualification-02` entries, made **zero** submissions, performed
zero self-reviews/approvals, and never pushed. Campaign `cok-gold-01` keeps
`release_authorized: false`, `rollback_authorized: false` and active ticket
`COK-002`; ticket `COK-002` is attached to bounded job
`job-1798743471122828014-d44c62df` (`--actor deepseek-v4.1-flash-impl`,
`max_games=24`, `max_submits=1`, `max_seconds=86400`, `max_attempts=2`).
No `factory/` file, `docs/factory-atlas/` file, other product, frozen
`arena/referee.py`, `arena/replay_parity.py`, or `cok001` historical artifact
was modified. After `qualification-02` and the live screen, `adapter.py`
received only the own-seat frame-validation hotfix recorded in
[rebind.json](rebind.json); all candidate/binary/qualification/plan digests
remain bit-for-bit unchanged.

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
| `runs/code_of_kutulu/cok002/spent_splits.json` (private) | `f7c5fd9a02d754e792af96b8ed58e2ba32aed4e9bf5059ab4088f2e495150c05` |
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
| `diagnostic_probe/live_parity_report.json` | `17807bdc5e24b8e90a2ac25b5b92e250f8f7271594dbfd820e42ad5a90629bbf` |
| `products/code_of_kutulu/tickets.json` | `9b71a8800e57c61e8202c77c6195f05d28197557d611ead04e31f7befe6bfd61` |
| `products/code_of_kutulu/history/tickets.json` | `9117586421deacc811b9e137b5f9a128a9ece7de86fc79c45b2fb78aabef43fc` |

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

## Fresh splits and qualification reservation

- Private state under `runs/code_of_kutulu/cok002/`; all old COK-001 splits,
  the 3 live probe seeds, `COK-001` plan seeds and diagnostic targets seeds are
  excluded. Fresh layouts unique with equal open/dense counts:
  `calibration-02` 8, `development-02` 24, `qualification-02` 32.
- Ledger contains only `calibration-02` and `development-02`.
  `qualification-02` is **RESERVED_UNSPENT**: no output directory exists, no
  entries spent, ledger verified by `qualify verify-unspent` (PASS, spent
  false, 58 gates, 32 layouts).
- `qualification.json` has 58 explicit gates: overall gain/lower, 8 zero
  warning/fault checks, per-seat (0..3) gain **and** 95% lower, per-field
  (`baseline/kiter/turtle/chaser/shadow/cok001`) gain **and** 95% lower,
  leave-field-out gain/lower for all 6 fields, open/dense stratum gain/lower,
  and 12 per-stratum×field cross gain bounds. `qualify.py` passes
  `seats=matrix_spec.seats` in cross reports and enforces exact GLM attestation.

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
- Recorded job gates: `strategy`, `sanitizer`, `latency`, `live-parity`,
  `development-02` (all PASS). `qualification` and `live-paired` remain
  **unrecorded**, pending independent GLM-5.3 approval. No live games or
  submissions were made.

## Prepared live plan

`runs/code_of_kutulu/COK-002.plan.json`: fresh 12 balanced 4-player
`mode: "match"` pairs, seat 0, sorted `"opponents": [id1,id2,id3]`, Boss
`1947734` in exactly 6 pairs plus top Wood 3 numeric IDs; 12 distinct triples
and 12 fresh signed-64-bit seeds disjoint from all `cok002` splits (including
reserved `qualification-02`), old COK-001 splits, all 3 probe seeds, `COK-001`
plan seeds and diagnostic target seeds; fresh game IDs `957700001..957700012`;
sources bound to frozen candidate/baseline; `min_pairs: 12`, `min_gain: 0.125`.
Dry-run: `12` pairs, `24` missing games, **0** live requests; cohort digest
`1cf549de310c40b26f881832b34766ac2d07a597678723096cc7c8b0738c422c`.

## Read-only audit commands for GLM-5.3

```sh
python3 -B -m products.code_of_kutulu.arena.replay_parity runs/code_of_kutulu/diagnostic_probe/probe_optionless.json runs/code_of_kutulu/diagnostic_probe/probe_diag_1.json runs/code_of_kutulu/diagnostic_probe/probe_diag_2.json --negative-controls
python3 -B -m products.code_of_kutulu.experiments.cok002.qualify verify-unspent
python3 -B -m products.code_of_kutulu.experiments.cok002.audit
python3 -B -m factory.audit --db runs/code_of_kutulu/tickets.sqlite3 job-1798743471122828014-d44c62df
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 status job-1798743471122828014-d44c62df
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 --actor deepseek-v4.1-flash-impl run-plan job-1798743471122828014-d44c62df runs/code_of_kutulu/COK-002.plan.json --baseline products/code_of_kutulu/bot.cpp --dry-run
make PRODUCT=code_of_kutulu test-product
make PRODUCT=code_of_kutulu phase2
python3 -B -m factory.publish hygiene
```

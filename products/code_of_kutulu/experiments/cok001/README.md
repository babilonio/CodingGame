# COK-001 · Code of Kutulu Wood 3 onboarding and Gold candidate review packet

**Barrier: waiting for independent GLM-5.3 (`glm-5.3-review`) re-audit.** After
approval of the first optionless probe, the coordinator executed exactly two
GLM-approved disjoint `mode: "match"` diagnostic probes (`957568867`,
`957568904`) and supplied the combined parity failure. All three live traces
now pass strict read-only replay parity, and `qualification-01` remains
**completely UNSPENT**. The implementer launched **zero** additional live games,
zero diagnostic launches, zero `qualification-01` spends, zero submissions and
zero self-approvals. Campaign `cok-gold-01` keeps `release_authorized: false`,
`rollback_authorized: false`; ticket `COK-001` is attached to bounded job
`job-1798738089489385065-f2702a94` (`--actor deepseek-v4.1-flash-impl`,
`max_games=32`, `max_submits=1`, `max_seconds=86400`, `max_attempts=2`). No
`factory/` file was edited.

## Verified starting state and frozen artifacts

- Puzzle `code-of-kutulu`, Wood 3, rules fingerprint
  `Wood 3:617227b314bc065ea5b361694af16a9d9c6cb7955443e098e98631b1901dab8e`.
- Strictly 4 players, `0` prior submissions, zero prior live replay history.
  Boss `1947734`; top Wood 3 ranked agent IDs include `5141744` (rank 1) and
  `5317808` (rank 2).
- Budgets `FIRST_MS = 1000`, `TURN_MS = 50`, one output line (`WAIT` or
  `MOVE x y`, optional message). Header params parsed; unknown map cells
  walkable; unknown entity types ignored.
- Candidate source is standalone C++17, **13,273 bytes** (`< 100,000`), with a
  35 ms deadline guard and `WAIT` fallback. Candidate/binary, `bot.cpp`,
  diagnostic files and `splits.json` are bit-for-bit unchanged from the prior
  review (`4639e842…` / `674c9f6d…` / `21f5b550…` / `31ed7f26…` /
  `1038330c…` / `e0e53d37…`).

| Artifact | SHA-256 |
| --- | --- |
| `candidate.cpp` (frozen source) | `4639e842cd363927a5e1b71609efbac6a23cd2a599da617b3d0ab4adf262e04f` |
| `build/code_of_kutulu/candidate` (frozen binary) | `674c9f6d118090184e8a2f2b011023c831fde9a5b8e04ece8bd9aeafabd00573` |
| `bot.cpp` (frozen baseline source) | `21f5b55074b1d588be27d041feacf197bda13e2a9332868358581af5bddb9c2a` |
| `build/code_of_kutulu/diagnostic.cpp` | `31ed7f2651204cb01e182d521eea6cb281d781f5b75badf4172f05e47a7e537a` |
| `build/code_of_kutulu/diagnostic` | `1038330cdf11a05cc84c63d4da5947b2521b24e22f35333f0196c9016d649ecb` |
| `adapter.py` (strict 4-player summarize/analyze) | `6182f2e39c0bbe76b943c2c31e4ab98aff51eda44e94c3553ece7d75a0ad8e24` |
| `arena/replay_parity.py` | `466e6c321095d09e344a03e0971a49702c30b63a446f6b94f878502ad9c4db65` |
| `arena/referee.py` | `f147da0a2d33fafdbd7717e9b4c91187292717c36ff8225ab182df82b5e420e6` |
| `experiments/cok001/qualify.py` | `3ea461a93fbaa38a1e0a801f7ccfc99dced31ec137621237a9e0a8372793441b` |
| `experiments/cok001/qualification.json` | `a7f89e08eb119caf9825fb9a35788c59c73599ab024ee04586d665424dd94f17` |
| `experiments/cok001/gates.json` | `c7e98f4bafc8ae6d72aac08ff1b42dda3625ae4428f32c2c70c3be18022bbe21` |
| `runs/code_of_kutulu/splits.json` (private) | `e0e53d373cfd2a14fb8b0fb77233b3d3e07ce2ef5d0bd0dea5ea31c8bf3b5d56` |
| `runs/code_of_kutulu/diagnostic_probe/probe_optionless.json` | `061e0b19e53fd0f62dd8d04b292d22eb00b53b9325983dc0ac9abe1d2c9d07ab` |
| `runs/code_of_kutulu/diagnostic_probe/probe_diag_1.json` | `98d1bc2ae2bf9de8f1413c02a571b5bb29ec1fe8ad3d1b51236e8ba961513c78` |
| `runs/code_of_kutulu/diagnostic_probe/probe_diag_2.json` | `04260e87192fb16ba3d06699bfc829cd8ad96338d52e9b06a11104b6d20414a2` |
| `runs/code_of_kutulu/diagnostic_probe/live_parity_report.json` | `17807bdc5e24b8e90a2ac25b5b92e250f8f7271594dbfd820e42ad5a90629bbf` |
| `runs/code_of_kutulu/diagnostic.targets.json` | `232cc2ccd1968d5209374f270ebffa64a930fe6b6d5cf02345408663a4e085e3` |
| `runs/code_of_kutulu/COK-001.plan.json` | `240fabb75c8ab3f6196682af7954ecfbd594504d1967a0113f1a22f8645f97f6` |
| Cohort digest (`factory.job._cohort_digest`) | `fd516157fe6056887df5bd03160d7f869dd144547081b27df59ac7c775e7bef8` |
| `runs/code_of_kutulu/calibration/report.json` | `c0eefb12efebe5d90178a66d7c9531aed244b52446d7d922e9e03cf9b75d6991` |
| `runs/code_of_kutulu/latency.json` | `c65112fe7b0fb88330665432ae96457d638ac9ab08d00d6932aaf29fbd77b66f` |
| `runs/code_of_kutulu/development-01/report.json` | `47a5f8ca96a42724620e8c9283948987e0c6562440296a69360a2365173db1dd` |
| `runs/code_of_kutulu/development-01/manifest.json` | `395e23d8ef782e1ef5b1aac1c66f9ed0b269742b6ea9f0e9cf0c71df2c6f2c4c` |

The complete pin map is in [pins.json](pins.json) (SHA-256
`bc46a105868b85a5e5325ff9908aa50f3801771bea1cbff672699645956b29a8`). The
frozen job gate manifest digest is
`4e203d69cb35869cc742a5c2e2fb01fbc877dd20f45a383c8cbeb092f1039f82`.

## Three-trace parity findings and exact root cause

`python3 -B -m products.code_of_kutulu.arena.replay_parity <all 3 files> --negative-controls`
now returns **PASS** for all three traces with **12/12 fail-closed negative
controls per trace**:

| Trace | Game | Scores | Turns | Spooks | Waves | Movement tie steps |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| `probe_optionless.json` | `957558972` | `[88,69,87,56]` | 89 | 26 | 18 | 3 |
| `probe_diag_1.json` | `957568867` | `[108,107,38,89]` | 109 | 23 | 22 | 44 |
| `probe_diag_2.json` | `957568904` | `[93,92,66,91]` | 94 | 23 | 19 | 10 |

**Exact root cause of both failures:** live wanderer pathfinding has
**non-fixed shortest-path tie-breaking**. Target selection remains exact:
each wandering minion chooses the nearest alive explorer by BFS shortest-path
distance after explorer movement (all 1,294 observed moves across the three
traces satisfy this, including target ties). The movement *step* is always a
neighbor that reduces BFS distance to a nearest target by 1, but when multiple
neighbors are tied the live server does not follow a fixed direction priority.
- `wanderer 6` (`probe_diag_1`, transition turn 3 -> 4): at `(3,15)` targeting
  explorer 2 at `(7,11)`, both `(2,15)` (left) and `(3,16)` (down) reduce BFS
  distance `16 -> 15`. Our referee used fixed order and chose down; live chose
  left.
- `wanderer 22` (`probe_diag_2`, transition turn 81 -> 82): at `(9,17)`
  targeting explorer 1 at `(17,9)`, both `(10,17)` (right) and `(9,16)` (up)
  reduce BFS distance; our referee chose up; live chose right.
- Across all three traces there are 57 movement-tie steps; the same
  position/target/map chooses different tied branches at different steps, so no
  fixed direction permutation or Manhattan tie-break fits. `arena/referee.py`
  now exposes `wanderer_targets_and_steps()` + optional `wanderer_policy` for
  trace verification; local deterministic games keep fixed `up,right,down,left`
  order, while `replay_parity.py` requires each live move to be a valid
  shortest-path branch to a nearest target and follows the observed branch.
- Target display rules validated across all traces: `-1` only on conversion,
  dead previous target, or continuation of untargeted state; non-`-1` must be an
  alive nearest-distance explorer. Spawn cadence/ties/countdowns, post-movement
  grouping, cell-wide spooks, invalid-move waits, sole-survivor final turn and
  turn-index scoring all matched all three traces.
- GLM LOW findings fixed: duplicate `__main__` guard removed from
  `tests/test_referee.py`, vestigial `include_cross` argument removed from
  `qualify.py`, and the no-op `- 0` cleaned from `replay_parity.py`.
  Regression tests now cover tie policy override/non-shortest rejection and all
  three private probes with their tie steps and negative controls.

## Offline results (re-run under corrected referee)

Calibration and `development-01` were re-run because `arena/*.py` changed;
candidate/binary/baseline/diagnostic/splits/plan stayed bit-for-bit unchanged.

- **Mutation controls:** missing flush -> `turn 0: Response deadline exceeded`;
  illegal action -> `turn 0: Invalid response`; wanderer boundary ->
  `wanderer-boundary: expected`; stale flee -> `sequence: expected`.
  `phase2` passes strict port/compare with `0` diffs across 1,000 turns.
- **Policy distinctness:** PASS for `baseline`, `kiter`, `turtle`, `shadow`.
- **Calibration (8 layouts, 96 games):** PASS, zero warnings/faults; rates
  `kiter` 0.6367, `turtle` 0.5977, `shadow` 0.6836.
- **Development-01 (12 layouts, all 0..3 seats, 4 opponent fields, 384 games):**
  PASS, zero warnings/faults, 24/24 negative controls PASS. Baseline `77/384`,
  candidate `21/64 = 126/384`, gain `49/384 (+0.1276)`, 95% CI
  `[+5/128, +7/32]`; all seat/field/stratum point gains and leave-family-out
  lower bounds positive. Development subgroup lower bounds for seats 0/1/2 and
  fields baseline/kiter/turtle remain non-positive at 12 layouts, explicitly
  covered by qualification's 46 gates with per-seat 0..3 and per-family
  `baseline/kiter/turtle/shadow` point-gain **and** 95% lower-bound checks.
- **Latency gate:** PASS (`first_ms=1000`, `turn_ms=50`; 5,000 turns, 50
  sessions; turn-0 max `2.03 ms`, later p99 `0.16 ms`, max `0.28 ms`).
- **Qualification-01:** **UNSPENT** (`qualify verify-unspent`: PASS, spent
  false, 46 gates); ledger contains only `calibration` and
  `development-01`. Updated `gates.json` binds live-parity to all three probe
  traces + checker + referee + contracts, qualifies qualification runner/spec/
  reservation, and binds live-paired to the frozen plan. Job re-bound the gate
  manifest and re-recorded `strategy`, `sanitizer`, `latency` and `live-parity`
  PASS. `qualification` and `live-paired` remain unrecorded pending independent
  review.

## Prepared live plan and disjoint diagnostics

- `runs/code_of_kutulu/COK-001.plan.json`: 12 fresh balanced 4-player
  `mode: "match"` pairs, seat 0, sorted `"opponents": [id1,id2,id3]`, Boss
  `1947734` in 6 pairs plus 18 distinct top Wood 3 opponents, exact
  `seed=<signed 64-bit int>` options disjoint from splits/probes, baseline and
  candidate source hashes, `min_pairs: 12`, `min_gain: 0.125`. Cohorts/dry-run
  digest: `fd516157fe6056887df5bd03160d7f869dd144547081b27df59ac7c775e7bef8`,
  12 pairs / 24 missing games.
- `runs/code_of_kutulu/diagnostic.targets.json`: the two disjoint prepared
  diagnostic targets that produced `probe_diag_1`/`probe_diag_2`.

## Read-only audit commands for GLM-5.3

```sh
python3 -B -m products.code_of_kutulu.arena.replay_parity runs/code_of_kutulu/diagnostic_probe/probe_optionless.json runs/code_of_kutulu/diagnostic_probe/probe_diag_1.json runs/code_of_kutulu/diagnostic_probe/probe_diag_2.json --negative-controls
python3 -B -m products.code_of_kutulu.experiments.cok001.qualify verify-unspent
python3 -B -m products.code_of_kutulu.experiments.cok001.audit
python3 -B -m factory.audit --db runs/code_of_kutulu/tickets.sqlite3 job-1798738089489385065-f2702a94
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 status job-1798738089489385065-f2702a94
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 --actor deepseek-v4.1-flash-impl run-plan job-1798738089489385065-f2702a94 runs/code_of_kutulu/COK-001.plan.json --baseline products/code_of_kutulu/bot.cpp --dry-run
make PRODUCT=code_of_kutulu test-product
make PRODUCT=code_of_kutulu phase2
python3 -B -m factory.publish hygiene
```

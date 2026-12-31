# COK-001 · Code of Kutulu Wood 3 onboarding and Gold candidate review packet

**Barrier: waiting for independent GLM-5.3 (`glm-5.3-review`) review.** The
coordinator executed exactly one approved optionless discovery game
(`957558972`) after `APPROVE_DISCOVERY_PROBE`. The implementer launched **zero**
additional live games, zero diagnostic launches, zero `qualification-01`
spends, zero submissions and zero self-approvals. Campaign `cok-gold-01` keeps
`release_authorized: false`, `rollback_authorized: false`; ticket `COK-001` is
attached to bounded job `job-1798738089489385065-f2702a94`
(`--actor deepseek-v4.1-flash-impl`, `max_games=32`, `max_submits=1`,
`max_seconds=86400`, `max_attempts=2`). No `factory/` file was edited.

## Verified starting state and frozen artifacts

- Puzzle `code-of-kutulu`, Wood 3, rules fingerprint
  `Wood 3:617227b314bc065ea5b361694af16a9d9c6cb7955443e098e98631b1901dab8e`.
- Strictly 4 players (`players_min = players_max = 4`), `0` prior submissions,
  zero prior live replay history. Boss `1947734`; top Wood 3 ranked agent IDs
  include `5141744` (rank 1) and `5317808` (rank 2).
- Budgets `FIRST_MS = 1000`, `TURN_MS = 50`, one output line (`WAIT` or
  `MOVE x y`, optional message). Header parameters `sanityLossLonely`,
  `sanityLossGroup`, `wandererSpawnTime`, `wandererLifeTime` parsed; unknown map
  cells walkable, unknown entity types ignored, legal actions only.
- Candidate source is standalone C++17, **13,273 bytes** (`< 100,000`), with a
  35 ms deadline guard and `WAIT` fallback. Frozen candidate binary emits zero
  stderr and contains no `TRACE_INPUT`/`COK_IN` markers; diagnostic source is
  `#define TRACE_INPUT\n` + candidate source and its binary contains both and
  emits `COK_MAP`/`COK_IN` on stderr. Candidate source, frozen binaries,
  baseline `bot.cpp`, diagnostic files and private `splits.json` were **not**
  changed in this follow-up.

| Artifact | SHA-256 |
| --- | --- |
| `candidate.cpp` (frozen source) | `4639e842cd363927a5e1b71609efbac6a23cd2a599da617b3d0ab4adf262e04f` |
| `build/code_of_kutulu/candidate` (frozen binary) | `674c9f6d118090184e8a2f2b011023c831fde9a5b8e04ece8bd9aeafabd00573` |
| `bot.cpp` (frozen baseline source) | `21f5b55074b1d588be27d041feacf197bda13e2a9332868358581af5bddb9c2a` |
| `build/code_of_kutulu/diagnostic.cpp` | `31ed7f2651204cb01e182d521eea6cb281d781f5b75badf4172f05e47a7e537a` |
| `build/code_of_kutulu/diagnostic` | `1038330cdf11a05cc84c63d4da5947b2521b24e22f35333f0196c9016d649ecb` |
| `adapter.py` (strict 4-player summarize/analyze) | `6182f2e39c0bbe76b943c2c31e4ab98aff51eda44e94c3553ece7d75a0ad8e24` |
| `arena/replay_parity.py` | `86487b079445aa07727efcc56154f084fe18d682edb2117e82722c7f47bf4a33` |
| `arena/referee.py` (live-confirmed rebind) | `6ec2e8df01c217ec73c81149b70811ca028ed625231bd637ea02853bd0b59a48` |
| `experiments/cok001/qualify.py` | `1edbe432e9ff018a448ed7d949a291a6dfdf73151e1a3cb18fe475f58c4dc478` |
| `experiments/cok001/qualification.json` | `a7f89e08eb119caf9825fb9a35788c59c73599ab024ee04586d665424dd94f17` |
| `experiments/cok001/gates.json` | `928399871e43431229f807724ced56a81ac8c0bd0109318055126763c5ee8d32` |
| `runs/code_of_kutulu/splits.json` (private) | `e0e53d373cfd2a14fb8b0fb77233b3d3e07ce2ef5d0bd0dea5ea31c8bf3b5d56` |
| `runs/code_of_kutulu/diagnostic.targets.json` | `232cc2ccd1968d5209374f270ebffa64a930fe6b6d5cf02345408663a4e085e3` |
| `runs/code_of_kutulu/COK-001.plan.json` | `240fabb75c8ab3f6196682af7954ecfbd594504d1967a0113f1a22f8645f97f6` |
| Cohort digest (`factory.job._cohort_digest`) | `fd516157fe6056887df5bd03160d7f869dd144547081b27df59ac7c775e7bef8` |
| `runs/code_of_kutulu/calibration/report.json` | `c0eefb12efebe5d90178a66d7c9531aed244b52446d7d922e9e03cf9b75d6991` |
| `runs/code_of_kutulu/latency.json` | `c65112fe7b0fb88330665432ae96457d638ac9ab08d00d6932aaf29fbd77b66f` |
| `runs/code_of_kutulu/development-01/report.json` | `8a09efaf0175f4d273eace9738662ca76f17dbc9d3917166ddfb12772086a147` |
| `runs/code_of_kutulu/development-01/manifest.json` | `06beedd4e7e2a68f7eedfc47082a8cedcb4155dabb1c9e6bbdc63969e950cc3d` |

The complete pinned artifact hashes (probe, ledger, reserved splits, baseline
binary, gate reports, etc.) are in [pins.json](pins.json). The frozen job gate
manifest digest is `535fdd138ed3236ffab2716f3f34e575be599f68838a51acf6754b2fdb619f6e`.

## Discovery probe parity findings (game `957558972`)

Read-only replay parity is **PASS** against `runs/code_of_kutulu/diagnostic_probe/probe_optionless.json`
(SHA-256 `061e0b19e53fd0f62dd8d04b292d22eb00b53b9325983dc0ac9abe1d2c9d07ab`):

- **`game_options`:** exact single-line format `seed=<signed 64-bit int>`
  (negative signed value observed; no extra lines). Options state `present`.
- **Map/header:** 20x16 connected maze with 4 `w` spawn cells; header params
  `3 1 3 40`; explorers start `(8,7)`, `(11,7)`, `(8,8)`, `(11,8)` with sanity
  250; explorer lines carry extra params `2 3`.
- **Frames/scores:** `305` frames = 1 display frame + `sum(scores+1)=304`
  action frames in ascending alive-seat order per turn; action frames per agent
  `{0:89,1:70,2:88,3:57}`; scores `[88,69,87,56]` equal the zero-based last
  action turn index (`score = action_frames - 1`), not sanity; ranking
  `[0,2,1,3]`; 89 turns; zero errors/timeouts/referee failure; tooltips 4
  `$<seat> frightened to death`.
- **Spawn cadence/selection:** turn 0 has no wanderers. Waves resolve at end of
  turns `0,5,10,...`; every spawn point tied for maximum minimum Manhattan
  distance to start-of-turn alive explorers spawns a minion. New minions show
  `SPAWNING` countdown `2`, then `1`, then become `WANDERING` with full
  `wandererLifeTime=40`; 18 waves and 26 spook hits observed.
- **Movement/spooks/sanity:** explorers move first; wanderers target the
  nearest alive explorer by BFS shortest-path distance after explorer movement
  and step along BFS. Observed tie priority requires `up > down > left`; local
  order uses `up,right,down,left` (right was unconstrained in the trace; `81`
  equal-distance target-tie differences are accepted only within the exact
  nearest set). A wandering minion spooks every explorer on its cell (`-20`
  each) and disappears. Passive decay (`1` grouped within Manhattan `<=2`
  ignoring walls, else `3`) uses **post-movement** positions and resolves after
  spooks. Wall/out-of-bounds/self `MOVE` waits and produces benign
  `Invalid move from $<id>` summaries.
- **Termination/score:** dead explorers disappear next input. After one
  explorer remained, the sole survivor took one final turn (turn 88) and the
  game ended while its sanity was still `44`; score is last action turn index.
  The referee models this final survivor turn; a hidden turn cap cannot be
  excluded from one trace.
- **Diagnostic stderr:** agent-0 frames carried complete `COK_MAP`/`COK_IN`
  traces (`19,097` UTF-8 bytes over 89 frames); live strips only the final
  trailing newline (89/89 frames lack trailing newline). `factory.replay inspect`
  flags `suspected_truncation` from that newline heuristic, not data loss.
- **Referee fixes applied:** live-accurate spawn timing/ties/countdowns, BFS
  shortest-path wanderer targeting and movement order, target display clearing,
  post-movement grouping, cell-wide spooks, invalid-move wait handling,
  sole-survivor final turn and last-action-turn scoring, and full entity
  comparison in `replay_parity.py` with 12/12 negative controls rejected.
  Calibration and development-01 were re-run because `arena/*.py` changed;
  candidate/binary/baseline/diagnostic/splits stayed untouched.

## Offline results (re-bound after referee correction)

- **Mutation controls:** missing flush -> `turn 0: Response deadline exceeded`;
  illegal action -> `turn 0: Invalid response`; wanderer boundary ->
  `wanderer-boundary: expected`; stale flee -> `sequence: expected`.
  `make PRODUCT=code_of_kutulu phase2` passes strict port/compare with `0` diffs
  across 1,000 turns.
- **Policy distinctness:** PASS for `baseline`, `kiter`, `turtle`, `shadow`
  across 8 probes, zero collisions.
- **Calibration (`calibration`, 8 layouts, 96 mixed games):** PASS, zero
  warnings/faults; pairwise outlast vs baseline `kiter` 0.6367, `turtle`
  0.5977, `shadow` 0.6836 (all within frozen `[0.20, 0.95]`).
- **Development (`development-01`, 12 layouts, all 0..3 seats, 4 opponent
  fields, 384 games):** PASS, zero warnings/faults, 24/24 negative controls
  PASS. Baseline `77/384`, candidate `21/64 = 126/384`, paired gain `49/384`
  (`+0.1276`), 95% whole-layout bootstrap `[+5/128, +7/32]`. Point gains
  positive for all 4 seats (`+1/32`, `+5/48`, `+1/6`, `+5/24`), all 4 opponent
  fields (`baseline +3/32`, `kiter +1/6`, `turtle +3/32`, `shadow +5/32`), both
  strata (`open +1/8`, `dense +25/192`), and all leave-one-family-out lower
  bounds positive (minimum `+1/48`). GLM-5.3 MEDIUM finding #1 is explicit:
  development subgroup lower bounds for seats 0/1/2 and fields
  baseline/kiter/turtle are not all positive at 12 layouts, so
  **`qualification-01`** declares and checks separate point-gain **and** 95%
  lower-bound gates for every seat 0..3 and every family
  `baseline/kiter/turtle/shadow` plus leave-one-family-out, strata and
  stratum x family cross metrics (46 gates total).
- **Latency gate:** PASS with explicit `first_ms=1000`, `turn_ms=50` (5,000
  turns, 50 sessions; turn-0 max `2.03 ms`, later p99 `0.16 ms`, later max
  `0.28 ms`, zero stderr).
- **Qualification-01:** reserved (16 layouts, 8 per stratum) and **UNSPENT**;
  spent ledger contains only `calibration` and `development-01`.
  `python3 -B -m products.code_of_kutulu.experiments.cok001.qualify verify-unspent`
  reports `PASS, spent=false, 46 gates`.

## Prepared live plan and disjoint diagnostics

- `runs/code_of_kutulu/COK-001.plan.json`: 12 fresh balanced 4-player
  `mode: "match"` pairs, own `seat: 0`, `"opponents": [id1, id2, id3]` in
  ascending non-own seat order (lists sorted numeric ascending), covering Boss
  `1947734` in 6 pairs plus 18 distinct top Wood 3 opponent IDs across the
  suite; synthetic original `game_id`s `957600001..957600012`; exact signed
  64-bit `"seed=<int>"` options disjoint from `splits.json` and the probe;
  baseline `bot.cpp` / candidate `candidate.cpp` hashes; `min_pairs: 12`,
  `min_gain: 0.125`. Dry-run output:
  `{ "dry_run": true, "missing_games": 24, "pairs": 12, "cohort_sha256":
  "fd516157fe6056887df5bd03160d7f869dd144547081b27df59ac7c775e7bef8" }`.
- `runs/code_of_kutulu/diagnostic.targets.json`: 2 disjoint `mode: "match"`
  diagnostic traces with fresh signed 64-bit `seed=<int>` options, own seat 0
  and sorted 3-opponent lists, disjoint from probe and all plan/split seeds.
  Neither implementation nor review has launched them.
- Updated gates now bind `config_sha256` for `live-parity` (replay parity +
  referee + contracts + probe), `live-paired` (plan file), and `qualification`
  (qualify runner + spec + reservation). Job re-bound the gate manifest and
  re-recorded `strategy` (5,000 turns), `sanitizer` (ASan+UBSan 1,000 turns),
  `latency`, and `live-parity` PASS. `qualification` and `live-paired` remain
  unrecorded pending independent review.

## Read-only audit commands for GLM-5.3

```sh
python3 -B -m products.code_of_kutulu.arena.replay_parity runs/code_of_kutulu/diagnostic_probe/probe_optionless.json
python3 -B -m products.code_of_kutulu.experiments.cok001.qualify verify-unspent
python3 -B -m products.code_of_kutulu.experiments.cok001.audit
python3 -B -m factory.audit --db runs/code_of_kutulu/tickets.sqlite3 job-1798738089489385065-f2702a94
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 status job-1798738089489385065-f2702a94
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 --actor deepseek-v4.1-flash-impl run-plan job-1798738089489385065-f2702a94 runs/code_of_kutulu/COK-001.plan.json --baseline products/code_of_kutulu/bot.cpp --dry-run
make PRODUCT=code_of_kutulu test-product
make PRODUCT=code_of_kutulu phase2
python3 -B -m factory.publish hygiene
```

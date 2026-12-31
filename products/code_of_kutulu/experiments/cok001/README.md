# COK-001 · Code of Kutulu Wood 3 onboarding and Gold candidate review packet

**Barrier: waiting for independent GLM-5.3 (`glm-5.3-review`) review.** Zero live
test games, zero diagnostic launches, zero sealed qualification spends, zero
submissions and zero self-approvals. Campaign `cok-gold-01` has
`release_authorized: false`, `rollback_authorized: false`. Ticket `COK-001` is
attached to bounded job `job-1798738089489385065-f2702a94`
(`--actor deepseek-v4.1-flash-impl`, `max_games=32`, `max_submits=1`,
`max_seconds=86400`, `max_attempts=2`). No `factory/` file was edited.

## Verified starting state and frozen artifacts

- Puzzle `code-of-kutulu`, Wood 3, rules fingerprint
  `Wood 3:617227b314bc065ea5b361694af16a9d9c6cb7955443e098e98631b1901dab8e`
  (statement SHA-256 over the authenticated statement, read-only snapshot under
  `runs/code_of_kutulu/private/`).
- Strictly 4 players (`players_min = players_max = 4`), `0` prior submissions,
  zero live replay history. Boss `1947734`; Wood 3 top two ranked agent IDs are
  `5141744` (rank 1) and `5317808` (rank 2), 664 opponents listed.
- Protocol budgets `FIRST_MS = 1000`, `TURN_MS = 50`, one output line
  (`WAIT` or `MOVE x y`, optional trailing message). Four header parameters are
  parsed (`sanityLossLonely`, `sanityLossGroup`, `wandererSpawnTime`,
  `wandererLifeTime`). Unknown map cells (e.g. `U`) are walkable; unknown entity
  types are ignored; only Wood 3 legal actions are emitted.
- Candidate source is standalone C++17, **13,273 bytes** (`< 100,000`), with a
  35 ms policy deadline guard and `WAIT` fallback. Frozen binary emits zero
  stderr and contains no `TRACE_INPUT`/`COK_IN` strings; diagnostic source is
  exactly `#define TRACE_INPUT\n` + candidate source and its binary contains
  both markers and emits `COK_MAP`/`COK_IN` lines to stderr only when built with
  the macro.
- Local referee is [arena/referee.py](../../arena/referee.py) with panel
  [arena/panel.py](../../arena/panel.py) and split ledger
  [arena/splits.py](../../arena/splits.py). Its documented live-trace
  assumptions are shortest-path tie order (`up, left, right, down`), wanderer
  spawn cadence starting from turn 0 with timer `wandererSpawnTime`, resolution
  order (explorer move -> wanderer move -> spook -> timers -> passive decay),
  all-on-cell spook behavior, and equal-survival draw without id tie-break.
  These require confirmation against the reviewed live diagnostic trace.

| Artifact | SHA-256 |
| --- | --- |
| `candidate.cpp` (frozen source) | `4639e842cd363927a5e1b71609efbac6a23cd2a599da617b3d0ab4adf262e04f` |
| `build/code_of_kutulu/candidate` (frozen binary) | `674c9f6d118090184e8a2f2b011023c831fde9a5b8e04ece8bd9aeafabd00573` |
| `bot.cpp` (frozen baseline source) | `21f5b55074b1d588be27d041feacf197bda13e2a9332868358581af5bddb9c2a` |
| `build/code_of_kutulu/diagnostic.cpp` | `31ed7f2651204cb01e182d521eea6cb281d781f5b75badf4172f05e47a7e537a` |
| `build/code_of_kutulu/diagnostic` | `1038330cdf11a05cc84c63d4da5947b2521b24e22f35333f0196c9016d649ecb` |
| `experiments/cok001/gates.json` | `4bb3865d66f71c3f25447e8b5513d76ee71b3e141cb87d2fdc2143faeb89d04e` |
| `runs/code_of_kutulu/splits.json` (private) | `e0e53d373cfd2a14fb8b0fb77233b3d3e07ce2ef5d0bd0dea5ea31c8bf3b5d56` |
| `runs/code_of_kutulu/calibration/report.json` | `c5ade619e3b8ceed9957d8d3b9ef0811d25bccc12a5b353d72961ff78b726853` |
| `runs/code_of_kutulu/latency.json` | `dbccae8d17547d0ca890042648d218b14139df6c1f1c6998c2f95f3d1c5249b2` |
| `runs/code_of_kutulu/development-01/report.json` | `e4d6f45dd7053fd232a62b519b744e992c0cb46266840d7973e94be7835e569f` |

The complete pinned artifact hashes (baseline binary, ledger, reserved splits,
development manifest, gate reports) are in [pins.json](pins.json).

## Offline results

**Mutation controls.** All four baseline mutation anchors were detected with
distinct reasons: missing flush -> `turn 0: Response deadline exceeded`;
illegal action -> `turn 0: Invalid response`; wanderer boundary -> `wanderer-boundary: expected`;
stale flee -> `sequence: expected`. `make PRODUCT=code_of_kutulu phase2` passes
strict port/compare (`0` diffs across 1,000 turns), strategy and mutations.

**Policy distinctness.** `factory.arena.check_policy_distinctness` returns
`PASS` for `baseline`, `kiter`, `turtle`, `shadow` across 8 probes with no
collisions (distinguishing probes include `wanderer-3`, `wanderer-4`,
`spawn-near`).

**Calibration (`calibration`, 8 layouts, 96 mixed 2-vs-2 games).** PASS, zero
warnings/faults. Pairwise outlast rates against the frozen baseline policy:
`kiter` 67W-20D-41L (`0.6016`), `turtle` 64W-11D-53L (`0.5430`), `shadow`
67W-14D-47L (`0.5781`); all within the frozen `[0.20, 0.95]` strength bar.

**Development (`development-01`, 12 layouts, all seats 0..3, opponent fields
`baseline/kiter/turtle/shadow`, 192 paired rows per role; 384 games total).**
PASS, zero warnings/faults, 24/24 negative gate controls PASS. Paired score
gain vs baseline `+65/384 = +0.1693` (95% whole-layout bootstrap interval
`[+3/32, +95/384] = [+0.0938, +0.2474]`). All 4 seat point gains are positive
(`+1/8`, `+13/96`, `+1/6`, `+1/4`); all 4 opponent-field point gains are
positive (`baseline +7/32`, `kiter +7/48`, `turtle +19/96`, `shadow +11/96`);
both strata positive (`open +13/64`, `dense +13/96`); all leave-one-family-out
lower bounds strictly positive (minimum `+5/72` for omitting `turtle`).
Residual note for qualification design: two subgroup bootstrap lower bounds
(seat 1 and opponent field `shadow`) include zero at this 12-layout development
size although their paired point gains are positive; the predeclared
development gates require positive seat/family point gains and positive
leave-family-out lower bounds and passed.

**Protocol latency gate.** PASS with explicit `first_ms=1000, turn_ms=50`:
5,000 turns across 50 sessions (40 seeded protocol sessions + 10 dense
24x20 sessions with 20 wanderers), candidate turn-0 max `1.88 ms`, later p99
`0.17 ms`, later max `0.26 ms`; zero stderr bytes.

**Offline job gates recorded.** `strategy` (`5,000` turns, PASS), `sanitizer`
(ASan+UBSan `1,000` turns, PASS with persisted compiler/flags metadata), and
`latency` (PASS). `live-parity`, `qualification`, and `live-paired` are
intentionally unrecorded pending independent clearance. `qualification-01`
(16 layouts, 8 per stratum) is reserved in `splits.json`/`reserved.json` and
**unspent**: the spent ledger contains only `calibration` and
`development-01`.

## Request to GLM-5.3 (`glm-5.3-review`): one bounded optionless discovery game

Zero-history live parity discipline requires observed live framing before
writing exact `replay_parity.py`, `adapter.summarize`, or a 4-player
`COK-001.plan.json`. **Please approve or reject one bounded optionless discovery
test game** with these exact parameters:

- Language: C++ (`language: "C++"`), source bytes of
  `build/code_of_kutulu/diagnostic.cpp`
  (`31ed7f2651204cb01e182d521eea6cb281d781f5b75badf4172f05e47a7e537a`), the
  compile-time-gated trace build of frozen candidate `candidate.cpp`; it emits
  compact per-turn `COK_MAP`/`COK_IN` lines on stderr.
- Own seat: `0`; opponents: `[1947734, 5141744, 5317808]` (Boss `1947734` plus
  Wood 3 rank-1 `5141744` and rank-2 `5317808`, numeric IDs only).
- **Omit `game_options` completely** (optionless request), outside
  `plan.json`; paired plans strictly require non-empty options. This single
  game is diagnostic-only and must not be used to score the candidate.
- After the coordinator runs that one approved game and saves its raw JSON
  privately under `runs/code_of_kutulu/`, inspect it read-only with
  `python3 -B -m factory.replay inspect <log.json>` to capture exact
  `game_options`, benign `referee` strings, agent frame counts and stderr
  newline/truncation behavior before writing `replay_parity.py`,
  `adapter.summarize` and the 12-pair 4-player plan.

No live game or diagnostic launch has been performed by the implementer; this
request is the only live-parity action pending.

## Read-only audit commands for GLM-5.3

```sh
python3 -B -m products.code_of_kutulu.experiments.cok001.audit
python3 -B -m factory.audit --db runs/code_of_kutulu/tickets.sqlite3 job-1798738089489385065-f2702a94
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 status job-1798738089489385065-f2702a94
make PRODUCT=code_of_kutulu test-product
make PRODUCT=code_of_kutulu phase2
python3 -B -m factory.publish hygiene
```

These checks do not call the live API, launch games, spend splits, submit or
mutate the frozen job/campaign state.

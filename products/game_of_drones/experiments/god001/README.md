# GOD-001 · Pre-review freeze for GLM-5.3 (live-protocol rebound)

Implementer: `deepseek-v4.1-flash-impl`. Independent reviewer: **GLM-5.3**
(`glm-5.3-review`). Job:
`job-1798710789524608468-51ebebc3` in `runs/game_of_drones/tickets.sqlite3`.
Active rules fingerprint:
`Wood 2:b01a914a040e4dfd6ad8cf901e6e896d2b9194d7207cf957a08f4cea9cd341d2`.
Campaign `god-gold-01` targets **settled Gold** (`tier == Gold`,
`require_settled: true`, `min_settled_samples: 1`), with release and
rollback authority false. Zero live games, diagnostic launches, submissions
or pushes were performed by this rebind.

**Stop before qualification.** `release_ready` is `false`; gates `strategy`,
`sanitizer` and `latency` are `PASS`, while `live-parity`,
`qualification` and `live-paired` remain open for independent review.
Qualification split `qualification-01` is reserved and unspent in
`runs/game_of_drones/god001/splits.json`; only `calibration` and
`development-01` are registered in the spent ledger. The two Wood 2
diagnostic targets and the 12-pair live plan are re-declared and unplayed
in `runs/game_of_drones/`.

## Live-protocol probe findings and fixes

The historical diagnostic probes are immutable private evidence under
`runs/game_of_drones/diagnostic_probe/`:

- `probe_boss.json` (`b87cd6e049328925ad0b2796db81a61edc6c248ad99a32339d240df3c6b144f1`,
  game `957349162`) and `probe_top.json`
  (`eedc4ee04f72154178a1d01f3607f0f4d553981cd84a9318bb1afb4f1be5894f`,
  game `957349218`) failed on frame 0 with referee
  `invalid input` for the old `seed=...` option format; `game_options` was
  absent and scores were `[0.0, 0.0]`.
- `probe_optionless.json` (`a63af4950e4dcb7df6bb343f62c7ce87e01a8789e50e3b4bcc97c83a93224236`,
  game `957350143`) returned the exact live options
  `nbZones=4\nnbDrones=7\ngameSeed=1798711491692`, won `579–200` over
  401 frames (200 rounds), with benign referee strings
  `Game starting...`, `$0 moved their drones` and `$1 moved their drones`.
  Per-frame stderr had its trailing newline stripped and was truncated
  mid-block after round 32 by CodinGame's stderr byte cap.

The live-protocol fixes are implemented without touching frozen sources,
binaries, the referee, contracts, scenarios, splits or opponent policies:

1. `arena/replay_parity.py` strictly parses the canonical
   `nbZones=<Z>\nnbDrones=<D>\ngameSeed=<seed>` options (rejecting missing,
   extra, duplicate, reordered, non-integer, out-of-range or non-positive
   values), verifies `trace.Z/D` against the options and requires distinct
   `gameSeed`s across diagnostic logs.
2. `adapter.py` and `arena/replay_parity.py` allow only the benign referee
   strings `Game starting...` on display frames or frame 0 and
   `$<agent> moved their drones` matching `frame["agent"]`; all other
   strings, non-string referees, and any `error`/`timeout` frame fail closed
   for own-seat, display and active opponent frames. Strict opponent-only
   elimination is accepted only on an opponent's final frame with the
   `$<opp> will no longer be active in this game.` suffix (or
   `error`/`timeout`) and zero later frames; own-seat/display elimination and
   frames after elimination fail closed. `compare()` reconstructs eliminated
   opponents as stationary from their elimination round and reports
   `eliminated_opponents`.
3. `arena/replay_parity.py` parses stderr per round: round 0 must be a
   complete `1 + Z + Z + P*D` `GOD_IN ` trace; later rounds must match
   `Z + P*D` parsable lines or be a cap-truncated tail, stopping block
   collection and rejecting unexpected stderr or stderr after the trace ends.

Read-only verification against the immutable probes:
`compare(probe_optionless, seat 0, traced=True, min_traced=10)` returns
`turns=200, traced_turns=33, scores=[579, 200]`; the v2 probes return
`probe_v2_boss.json` `turns=200, traced_turns=45, scores=[583, 188]` and
`probe_v2_top.json` `turns=200, traced_turns=27, scores=[1180, 0]` with
`eliminated_opponents={"1": 0}`; `adapter.summarize` passes on
`probe_optionless.json`, `probe_v2_boss.json` and `probe_v2_top.json`, and
`replay_parity.diagnostic` and `adapter.summarize` fail closed on
`probe_boss.json` and `probe_top.json`.

## Frozen and rebound artifacts

Historical offline evidence is pinned unchanged in
[rebind.json](rebind.json) (`777f281e94e687ccff908f7cb977c9345caa1cc9da84012d875ae2be481eebc3`).
Only `adapter.py` (`0c454a6762fe151e6b89d562a5c914b7a660da4ae0bb10cb5b5b60bf5e61840c`)
and `arena/replay_parity.py` (`c964d141961cb74deb9e974ba26af8e85796cd5d0678c22a752675d069e4afdb`)
changed relative to the original control-file set; all other control files,
candidate/baseline sources, binaries, `diagnostic.cpp` and `splits.json`
remain bit-for-bit identical.

| Artifact | SHA-256 |
| --- | --- |
| [Candidate](candidate.cpp), 19,730 bytes | `580ea1e2eebf4a29849a014ca7851722b6d4f856934cc3c9aab4cf508df51326` |
| `build/game_of_drones/candidate` | `e7110895f432313309ad5fc4e4636d211d423e60f48a70808133f5e64db3eade` |
| Baseline [bot.cpp](../../bot.cpp) | `29aa018292edf2bba326c58cb0ac322515efcc73bd1afb971dfa8f72452b92e8` |
| `build/game_of_drones/baseline` | `7df160e8d67129e08a73466daf365cfc2d9abc3d67feaf0d6b00687c4a10b6d5` |
| `build/game_of_drones/diagnostic.cpp` (exact `#define TRACE_INPUT\n` + candidate) | `467338519d1647d22dd556f67f549281f01bddb65b4d23ad0498d6ac86eaeca7` |
| `build/game_of_drones/diagnostic` | `ed966a7179aec4351b534d845f71437135a4843b44157af290db82f5b643294d` |
| Frozen [gates.json](gates.json) | `dfc0067d357133a39785f1ccb8ff340b2c9c8c6d5126d7f6746719d530d21edf` |
| [rebind.json](rebind.json) | `777f281e94e687ccff908f7cb977c9345caa1cc9da84012d875ae2be481eebc3` |
| Private `runs/game_of_drones/diagnostic.targets.json` | `1266428a8426df4b3c09edf67b46aed159d14e117b6d621561d2a5e58e165dfa` |
| Private `runs/game_of_drones/GOD-001.plan.json` (unplayed) | `0e8b6d80da3d38e4628302a9bc93ae9f506fb7ddedcb0fe8b41ddcf18cf1c8b2` |
| Private `runs/game_of_drones/GOD-001.plan.dryrun.json` | `dbe23caf3e852fb31d6f667357424e77a7e2f9e3159b4b12291998d0870452d3` |
| Private `runs/game_of_drones/god001/splits.json` | `9ecb9774764012c7b771c48923f98d32c7ddab5f18308fe48c4271c3cfaab616` |
| Private `runs/game_of_drones/god001/calibration.json` | `403305809363bc132daa234c81b3b841e758d33b3b40035c4ac2c5e3097fb9a3` |
| Private `runs/game_of_drones/god001/latency.json` | `f6031c799513343901a6bdea03b7a4eb49a410628151fee5e1c829f0846f5ba5` |
| Private `development-01/report.json` | `884f66096b245495dd373f0373320af33c6954f62f76f8645fa555b41e8baadf` |
| Private `development-01/manifest.json` | `93d0c3d53180713787d5e87b3605e468b0fea17767ef5a7e76b652f5815f7957` |
| Private `development-01/multiplayer.json` | `c8596d5997db71505c265cc183d0762c554acd83a80932b9c10d5a7d55c1e735` |

Cohort digest:
`b350f24502166a373534c3f915af316e64b82ed2f41680833996dd8b97b84cb2`.
Probe strategy check: 4 cases + 5,000 interactive turns `PASS`; sanitizer
(ASan+UBSan) 4 cases + 1,000 turns `PASS`, zero warnings/faults. Frozen
candidate contains no trace string; the diagnostic build contains `GOD_IN`.

## Offline panel and splits

Three genuinely distinct deterministic opponent families plus the frozen
baseline: `swarm` (load-spreading nearest-zone swarm), `defend` (one guard
per owned zone with extra guards when invaded), `auction` (minimum-slot
multi-drone flip hunter). Splits are disjoint via `SplitRegistry`:
`calibration` 12 layouts, `development-01` 24 layouts (12 P=2 split into
`p2s`/`p2l`, 6 P=3, 6 P=4), reserved `qualification-01` 48 layouts (24 P=2,
12 P=3, 12 P=4).

- Calibration: 72 paired P=2 games across all six pairs plus 6 multi-player
  P=3/P=4 games. Every family beat the baseline 4/12 (33.3%, threshold
  20%); no warnings or faults.
- Development-01: 96 matched P=2 pairs (12 layouts × 2 seats × 4 opponents
  × 2 roles, 19,200 turns). Candidate score `1.000` vs baseline `0.604`,
  gain `+0.395833`, 95% whole-layout interval `+0.270833..+0.520833`;
  all 23 predicates and negative controls `PASS`. Family gains: swarm
  `+0.50`, defend `+0.25`, auction `+0.3333`, baseline `+0.50`; seats both
  `+0.3958`; strata `p2s +0.5417`, `p2l +0.25`; leave-family-out lower
  bounds all positive. All warning/fault counters zero.
- Multi-player sanity: 12 development games (6 P=3, 6 P=4), candidate
  `12-0-0`, zero warnings, zero faults, all 200 rounds.
- Latency gate (12 sessions covering P=2..4 and D=3..11): `turn0_max_ms
  1.7219`, `turn_p99_ms 0.0682`, `turn_max_ms 0.0739` against 1000/100 ms
  budgets and the frozen <50 ms p99 / <100 ms max targets; strict stderr
  limit zero. Match latency over 96 candidate games: turn-0 max `1.4636 ms`,
  later max `0.1337 ms`.

## Unplayed live declarations

- `diagnostic.targets.json` binds two disjoint `mode: "match"` targets (Boss
  `1424850` and top Wood 2 opponent `3449593`, distinct new seeds
  `730000003`/`730000004`) to the Wood 2 fingerprint and `diagnostic.cpp`
  SHA-256, using canonical `nbZones=4\nnbDrones=5\ngameSeed=730000003` and
  `nbZones=6\nnbDrones=8\ngameSeed=730000004`. Run each through the factory
  with the private `diagnostic.cpp` source after independent approval, then
  run `python3 -B -m products.game_of_drones.arena.replay_parity <log1> <log2>`
  and record the `live-parity` gate with its report.
- `GOD-001.plan.json` declares 12 fresh `mode: "match"` pairs: 4 against Boss
  `1424850` and 8 against distinct top Wood 2 opponents, distinct gameSeeds
  `732000001..732000012`, canonical options covering `Z=4..8` and `D=3..11`,
  `min_pairs: 12`, `min_gain: 0.125`, baseline `bot.cpp`, frozen candidate
  and all `seat: 0`. The dry run returned
  `{"dry_run": true, "missing_games": 24, "pairs": 12}` with the cohort
  digest above. Never mutate the frozen plan; use a `--work-plan` copy only
  after review.

## Read-only checks for GLM-5.3

Run from the repository root of the implementation worktree with its private
`runs/` and `build/` directories intact:

```sh
python3 -B -m factory.audit --db runs/game_of_drones/tickets.sqlite3 job-1798710789524608468-51ebebc3
python3 -B -m products.game_of_drones.experiments.god001.audit
python3 -B -m factory.job --db runs/game_of_drones/tickets.sqlite3 pending --product game_of_drones
make PRODUCT=game_of_drones phase2
python3 -B -m factory.publish hygiene --staged
```

`audit.py` is fail-closed and read-only; it enforces the `rebind.json`
historical report pins and the exact control-file SHA-256 diff, recomputes
build bindings, split membership and quarantine, development statistics and
negative controls, latency, canonical `nbZones/nbDrones/gameSeed` plan and
diagnostic declarations with disjoint seed and layout coverage, ticket and
campaign linkage, and asserts `release_ready: false`, qualification unspent,
diagnostics unplayed, zero live games and zero submissions. Do not run
`release`, live games, diagnostic matches or the qualification split during
review. Only after an independent affirmative `APPROVE_RELEASE` /
diagnostic approval should GLM-5.3 write the review file and record the
remaining gates:

```sh
# After independent review of offline evidence, for the qualification split:
# create review JSON {"reviewer":"glm-5.3-review","verdict":"approved",
#   "split":"qualification-01","candidate_sha256":...,"gates_sha256":...,
#   "development_sha256":...} outside Git, then:
python3 -m products.game_of_drones.experiments.god001.panel qualification --review <review.json>
```

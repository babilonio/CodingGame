# GOD-002 · Gold to settled Legend

**Passed sealed `qualification-02` (`+0.3667`) and 30-pair Gold live screen
(`28-0-2` vs `16-0-14`, `+0.4000`, `0` faults); awaiting final independent
release review by Kimi 3.1 Pro** (`kimi-3.1-pro-review`). Campaign
`god-legend-01`, job `job-1798737190376484014-b046da17`, implementer
`astra-implementation`. Submission `42161909` remains settled Gold #71 / 1,116
at 26.09 versus 31.66. Both campaign authorities are false. Zero submissions
or release approvals have been recorded on this job. Sections below up to
*Sealed qualification* preserve the pre-qualification design record.

## Read-only review

From the repository root with the private product stores and builds present, run

```sh
python3 -B -m products.game_of_drones.experiments.god002.audit
python3 -B -m factory.audit job-1798737190376484014-b046da17 --db runs/game_of_drones/tickets.sqlite3 --scheduler-db runs/factory/scheduler.sqlite3
python3 -B -m factory.audit job-1798713648428535756-89738b0a --db runs/game_of_drones/tickets.sqlite3 --scheduler-db runs/factory/scheduler.sqlite3
python3 -B -m factory.publish hygiene
```

For a full in-memory repeat of calibration and development, add
`--replay-development` to the first command. It compares all game rows except
wall times. The default audit replays all Gold battles, rechecks the historical
rebind, verification inputs, build sidecars, exclusions, calibration signatures,
matrix keys, statistics, rejection controls and the unplayed plan. It should
return `PASS`, `release_ready=false`, and `qualification=unspent`. The old
GOD-001 prequalification audit expects a historical job stage that has since
closed. Its rebind check and the completed release audit remain applicable.

## Gold evidence

[gold.py](gold.py) parses the canonical options and reconstructs Java Random
layouts from the archived seeds. Gold used 2P zones and odd D from 3 to 11.
Ranking logs omit the input stream. All 22,000 reconstructed rounds reproduce
every archived score, owner and incumbent output line, including one opposing
turn-zero elimination. No own faults. The generator is inferred from this
archive and earlier diagnostic traces.

The fixed [referee](../../arena/referee.py) handles double movement and
half-up display. The experiment retains fractional position when the command
equals the displayed point and adjudicates radius 100 on displayed coordinates.
Recomputing ownership this way changes 481 zone decisions relative to the
base step from the same corrected state. Equal leading counts retain ownership.

| P | W–L | Behind at all checks | Last level or ahead at 40 | At 80 | At 160 | Empty / lost zones | Tied attacks |
|---|---|---:|---:|---:|---:|---:|---:|
| 2 | 18–12 | 11 | 1 | 0 | 0 | 162/184 | 1621 |
| 3 | 14–23 | 16 | 4 | 2 | 1 | 388/464 | 2429 |
| 4 | 20–23 | 15 | 2 | 4 | 2 | 389/456 | 1812 |

Losses are classified by the last checkpoint (40, 80, 160) at which GOD-001
led or tied for first. Nine ended within 20 points. Empty defenses occurred on
939/1,104 lost zones in defeats and 1,074/1,298 in wins. More discriminating
signals were 5,862 versus 3,792 tied attacks on unowned or rival zones and
2,319 versus 1,385 outnumbered drone-turns over comparable exposure
(76,800 versus 76,000 drone-turns). These are associations. The planner
prices the time won by a capture or reinforcement against leaving a zone alone.

## Candidate and opposition

[candidate.cpp](candidate.cpp) scores up to seven nearby drones per zone over
22 rounds or the remaining game. Three forecasts cover current headings,
nearby interceptions and delayed redirects. A subset dynamic program selects
disjoint squads. It tracks individual opponent arrivals, third-party ties,
the score leader, endgame pressure, prior assignments and border staging.
A half-budget deadline falls back to legal zone centers. Large fleets beyond
the shortlist and abrupt reversals remain risks.

[rivals.cpp](rivals.cpp) implements Sentinel (deadline defense), Sweep
(discounted territory auction) and Relay (local one- and two-drone exchanges).
They won 12, 12 and 8 of 20 calibration duels against GOD-001 respectively.
The first short-horizon Relay won only 2/20 and was revised before the final
matrix. Across 280 calibration games the final Relay won 28/40 four-player
games. The four signatures differ on the 30 calibration probes. These are
local proxies with no verified Legend rating.

## Frozen development and stopping rule

[panel.py](panel.py) checks the GOD-001 ledger against all 84 old split seeds,
excludes the 390 archived seeds and prior probes and plans, then checks 48-bit
RNG identities. Calibration, development and sealed qualification contain
2, 4 and 8 layouts per P × D cell (30, 60 and 120 layouts). The last 120
remain reserved. Every development layout uses every seat, two roles and
four lineups. In cyclic order incumbent → Sentinel → Sweep → Relay, each
lineup starts at the named policy and takes P−1 consecutive opponents.

| Group | Pairs | GOD-001 | GOD-002 | Gain | 95% gain interval |
|---|---:|---:|---:|---:|---:|
| overall | 720 | 0.15000 | 0.59375 | +0.44375 | +0.35000 to +0.53333 |
| p2 | 160 | 0.38750 | 0.77500 | +0.38750 | +0.19375 to +0.57500 |
| p3 | 240 | 0.05625 | 0.52500 | +0.46875 | +0.34375 to +0.58750 |
| p4 | 320 | 0.00625 | 0.48125 | +0.47500 | +0.33750 to +0.61875 |
| Anchor incumbent | 180 | 0.18333 | 0.67500 | +0.49167 | +0.37500 to +0.60000 |
| Anchor sentinel | 180 | 0.15833 | 0.67500 | +0.51667 | +0.38333 to +0.65000 |
| Anchor sweep | 180 | 0.10000 | 0.50833 | +0.40833 | +0.25833 to +0.55000 |
| Anchor relay | 180 | 0.15833 | 0.51667 | +0.35833 | +0.21667 to +0.49167 |
| Exclude incumbent opponents | 320 | 0.14583 | 0.57917 | +0.43333 | +0.31667 to +0.55833 |

First place scores 1, a shared first 0.5. Each layout carries equal weight.
All seats within each P yielded identical rates (80 pairs per seat).
Across 720 matched pairs GOD-002 finished 397 first, 14 tied and 309 behind.
It retained 38/51 outright wins and converted 318/616 losses to outright wins.
There were zero faults or warnings. The incumbent mirror can suppress baseline
scores. The exclusion row removes every lineup containing an incumbent rival.
Development informed tuning, including stronger four-player leader pressure.
The weakest lineup was Sweep + Relay at P=3 (25% credit versus 5%, lower
gain bound zero). The P=2 Relay interval also spans zero.

The same gate requires positive 95% lower bounds overall and without incumbent
rivals (2,000 whole-layout draws, seed 72), positive gains per P, lineup
anchor and omitted policy, nonnegative seat gains and no P × anchor gain
below −0.10. Missing, duplicate, dirty or shortened rows fail. A nonpass
ends the attempt. The sealed runner must receive independent approval bound
to the audit's full `bindings` object before registering the split once.
A review file is an attestation, with reviewer identity verified separately.

Strict C++17, 5,000 strategy turns, 1,000 ASan+UBSan turns, 44 product tests,
phase2 and all four mutation controls passed. On 12 variable-D protocol
sessions the first-turn max was 1.966 ms and worst later session p99 and max
were 0.635 ms under 1000/100 ms limits. Across the matrix the slowest later
response from any player was 4.722 ms.

## Unplayed screen

The private `GOD-002.plan.json` contains 6/12/12 replay pairs for P=2/3/4,
balanced across seats within P and evenly split between historical wins and
losses for each P. It uses 53 distinct opposing agents. No Gold boss battle
was present. The product package routes list identities to the factory's
ordered verifier while the pinned scalar adapter remains unchanged. The dry
run reports 30 pairs and 60 missing games. No network identity check was made.

After sealed PASS and separate live approval, use a fresh `--work-plan` copy
and the shared scheduler. Require all pairs and at least +0.10 mean gain.
Release requires a further independent review and explicit authorization.

## Frozen SHA-256 values

| Artifact | Digest |
|---|---|
| source | `f07de62af0653758d5f5db9690c45883fc5dafd0f455f215de59b18095bc4f37` |
| binary | `30fa47cb984d0f250205587b9583097bbff00ea3a233cfa9b9aec1c017e0e8bb` |
| baseline | `580ea1e2eebf4a29849a014ca7851722b6d4f856934cc3c9aab4cf508df51326` |
| baseline_binary | `e7110895f432313309ad5fc4e4636d211d423e60f48a70808133f5e64db3eade` |
| gates | `4dedf9cb4d64122b279e372282c0790f23c3ba3c248bc85bd3da344b7e63afa0` |
| plan | `adccd9473af2c9c45143ca253e84af17c9b63a2cd67f1b0c3bcbd85742ce7d16` |
| splits | `ab16d84b98b2a70dae582820f4f3d2265ad5c81002ca7295525909fb5c87920b` |
| development | `5556539a7e1a3aa27f34ed5317696a18e3f2623c96102864fcc18fec7abc2287` |
| rows | `694689029a365617751eb1ba920047f54030f11b8d2ff479aca288426c7ec5a2` |
| calibration | `f6b1fd04a564c4b45de23ecbe9d9f1f270fd00b61a99e84fe99c0e7d2a968ad6` |
| gold | `e0f23d83608b5b345e9288885e5fb4e9e5ce4431d7e8a0ed6e8e98db0bf932f7` |
| latency | `44ddb950ca4f11cb6e3c76c7d14651eb92ded98201504a799280236186bfc8a0` |
| audit | `ec7b6566e05b13a052caa1255e5a4a38e65e9f4af2bdbb6574d89eea5f6abd53` |
| cohort | `3e7654524d58de7e915518f49daeaaf83e9d5ae109624e0356e08a4437bd1523` |
| normalized_manifest | `ae9afca4fc8178fa782cb47be37d2afb818691073c963b3a833735c5c5effbc1` |

## Sealed qualification (`qualification-02`, spent once)

Kimi 3.1 Pro issued `APPROVE_SEALED_SPLIT` for commit `94f30cca`, and
`qualification-02` ran once across 120 fresh balanced layouts (`1,440` matched
pairs, `0` warnings, `0` faults, negative controls `PASS`, all `7/7` gate
predicates `PASS`). Kimi 3.1 Pro then independently recomputed all `42/42`
metric groups and bootstrap intervals and issued `APPROVE_LIVE_SCREEN`.

- Overall: candidate `0.5052` vs baseline `0.1385`, gain **`+0.3667`**, 95% CI
  `[+0.3135, +0.4188]` (`663` wins, `15` ties, retention `54/98`, conversion
  `541/1,250`)
- Non-mirror: `0.4937` vs `0.1444`, gain **`+0.3493`**, CI `[+0.2764, +0.4243]`
- `P=2`: `0.6938` vs `0.3563` (`+0.3375`, CI `[+0.2344, +0.4313]`) · `P=2`
  Relay `+0.2500` (`[+0.0375, +0.4625]`)
- `P=3`: `0.4844` vs `0.0500` (`+0.4344`, CI `[+0.3406, +0.5219]`) · `P=3`
  Sweep `+0.2125` (`[+0.0250, +0.3875]`)
- `P=4`: `0.3375` vs `0.0094` (`+0.3281`, CI `[+0.2562, +0.4062]`) · `P=4`
  Relay `+0.1750` (`[+0.0750, +0.3000]`)
- Match latency: turn-0 max `13.76 ms`, later max `12.27 ms` (`1000/100 ms`)
- Report SHA-256: `7dff1ff0257c480b0b53ac99989ae27903f62b67b7f54fe8e55a1f4a73340ca0`
- Rows SHA-256: `65b65f64a50ded8e0a9a6dce2eb9c17e52583fca5fb8e8a6146ab1079c3b4d16`

## Gold live screen (30 pairs / 60 games, `--work-plan` copy)

Executed serially through the shared scheduler using local factory auto-pace
commit `79f9469` (`factory/job.py` + `factory/tests/test_m8_hardening.py` only;
zero product changes since `94f30cca`). Frozen `GOD-002.plan.json` remained
unchanged at `adccd9473af2c9c45143ca253e84af17c9b63a2cd67f1b0c3bcbd85742ce7d16`.

- **Verdict:** **`PASS`** (`30/30` complete, `60/60` games, `0` candidate
  faults, `0` baseline faults)
- **Overall:** candidate **`28-0-2`** vs baseline **`16-0-14`**, **`12`**
  improved, **`18`** unchanged, **`0`** worsened, mean gain **`+0.4000`**
  (threshold `+0.1000`)
- **`P=2` (6 pairs):** `6-0-0` vs `3-0-3`, mean gain **`+0.5000`**
- **`P=3` (12 pairs):** `11-0-1` vs `7-0-5`, mean gain **`+0.3333`**
- **`P=4` (12 pairs):** `11-0-1` vs `6-0-6`, mean gain **`+0.4167`**
- **By seat:** Seat 0 `9-0-1` vs `6-0-4` (`+0.3000`), Seat 1 `10-0-0` vs
  `6-0-4` (`+0.4000`), Seat 2 `6-0-1` vs `3-0-4` (`+0.4286`), Seat 3 `3-0-0` vs
  `1-0-2` (`+0.6667`)
- Paired report SHA-256: `17af7a110f371c50db33ddde745d8c3b6181b947d08e91d929635898ee773438`
- Published artifacts: [GOD-002.paired-summary.json](../GOD-002.paired-summary.json),
  [GOD-002.paired.json](../GOD-002.paired.json),
  [GOD-002.plan.json](../GOD-002.plan.json),
  [GOD-002.gates.json](../GOD-002.gates.json), and
  [tickets.json](../../history/tickets.json).

Awaiting Kimi 3.1 Pro final independent release review (`APPROVE_RELEASE`).

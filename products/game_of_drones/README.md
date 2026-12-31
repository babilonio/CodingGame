# Game of Drones

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/game-of-drones) ·
[Local arena](arena/README.md) · [GOD-001 evidence](experiments/god001/README.md) · [GOD-002 review](experiments/god002/README.md)

**Legend, settled #52 / 223 (`25.19`, global `#52 / 4,747`) — `god-legend-01` `GOAL_REACHED` on `GOD-003` (`42165249`).** Active campaign `god-legend-01` targeted **settled Legend** (`tier == Legend`, settled, at least one sample) and reached `GOAL_REACHED`. Prior campaign `god-gold-01` targeted settled Gold and achieved `GOAL_REACHED` on its first submission (`42161909`, `GOD-001`, source `580ea1e2…`, DeepSeek V4.1 Flash / GLM-5.3). `GOD-002` (`42164948`, source `f07de62a…`, Astra 6.3 / Kimi 3.1 Pro `APPROVE_RELEASE`) climbed from `#71 / 1,116` (`26.09`, `52-0-58`) to `#1 / 1,116` (`30.44`, `60-0-50`). `GOD-003` (`42165249`, source `13094a8e…`, Astra 6.3 / Kimi 3.1 Pro `APPROVE_RELEASE`) surged to Gold `#1 / 1,116` (`33.22`, `+2.85` above the Gold Boss, `81-0-29`, `73.64%` 1st-place WR, `0` faults), promoted to **Legend**, and settled at **`#52 / 223` (`25.19`, `53-0-57`, `48.18%` 1st-place WR, `0` faults)**.

- **Wood 2 rules** (completed): `Wood 2:b01a914a040e4dfd6ad8cf901e6e896d2b9194d7207cf957a08f4cea9cd341d2`
- **Wood 1 rules** (completed): `Wood 1:76f1e5ac1db246ef6c8d6cf6b3d85cc54fe8c9ad4d1ffc9f88656f18d8baeab9`
- **Bronze rules** (completed): `Bronze:fc337258e775d438782c0bc870e52c64dd65b1ce38b4244b48fec5e8e458e200`
- **Silver rules** (completed): `Silver:6f1a5b2fb22b80a8c4cd5e9612a0513a7bbdf5232810acdf8aaf2e680f0c1e10`
- **Gold rules** (completed): `Gold:6f1a5b2fb22b80a8c4cd5e9612a0513a7bbdf5232810acdf8aaf2e680f0c1e10`
- **Legend rules** (active): `Legend:6f1a5b2fb22b80a8c4cd5e9612a0513a7bbdf5232810acdf8aaf2e680f0c1e10`

## Live release summary

Computed programmatically from the private submission archives and `telemetry.sqlite3` (`0` candidate faults across all `720` archived battles):

### `42165249` (`GOD-003`, settled Legend incumbent — `GOAL_REACHED`)

| League | Rank | Score / Boss | Battles | W-T-L (1st-place WR) | Player counts | vs Gold Boss (`1444671`) | Faults |
| --- | --- | --- | ---: | --- | --- | --- | ---: |
| **Legend** | **`52 / 223`** (`52 / 4747` global) | **`25.19 / —`** | `110` | **`53-0-57` (`48.18%`)** | `2p: 18-0-19 (37)`, `3p: 18-0-20 (38)`, `4p: 17-0-18 (35)` | `—` | **`0`** |
| **Gold** | **`1 / 1116`** (`223 / 4747` global) | **`33.22 / 30.37`** | `110` | **`81-0-29` (`73.64%`)** | `2p: 29-0-7 (36)`, `3p: 28-0-16 (44)`, `4p: 24-0-6 (30)` | `27-0-16 (43)` (`2p: 4-0-1`, `3p: 8-0-15`, `4p: 15-0-0`) | **`0`** |

### `42164948` (`GOD-002`, prior archived release)

| League | Rank | Score / Boss | Battles | W-T-L (1st-place WR) | Player counts | vs Gold Boss (`1444671`) | Faults |
| --- | --- | --- | ---: | --- | --- | --- | ---: |
| **Gold** | **`1 / 1116`** (`223 / 4746` global) | **`30.44 / 31.16`** | `110` | **`60-0-50` (`54.55%`)** | `2p: 27-0-12 (39)`, `3p: 16-0-19 (35)`, `4p: 17-0-19 (36)` | `24-0-35 (59)` (`2p: 5-0-2`, `3p: 9-0-15`, `4p: 10-0-18`) | **`0`** |

### `42161909` (`GOD-001`, prior archived release)

`327-0-63` (`83.85%` 1st-place overall) across `390` battles:

| League | Rank | Score / Boss | Battles | W-T-L (1st-place WR) | Player counts | Faults |
| --- | --- | --- | ---: | --- | --- | ---: |
| Wood 2 | promoted | — | `27` | `27-0-0` (`100.00%`) | `2p: 27` | `0` |
| Wood 1 | promoted | — | `53` | `53-0-0` (`100.00%`) | `2p: 25, 3p: 28` | `0` |
| Bronze | promoted | — | `90` | `89-0-1` (`98.89%`) | `2p: 22, 3p: 30, 4p: 38` | `0` |
| Silver | `1 / 1647` | `28.74 / 20.59` | `110` | `106-0-4` (`96.36%`) | `2p: 46, 3p: 30, 4p: 34` | `0` |
| **Gold** | **`71 / 1116`** (`293 / 4746` global) | **`26.09 / 31.66`** | `110` | **`52-0-58` (`47.27%`)** | `2p: 30, 3p: 37, 4p: 43` | **`0`** |

## Protocol

`P` players (`2..4`), `ID = 0..P-1`, `D` drones per player (`3..11`), `Z`
zones (`4..8`, always `Z > P`), map `4000x1800`, zone radius `100`, maximum
speed `100` per round, `200` rounds, `1000 ms` on turn 0 and `100 ms`
afterwards. Initialization is one header line `P ID D Z` followed by `Z`
zone-centre lines. Every turn supplies `Z` owner lines (`-1` or player id)
and `P*D` integer drone positions; the bot emits exactly `D` destination
lines `X Y` inside the map.

The local referee in `arena/referee.py` models double-precision internal
positions, unit-vector movement capped at 100 units per round, display
rounding half-up, inclusive radius-100 zone occupancy, unique-strict-maximum
ownership (ties retain the current owner), and 200 rounds of scoring. The
[Gold experiment](experiments/god002/gold.py) preserves subpixel offsets on
stationary orders and checks occupancy on rounded positions. It reproduces
all 110 archived Gold battles. For earlier diagnostic traces, `arena/replay_parity.py` reconstructs the observed
initial state from the candidate's compile-time-gated `GOD_IN` trace and
verifies every traced input and the terminal scores.

## Offline foundation

- `bot.cpp` and `reference.py` are the frozen nearest-zone-centre baseline
  port pair; ties retain the lowest zone index.
- `contracts.py` validates variable `D` line counts, all `P/D/Z` bounds,
  non-overlapping zones, owner ranges, positions and in-map destinations.
- `arena/panel.py` provides three distinct deterministic families (`swarm`,
  `defend`, `auction`) plus the baseline for calibration and development.
- `experiments/god001/candidate.cpp` is the standalone C++17 candidate with
  edge ETA, minimum-hold defense, opportunistic multi-drone captures,
  border-edge staging inside radius 100 toward the next strategic zone,
  hysteresis, deadline guard and legal fallback. The frozen binary is
  `build/game_of_drones/candidate` (compiled without `TRACE_INPUT`); the
  trace-enabled source is the exact prefix `#define TRACE_INPUT\n` plus the
  candidate in `build/game_of_drones/diagnostic.cpp`.
- `experiments/god001/panel.py` owns private splits, calibration,
  development-01, latency and the reserved qualification-01 runner.

Run the standard offline checks:

```sh
make PRODUCT=game_of_drones phase2
python3 -m products.game_of_drones.experiments.god001.panel build
python3 -m products.game_of_drones.experiments.god001.panel calibration
python3 -m products.game_of_drones.experiments.god001.panel latency
python3 -m products.game_of_drones.experiments.god001.panel development
```

Private SQLite state and reports live under the ignored product directories
`runs/game_of_drones/` and `build/game_of_drones/`. Campaign `god-gold-01`
reached `GOAL_REACHED`, and active campaign `god-legend-01` tracks the push
to settled Legend in `runs/game_of_drones/campaigns.sqlite3`; tickets
`GOD-001`, `GOD-002`, and `GOD-003` are in `history/tickets.json` and
`runs/game_of_drones/tickets.sqlite3`. See
[GOD-001 evidence](experiments/god001/README.md),
[GOD-001.gates.json](experiments/GOD-001.gates.json),
[GOD-002 review](experiments/god002/README.md),
[GOD-002.gates.json](experiments/GOD-002.gates.json),
[GOD-003 review](experiments/god003/README.md), and
[GOD-003.gates.json](experiments/GOD-003.gates.json).

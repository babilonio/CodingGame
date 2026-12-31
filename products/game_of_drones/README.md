# Game of Drones

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/game-of-drones) ·
[Local arena](arena/README.md) · [GOD-001 evidence](experiments/god001/README.md) · [GOD-002 review](experiments/god002/README.md)

**Gold, settled #71 / 1,116 (`26.09` vs boss `31.66`, global `#293 / 4,746`) — `GOAL_REACHED` on first release (`42161909`).** Campaign `god-gold-01` targets **settled Gold** (`tier == Gold`, settled, at least one sample), not Legend, and achieved `GOAL_REACHED` on its very first submission (`GOD-001`, source `580ea1e2…`, verified readback). Implementer: DeepSeek V4.1 Flash; independent reviewer: GLM-5.3 (`APPROVE_RELEASE`).

- **Wood 2 rules** (completed): `Wood 2:b01a914a040e4dfd6ad8cf901e6e896d2b9194d7207cf957a08f4cea9cd341d2`
- **Wood 1 rules** (completed): `Wood 1:76f1e5ac1db246ef6c8d6cf6b3d85cc54fe8c9ad4d1ffc9f88656f18d8baeab9`
- **Bronze rules** (completed): `Bronze:fc337258e775d438782c0bc870e52c64dd65b1ce38b4244b48fec5e8e458e200`
- **Silver rules** (completed): `Silver:6f1a5b2fb22b80a8c4cd5e9612a0513a7bbdf5232810acdf8aaf2e680f0c1e10`
- **Gold rules** (completed): `Gold:6f1a5b2fb22b80a8c4cd5e9612a0513a7bbdf5232810acdf8aaf2e680f0c1e10`

## Live release summary (`42161909`, `GOD-001`)

Computed programmatically from the `390` archived battles in the private submission archive (`0` candidate faults across every battle; `327-0-63`, `83.85%` 1st-place overall):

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
reached `GOAL_REACHED` in `runs/game_of_drones/campaigns.sqlite3`; ticket
`GOD-001` is in `tickets.json` and `runs/game_of_drones/tickets.sqlite3`.
See [GOD-001 evidence](experiments/god001/README.md) and
[GOD-001.gates.json](experiments/GOD-001.gates.json).

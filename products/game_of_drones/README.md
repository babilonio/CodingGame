# Game of Drones

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/game-of-drones) ·
[Local arena](arena/README.md) · [GOD-001 evidence](experiments/god001/README.md)

The active starting context is **Wood 2** (`Wood 2:b01a914a040e4dfd6ad8cf901e6e896d2b9194d7207cf957a08f4cea9cd341d2`)
with no prior submission or battle. Campaign `god-gold-01` targets **settled
Gold** (`tier == Gold`, settled, at least one sample), not Legend.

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
exact display rounding/truncation choice is marked for confirmation from the
live diagnostic trace; `arena/replay_parity.py` reconstructs the observed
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
is tracked in `runs/game_of_drones/campaigns.sqlite3`; ticket `GOD-001` is in
`tickets.json` and `runs/game_of_drones/tickets.sqlite3`. All live calls
remain blocked behind independent review in `experiments/god001/README.md`.

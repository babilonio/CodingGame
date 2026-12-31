# Local Game of Drones arena

`referee.py` is a deterministic, dependency-free local referee for the
current `Game of Drones` statement:

- Map `4000 x 1800`, zones have radius `100`, drones move at most `100`
  units per round, and a game lasts `200` rounds.
- `P = 2..4` players, `D = 3..11` drones per player, `Z = 4..8` zones with
  `Z > P`. Layouts and parameters are derived deterministically from a seed.
- Each drone moves toward its integer destination along the exact unit
  vector; if the remaining distance is at most `100` it lands on the
  destination. Internal positions are IEEE-754 doubles and displayed
  coordinates are rounded half-up (`Java Math.round`). **Live trace
  diagnostics must confirm the display rounding/truncation choice;**
  `replay_parity.py` reconstructs the observed initial state from the
  `GOD_IN` trace and checks every traced input plus the terminal scores
  against the local model.
- A zone's controller is the unique strict maximum drone count inside the
  circle; ties (including all-zero and enemy-versus-enemy ties) leave the
  controller unchanged. Each player scores one point per owned zone after
  every round.

`panel.py` provides three distinct deterministic opponent families:
`swarm` (greedy nearest-zone spread), `defend` (guarded hold-and-reinforce)
and `auction` (minimum-slot multi-drone flip hunter). `session.py` runs
strict per-turn subprocess sessions for binaries and in-process policies.
`replay_parity.py` is offline-only and inspects JSON test-game logs:

```sh
python3 -B -m products.game_of_drones.arena.replay_parity diagnostic-1.json diagnostic-2.json
```

The private splits, calibration and matrices are managed by
`products/game_of_drones/experiments/god001/panel.py`; see that experiment's
README for the review barrier and read-only audit commands.

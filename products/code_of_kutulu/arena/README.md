# Offline 4-player Wood 3 arena

`referee.py` implements a deterministic 4-player Wood 3 referee matching the
coordinator-executed optionless discovery trace (game `957558972`). `replay_parity.py` validates diagnostic live traces
read-only against that model, including fail-closed negative controls.

## Live-confirmed mechanics (2026-12-31 probe)

- **Turn 0 has no wanderers.** Spawn waves resolve at the end of turns
  `0, 5, 10, ...` (5-turn cadence in this Wood 3 trace). Every spawn point tied
  for maximum minimum Manhattan distance to the **start-of-turn** alive
  explorers spawns a minion (all four spawns tied on turn 0; later two ties
  spawned two minions).
- **Spawn countdown.** New minions appear next turn in `SPAWNING` state with
  countdown `2`, then `1`, then become `WANDERING` with full `wandererLifeTime`
  (`40`). Life timers decrement each turn and expire at zero.
- **Movement and targeting.** Explorers move first along BFS shortest paths.
  Wandering minions target the nearest alive explorer by **shortest-path BFS
  distance** (not Manhattan) after explorer movement, then step one cell along
  any BFS shortest branch. Live tie-breaking is not a fixed direction priority:
  across the three diagnostic traces the same position/target chose both `up`
  and `left` on different steps, and `wanderer 6` (diag 1, turn 3) and
  `wanderer 22` (diag 2, turn 81) each selected an alternate shortest branch to
  the local deterministic order. Local deterministic games use
  `up, right, down, left`; `replay_parity` validates that each live step is a
  shortest-path step toward some nearest target and follows the live branch.
  Target display is `-1` only for freshly converted minions, a dead previous
  target, or continuation of an untargeted state; non-`-1` targets must be an
  alive nearest-distance explorer (equal-distance target ties allowed).
- **Spooks and sanity.** A wandering minion that shares a cell with explorers
  after both move spooks every explorer on that cell (`-20` each) and vanishes.
  Passive decay (`3` lonely, `1` grouped by Manhattan `<= 2` ignoring walls)
  uses **post-movement** positions and resolves after spooks. Invalid
  `MOVE` targets (wall, out of bounds, current cell) wait; the trace summary
  uses `Invalid move from $<id>`.
- **Elimination, score and turns.** Dead explorers vanish from the next input.
  Score is the zero-based index of the last turn acted (`frames_by_agent ==
  scores + 1`): probe scores `[88, 69, 87, 56]` with action frames
  `{0:89,1:70,2:88,3:57}`, ranking `[0,2,1,3]`, 89 turns / 305 frames. The
  trace gave the sole survivor one final turn (turn 88) before ending, while
  its sanity was still `44`; the referee models that final survivor turn and
  records a residual caveat that a hidden turn cap cannot be ruled out from one
  trace. Tooltip text for all four eliminated/ended explorers was
  `$<seat> frightened to death`.
- **Diagnostic stderr.** Per-frame stderr is complete and has its final
  trailing newline stripped (89/89 agent-0 frames without trailing newline;
  no missing/truncated `COK_MAP` or `COK_IN` lines). `factory.replay inspect`
  flags `suspected_truncation` from the missing final newline heuristic, not
  actual data loss (`19,097` bytes across 89 frames, every frame parseable).

## Offline arena roles

`panel.py` defines the frozen baseline policy plus three distinct deterministic
opponent families (`kiter`, `turtle`, `shadow`) and strict subprocess/Python
game runners. `splits.py` manages private disjoint reservations
and the spent ledger under ignored `runs/`. `calibration` (8 layouts) and
`development-01` (12 layouts) were re-run after the referee correction because
the local transition model changed; `qualification-01` (16 layouts) remains
unspent and unreported until independent review.

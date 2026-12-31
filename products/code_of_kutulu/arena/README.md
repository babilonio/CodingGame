# Offline 4-player Wood 3 arena

`referee.py` implements a deterministic 4-player Wood 3 simulator used only for
offline product development. `panel.py` defines the frozen baseline policy and
three distinct deterministic opponent families (`kiter`, `turtle`, `shadow`)
plus `play_python` (calibration) and `play_role` (strict C++ subprocess sessions
against three copies of an opponent family). `splits.py` manages private,
disjoint `SplitRegistry` reservations and a spent ledger under ignored `runs/`.

## Referee assumptions requiring live-trace confirmation

1. **Map generation and starts.** Layouts use seeded connected walkable maps
   within `10..24 x 10..20`, `0..8` spawn cells `w`, and four distinct seeded
   start cells. Unknown map characters are treated as walkable. Live server map
   templates and spawn selection are not yet observed.
2. **Shortest-path tie-breaking.** Movement follows a BFS shortest path with
   direction priority `up, left, right, down`; unreachable or out-of-bounds
   `MOVE` targets wait.
3. **Wanderer spawn cadence and first turn.** If any `w` exists, one spawning
   minion begins at turn 0 on the spawn cell maximizing minimum Manhattan
   distance to alive explorers (ties row-major), with timer
   `wandererSpawnTime`. When that timer reaches zero it becomes wandering with
   `wandererLifeTime`; the next spawning minion is created immediately.
4. **Resolution order.** Explorers move simultaneously first; wandering
   wanderers retarget the nearest alive explorer by Manhattan distance (ties
   lowest seat) and step along BFS shortest path; spooks apply to every explorer
   on a wanderer's cell and remove it; timers convert or recall wanderers;
   spawn wave advances; then passive group/lonely sanity decay applies to all
   explorers alive before decay. A group spook adds 20 sanity loss per spook.
5. **Ranking and ties.** Survival turns count full completed turns while alive.
   The game ends when at most one explorer remains alive. Equal maximum survival
   is a draw with no identifier tie-break. Live server tie/ranking resolution is
   unobserved.
6. **Wanderer target field.** `param2` is recomputed as the nearest alive
   explorer id each turn; live retargeting and movement order may differ.

`calibrate.py` plays baseline and families in mixed 2-vs-2 tables (two baseline
seats, two family seats, four rotations) on `calibration` (8 layouts, 96 games).
`candidate` development uses `development-01` (12 layouts, all 4 seats, 4
opponent fields, 2 roles = 384 games). `qualification-01` remains reserved,
unregistered in the spent ledger and untouched.

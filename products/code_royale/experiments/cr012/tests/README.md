# CR-012 regression fixtures and candidate smoke tests

Offline-only tests for the CR-012 research experiment. Nothing here edits
`candidate.cpp`, CR-011 files, or any ranked/production bot. Builds go to
`/tmp/opencode/cr012-tests-build` by default.

## Files

| File | Purpose |
|---|---|
| `mechanics_regression_test.cpp` | Deterministic synthetic fixtures against the audited `cr011/w0/physics/sim_adapter.hpp` Gold profile: new-tower first shot, tied nearest Knights, mine demolition before payout, spawn offsets + Gold/Converged collision separation, contested-site parity, and close-raid legal/illegal builds. |
| `candidate_smoke.cpp` | Includes a candidate with `CR011_OFFLINE` defined and uses the revision-11 `crown::Player` / `World` / `Order` interface. Checks command legality, 18-turn cool-down after an interrupted project, and training invariance from identical public state. Compiled with `-DCR012_MODE=0/1/2`. |
| `run_mechanics_tests.sh` | Strict C++17 (`-O2 -Wall -Wextra -Wpedantic -Werror`) and ASan+UBSan builds/runs of the mechanics fixture. |
| `run_candidate_smoke.sh` | Builds/runs `candidate_smoke.cpp` for modes 0, 1 and 2 (strict and sanitized) and compares the deterministic `--signature` training transcript across the three modes. |
| `run_all_tests.sh` | Runs both suites. |

## Commands

From the repository root:

```sh
bash products/code_royale/experiments/cr012/tests/run_all_tests.sh
```

Or separately:

```sh
bash products/code_royale/experiments/cr012/tests/run_mechanics_tests.sh
bash products/code_royale/experiments/cr012/tests/run_candidate_smoke.sh
```

`run_candidate_smoke.sh` uses `cr012/candidate.cpp` when it exists and falls
back to `cr011/r11/candidate.cpp` otherwise. To force a specific candidate
(for example the fallback), pass its path:

```sh
bash products/code_royale/experiments/cr012/tests/run_candidate_smoke.sh \
  products/code_royale/experiments/cr011/r11/candidate.cpp
```

Environment overrides: `CXX` selects the compiler, `CR012_BUILD_DIR` selects
the temporary build directory, and `CR012_NO_SANITIZER=1` skips the sanitizer
builds.

## `CR012_MODE`

The macro is passed as `-DCR012_MODE=0`, `1` or `2` to the candidate. The
planned slots are mode 0 (control / revision-11 behavior), mode 1
(movement-only planning), and mode 2 (movement plus construction planning);
the smoke suite only requires the shared invariants, not that actions differ.
The `--signature` training transcript must be byte-for-byte identical across
all three modes for identical public-state sequences.

## Limits

- Synthetic fixtures use the Gold profile and one- or two-site custom maps;
  they are regression anchors, not live-physics or match-outcome evidence.
- The candidate smoke world is a simplified public-state driver (queen
  movement, simple construction/upkeep and training timers; no full combat,
  spawns, or opponent simulation). It verifies protocol legality and
  invariants, not score parity.
- No network, live games, validation, holdout or qualification splits are
  used.

# CR-011 Wave 0 · DS-0D — PublicView Contracts, Split Registry & Latency Harness

Offline-only measurement foundation for CR-011. No network or CodinGame API
calls are made, and no frozen control or other worker directory is modified.

## Files

| File | Role |
| --- | --- |
| [`public_view.hpp`](public_view.hpp) | Header-only, multi-TU-safe `cr011::PublicView`, `PublicSite`, `PublicUnit`, `QueenAction`, `TrainAction`, `Decision`, `IPolicy`/`IOpponent`, generic `ControlAdapter<PlayerT>`, strict protocol parsing/formatting and fail-closed visibility. Contains no frozen-control includes or out-of-line definitions. |
| [`controls.hpp`](controls.hpp) | Lightweight frozen-control facade: `ControlId`, `control_name(ControlId)`, `make_control(ControlId)`. |
| [`controls.cpp`](controls.cpp) | Single translation unit that includes frozen CR-005/007/008/009/010 read-only under isolated namespaces with `LOCAL_ARENA` (`main` suppressed). Link once per binary. |
| [`test_public_view.cpp`](test_public_view.cpp) | C++17 unit, missing/ambiguous-queen visibility, hidden-state mutation, direct `strategy::Player::play` equivalence and strict protocol parsing/formatting tests. |
| [`test_multi_tu_a.cpp`](test_multi_tu_a.cpp), [`test_multi_tu_b.cpp`](test_multi_tu_b.cpp) | Multi-TU compile/link integration test including `public_view.hpp`, `controls.hpp`, physics adapter and metrics header, and exercising `observe_public_view(game, seat)` with `cr011::physics::Game`. |
| [`splits.py`](splits.py) | Deterministic split generator and exclusion registry. Accepts optional `--runs-dir <path>` on the CLI only. |
| [`calibration.seeds`](calibration.seeds) | 96 fresh layouts, exactly 6 per starting HP `25..100`, RNG seed `2026122711`. |
| [`dev.seeds`](dev.seeds) | 96 fresh layouts, exactly 6 per starting HP `25..100`, RNG seed `2026122712`. |
| [`spent_splits.json`](spent_splits.json) | Public spent-split names/hashes, allocated calibration/dev records, reserved validation/qualification records, and aggregate excluded count. No private seeds, filenames or paths. |
| [`splits.sha256`](splits.sha256) | SHA-256 digests of `calibration.seeds`, `dev.seeds` and `spent_splits.json`. |
| [`matrix_contract.py`](matrix_contract.py) | Reusable 48-bit seed, exact matrix, cache digest, semantic physics, integer bootstrap and `g++ -MM` manifest/compile contract module. |
| [`latency_runner.py`](latency_runner.py) | Standalone turn-0/per-turn latency, `<100,000`-byte size check and standalone-vs-adapter stdin/stdout equivalence runner. |
| [`test_contracts.py`](test_contracts.py) | Python regression suite for seed/cache/physics/zero-CI/split/latency attacks. |

## Public observation contract

`cr011::PublicView` carries only the fields visible through the protocol:
1-based `turn`, `remaining` turns (including the current one), own `gold`,
own `touched` site id, and perspective-rotated `sites`/`units` snapshots.
`PublicSite.side` is `0` own, `1` enemy, `-1` neutral; `kind` is `-1` empty,
`0` mine, `1` tower, `2` barracks; `value` is mine rate, tower HP or barracks
timer; `sub` is barracks subtype. `PublicUnit.side` is `0` own / `1` enemy and
`type` is `-1` queen, `0` knight, `1` archer, `2` giant.

Visibility enforces the simulator/protocol 300-unit fog rule: any site not
owned by the observer and at distance `>= 300` from the own queen has
`gold=-1`, `cap=-1`, and mine `value=-1`. Tower HP and barracks timers remain
public. Visibility fails closed: if the own queen is missing or ambiguous
(zero or multiple own queen units), every non-owned site has its hidden
resource fields masked. No seed, enemy gold, hidden reserves, simulator state,
future state or candidate identity is present.

`observe_public_view(game, seat, total_turns)` extracts this view through a
template on `Game::observe` without exposing simulator headers in the public
contract; the two-argument overload uses `game.spec.turns` for
`cr011::physics::Game`. `make_public_view(...)` builds/sanitizes a view from
raw public lists. `IPolicy` (aliased as `IOpponent`) exposes
`Decision play(const PublicView& view)`. `controls.hpp` /
`controls.cpp` expose `make_control(ControlId)` wrapping each frozen control
(`CR005`…`CR010`) and reconstructing the exact frozen `Site`/`Unit` vectors in
observation order.

`format_decision(const Decision&)` emits the exact newline-terminated
two-line protocol output: `WAIT|MOVE x y|BUILD id TYPE` followed by
`TRAIN [id ...]`. `parse_queen_action` / `parse_train_action` enforce exact
single-space token boundaries, reject malformed/overflowing integer tokens
such as `BUILD 1MINE`, and require canonical non-negative ids.

## Splits and exclusion ledger

`calibration.seeds` and `dev.seeds` each contain 96 unique effective 48-bit
seeds (6 per each of the 16 HP values `25,30,...,100`) with zero effective
48-bit overlap between them or with the exclusion set. Distribution seeds are
distinct: `2026122711` and `2026122712`.

The exclusion set unions all prior public Code Royale sources:
`cr005/{development,holdout}.json`, `cr006/manifest.json`,
`cr007/{dev,holdout}.seeds`, `cr008/{dev,holdout}.seeds`,
`cr009/{dev,holdout}.seeds`, `cr009/splits.py` `LIVE_AND_DIAG_SEEDS`,
`cr010/holdout.seeds`, `git grep seed=` in `HEAD` and `ab8f1f8`, plus the
optional read-only `--runs-dir` recursive scan supplied at runtime.

- **Excluded unique effective 48-bit seeds:** `1,268` (>= `1,240`).
- **Public spent-split entries recorded in ledger:** `14` public names/hashes.
- **Allocated splits:** `cr011/calibration` (96), `cr011/dev` (96).
- **Reserved and unopened:** `cr011/validation` (160),
  `cr011/final_qualification` (480). Neither file is generated here.
- The committed seed-file digests are in [`splits.sha256`](splits.sha256).

## Matrix and cache contracts (`matrix_contract.py`)

* Effective seed identity is `seed & ((1 << 48) - 1)`; raw and effective
  duplicates are rejected by `load_seeds` and `validate_matrix`.
* CSV parsing accepts exactly canonical score tokens `0`, `0.5`, `1` and the
  exact 32-column arena schema. `validate_matrix` enforces exact key equality
  (missing/extra/duplicate keys rejected) and `validate_required_groups`
  fails closed on empty groups / zero denominators.
* Shared `validate_row_schema` / `validate_row_semantics` enforce all schema,
  type, enum, flag, non-negative and physics bounds identically for in-memory
  rows and CSV round-trips. Empty expected matrices/groups fail closed.
* `validate_row_semantics` enforces turn bounds, HP bounds derived from
  `hp_for_seed`, score/HP agreement, death flags, purchase/batch/late bounds,
  queen-action and idle bounds, first-turn/spawn latency, gold conservation,
  mined-gold and hit upper bounds, warning-free late request consistency, and
  causal production/combat invariants (Knight/Giant barracks before purchases,
  hit/Giant-strike production sources, HP damage needing a damage source, and
  first-turn HP immutability).
* Cache files use a `.sha256` JSON sidecar binding both CSV bytes and the
  dependency manifest digest. `validate_cached_matrix` rejects missing,
  corrupt or mismatched sidecars, and still runs full parse/semantic checks
  even when a corrupted CSV has a matching sidecar.
* `bootstrap_ci_exact` works only in integer half-points and resamples whole
  layouts; `ci_lower_meets_exact` / `ci_lower_positive_exact` /
  `gain_gate_exact` compare exact integer/Fraction values. A zero lower bound
  always fails a strict lower-bound gate regardless of floating-point noise.
* `CompileSpec` builds `g++ -MM` transitive manifests using the exact compile
  flags (`-std=c++17`, `-O2`, warning flags, defines, include dirs) plus the
  pinned compiler version, strips ambient compiler search variables (`CPATH`,
  `CPLUS_INCLUDE_PATH`, `C_INCLUDE_PATH`, `OBJC_INCLUDE_PATH`, `COMPILER_PATH`,
  `GCC_EXEC_PREFIX`) in both `-MM` and compile subprocesses, and records that
  policy in the manifest. `compile_spec` derives binary cache paths from that
  manifest and verifies a `.bin.sha256` binary digest sidecar before reuse,
  rebuilding missing, mismatched, empty or truncated cached executables.
* Private `--runs-dir` scans raise on unreadable entries, non-regular files or
  files larger than 5 MiB, and parse signed seed tokens safely. `latency_runner`
  drains stdout at process exit and rejects any trailing bytes/lines.

## Latency and equivalence baseline

Measured with release build (`g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror`)
on the default three 32-turn synthetic scenarios (`economy`, `raid`, `late`;
96 turns per bot, 93 non-initial turns). Both standalone binaries and their
`ControlAdapter` protocol drivers passed byte-for-byte stdin/stdout
equivalence and 96/96 protocol grammar checks.

| Bot | Source bytes | Turn-0 ms (max) | Per-turn p50 | p95 | p99 | max | Equivalence | `<100,000` / `<1000` / `<50` ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| CR-005 (`releases/42109365.cpp`) | 12,475 | 1.397 | 0.052 | 0.094 | 0.132 | 0.132 | PASS (96/96) | PASS |
| CR-010 (`cr010/candidate.cpp`) | 16,809 | 1.107 | 0.134 | 0.155 | 0.162 | 0.162 | PASS (96/96) | PASS |

Command used:

```sh
python3 products/code_royale/experiments/cr011/w0/contracts/latency_runner.py \
  --source products/code_royale/releases/42109365.cpp
python3 products/code_royale/experiments/cr011/w0/contracts/latency_runner.py \
  --source products/code_royale/experiments/cr010/candidate.cpp
```

## Verification performed

```sh
# Strict C++17 compile (link controls.cpp once)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr011/w0/contracts/test_public_view.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w0/contracts/test_public_view

# ASan + UBSan
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror \
  -fsanitize=address,undefined -fno-sanitize-recover=all \
  products/code_royale/experiments/cr011/w0/contracts/test_public_view.cpp \
  products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w0/contracts/test_public_view_asan

# Multi-TU compile/link (repeat with -O1 -g -fsanitize=... for sanitizers)
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -c products/code_royale/experiments/cr011/w0/contracts/test_multi_tu_a.cpp \
  -o build/cr011/w0/contracts/multi_tu/a.o
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -c products/code_royale/experiments/cr011/w0/contracts/test_multi_tu_b.cpp \
  -o build/cr011/w0/contracts/multi_tu/b.o
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  -c products/code_royale/experiments/cr011/w0/contracts/controls.cpp \
  -o build/cr011/w0/contracts/multi_tu/controls.o
g++ build/cr011/w0/contracts/multi_tu/a.o \
  build/cr011/w0/contracts/multi_tu/b.o \
  build/cr011/w0/contracts/multi_tu/controls.o \
  -o build/cr011/w0/contracts/multi_tu/test_multi_tu

# Python regression suite
python3 -m unittest -v \
  products/code_royale/experiments/cr011/w0/contracts/test_contracts.py

# Split generation (optional local private scan path is CLI-only)
python3 products/code_royale/experiments/cr011/w0/contracts/splits.py \
  --runs-dir <local-runs-path>

# Hygiene
python3 -m factory.publish hygiene --staged
```

Observed: strict compile clean; ASan+UBSan `105` checks pass; multi-TU strict
and ASan+UBSan link/run clean; 18 Python contract tests pass; repeated C++
runs and repeated split generation match byte-for-byte; staged hygiene reports
`0` issues.

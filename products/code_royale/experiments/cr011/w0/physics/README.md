# CR-011 Wave 0 · Physics adapter, mechanics tests and drift profiles

Offline-only worker deliverable (`DS-0B`). No network or CodinGame API calls,
no edits outside this directory, and `cr008/sim.hpp` is read-only and
unmodified (`SHA-256 d959c761ecb156cc395aaf834870cbb1ec3424f9b51f21e076679f50d69e19ca`).

## Deliverables

| File | Purpose |
|---|---|
| `sim_adapter.hpp` | `cr011::physics::Game` / `Profile` adapter modeling the audited Gold physics with four fixed profiles, monotonic per-side batch identity and header-only `TurnTelemetry` emission. |
| `mechanics_test.cpp` | Kotlin-pinned 200-turn / 30-HP mechanics suite, exact `cr008` parity streams, rotational symmetry, determinism and non-degenerate drift checks. |
| `audit_50_games.cpp` | Stdio replay command-stream audit runner across the four profiles with policy-prefix measurement. |
| `run_physics.py` | Offline loader/runner accepting `--runs-dir <path>`; emits sanitized aggregate JSON only. |
| `audit_50_games.json` | Tracked aggregate 50-game fidelity table and source hashes (no private paths, nicknames, seeds or raw frames). |

## Fixed profiles

| Profile | Turns | Knight HP | Birth sweeps | Spawn jitter | Classification |
|---|---:|---:|---:|---|---|
| `gold` | 250 | 25 | 1 | none | Audited nominal Gold mechanics; exact `cr008/sim.hpp` parity. |
| `converged` | 250 | 25 | 999 | none | Alternative post-birth collision convergence; exact `cr008/sim.hpp` parity. |
| `drift_a` | 250 | 25 | 1 | ±1 px x/y | **Uncertainty stress test — NOT discovered live referee mechanics.** Exact `gold` Turn-0 map initialization; rotation-equivariant Jacobi separation during play and symmetric snapping around `(960, 500)`. |
| `drift_b` | 250 | 25 | 0 | ±2 px x/y | **Complementary adverse uncertainty stress test — NOT discovered live referee mechanics.** Exact `gold` Turn-0 map initialization; rotation-equivariant Jacobi separation during play and symmetric snapping around `(960, 500)`. |

`gold` and `converged` are verified bit-for-bit against
`royale::Game(seed, royale::liveGold)` and
`royale::Game(seed, royale::Profile{250, 25, 999})` across multi-seed
command streams in `mechanics_test.cpp`.

### Drift perturbation contract

Both drift profiles are deterministic functions of
`(effective_48bit_seed, seat_normalized, turn, event_idx)`:

- `effective_48bit_seed = static_cast<uint64_t>(seed) & ((1ULL << 48) - 1)`;
- `event_idx` is the per-side spawn-unit event index;
- the hash is mixed with splitmix64 from seed, turn, event index and a
  profile-specific domain constant (different domains for `drift_a` and
  `drift_b`);
- seat 0 receives the canonical displacement `(±A, ±A)`; seat 1 receives its
  180-degree rotation `(-dx, -dy)` at the same `(seed, turn, event_idx)`.
  This preserves rotational 180° fairness under seat swap and rotation;
- entity ordering and public observation ordering are unchanged.

Both drift profiles replace the frozen sequential collision sweep with a
simultaneous/Jacobi pair-impulse pass: every pair `(i, j)` computes its push
from pre-pass positions before any body is moved, spawning sites are processed
all-batches-first, and any coincident-body tie-break uses a side-relative
heading negated by 180° between seats 0 and 1 (never a fixed `(+1, 0)` for
both seats). Clamping and snapping for drift profiles are symmetric around
`(960, 500)`; `gold` and `converged` keep the frozen `cr008/sim.hpp`
sequential sweep and round-half-up snapping bit-for-bit.

`drift_a` uses one post-birth Jacobi separation pass after all due batches
spawn, with small ±1 px placement jitter. `drift_b` uses an independent-domain
±2 px jitter and zero post-birth separation passes, leaving overlapping births
to stress threshold-sensitive contact/separation. These parameters are
deliberately labeled as stress tests, not claims about the live referee.

### Turn telemetry

`cr011::physics::TurnTelemetry` is emitted per turn in `Game::telemetry`
(and optionally via `TurnTelemetryObserver`). Every accepted `TRAIN`
purchase receives a monotonic per-side `batch_id >= 1` that is stamped onto
each spawned `Unit::batch_id` without changing Gold/Converged gameplay. Each
record includes 1-based `turn`, `accepted_purchases` (`side`, `site_id`,
`unit_type`, `batch_id`, `cost`), `completed_builds` (`side`, `site_id`,
`kind`, `sub`), `spawned_batches` (`side`, `batch_id`, `unit_type`, `count`),
`batch_engagements` (`side`, `batch_id`, `unit_type`, `target_is_queen`,
`actual_damage` as `max(0, pre_hp - post_hp)` after clamping so overkill on a
depleted Queen records `0`), `batch_ended` (`side`, `batch_id`, `unit_type`),
`queen_hp_before[2]`, `queen_hp_after[2]` and `actual_terminal_turn` (`0`
until the game reaches a terminal state, then the terminal turn).

## Kotlin-pinned vs Gold mechanics

The explicit `pinnedSpec()` (`{200, 30, 999, 0, 0}`) is test-only and is not
one of the four fixed arena profiles.

| Mechanic | Kotlin-pinned / explicit spec | Audited Gold (`gold` profile) |
|---|---|---|
| Maximum turns | 200 | 250 |
| Knight starting HP | 30 | 25 |
| Post-batch birth separation | 999 sweeps | 1 sweep (`converged`: 999) |
| Movement fifths per turn | 5 | 5 |
| Contact / collision constants | strict `< r1+r2+5`; weights 4/9/20/100 | identical |
| Tower range / damage / decay / site radius | identical | identical |
| Mine payout / exhaustion / demolition | identical | identical |
| Visibility radius / observation order | strict `< 300`, stable order | identical |
| Turn ordering / contested build parity / snapping | identical | identical |

The pinned suite tests map symmetry, radii, round-half-up (`floor(x+0.5)`),
strict 5-unit contact, collision push shares, five movement fifths, tower
range/damage/decay including site radius, mine payout/exhaustion/demolition,
strict 300-unit visibility, public observation order and turn ordering.

## 50-game offline fidelity

The audit loads 32 `CR-007`/`CR-008` replays (16 per screen: baseline and
candidate), 10 `cr006_raw` replays, and 8 completed `CR-010` Pairs 0–3
replays (baseline and candidate). `gold` reproduces the plan baseline exactly:
**589 summed abs HP error, 26/50 exact duration, 40/50 outcome signs, 0/50
exact HP pairs**, with breakdowns 376/18/25 (32), 162/4/8 (10), 51/4/7 (8).

| Profile | Corpus | Games | Sum abs HP error | Exact HP pairs | Exact duration | Outcome signs | Median prefix | Mismatches | Warnings | Faults |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gold` | `cr007` | 16 | 159 | 0 | 10 | 14 | 25.0 | 1596 | 15 | 0 |
| `gold` | `cr008` | 16 | 217 | 0 | 8 | 11 | 25.0 | 1310 | 28 | 0 |
| `gold` | `cr007_008` | 32 | 376 | 0 | 18 | 25 | 25.0 | 2906 | 43 | 0 |
| `gold` | `cr006_raw` | 10 | 162 | 0 | 4 | 8 | 25.0 | 628 | 19 | 0 |
| `gold` | `cr010_pairs_0_3` | 8 | 51 | 0 | 4 | 7 | 21.5 | 664 | 6 | 0 |
| `gold` | `all_50` | 50 | 589 | 0 | 26 | 40 | 25.0 | 4198 | 68 | 0 |
| `converged` | `cr007` | 16 | 132 | 0 | 10 | 14 | 25.0 | 1619 | 16 | 0 |
| `converged` | `cr008` | 16 | 264 | 0 | 8 | 11 | 25.0 | 1241 | 25 | 0 |
| `converged` | `cr007_008` | 32 | 396 | 0 | 18 | 25 | 25.0 | 2860 | 41 | 0 |
| `converged` | `cr006_raw` | 10 | 241 | 0 | 3 | 6 | 25.0 | 614 | 20 | 0 |
| `converged` | `cr010_pairs_0_3` | 8 | 64 | 0 | 5 | 8 | 21.5 | 673 | 5 | 0 |
| `converged` | `all_50` | 50 | 701 | 0 | 26 | 39 | 24.5 | 4147 | 66 | 0 |
| `drift_a` | `cr007` | 16 | 206 | 0 | 12 | 15 | 26.0 | 1647 | 17 | 0 |
| `drift_a` | `cr008` | 16 | 250 | 0 | 9 | 12 | 22.5 | 1651 | 30 | 0 |
| `drift_a` | `cr007_008` | 32 | 456 | 0 | 21 | 27 | 25.0 | 3298 | 47 | 0 |
| `drift_a` | `cr006_raw` | 10 | 233 | 0 | 4 | 9 | 24.5 | 639 | 17 | 0 |
| `drift_a` | `cr010_pairs_0_3` | 8 | 92 | 0 | 3 | 8 | 21.5 | 719 | 3 | 0 |
| `drift_a` | `all_50` | 50 | 781 | 0 | 28 | 44 | 24.0 | 4656 | 67 | 0 |
| `drift_b` | `cr007` | 16 | 148 | 1 | 11 | 15 | 25.5 | 1522 | 14 | 0 |
| `drift_b` | `cr008` | 16 | 248 | 0 | 10 | 12 | 23.0 | 1645 | 28 | 0 |
| `drift_b` | `cr007_008` | 32 | 396 | 1 | 21 | 27 | 25.0 | 3167 | 42 | 0 |
| `drift_b` | `cr006_raw` | 10 | 242 | 0 | 4 | 9 | 25.0 | 596 | 18 | 0 |
| `drift_b` | `cr010_pairs_0_3` | 8 | 90 | 0 | 3 | 7 | 22.5 | 644 | 4 | 0 |
| `drift_b` | `all_50` | 50 | 728 | 1 | 28 | 43 | 24.0 | 4407 | 64 | 0 |

`converged` matches the plan's CR-010 note: all eight CR-010 outcome signs
correct with summed HP error 64 (versus 51 nominal). `drift_a` and `drift_b`
preserve exact `gold` Turn-0 map coordinates and differ from `gold` and from
each other (all-50 HP error 781 vs 728, distinct outcome-sign/mismatch/warning
rows), confirming both remain realistic, non-degenerate uncertainty stress tests.
Neither drift profile is proposed as a replacement physics model.

`first_divergence_category` is recorded per profile/corpus as category counts
relative to nominal `gold` on the same recorded command stream, attributed at
the first turn where the profile's predicted policy command, queen HP,
simulation warnings or terminal status diverges, in priority order
`command_mismatch`, `queen_hp_drift`, `warning_mismatch`,
`duration_mismatch`, with `none` when the whole simulation matches gold.

## Configuration ledger (cap 6)

No hidden sweep and no behavior-changing revision beyond these retained
configurations were evaluated. Four of six slots are used.

| # | Configuration | Parameters | Outcome |
|---:|---|---|---|
| 1 | `gold` | 250 turns, 25 HP, 1 birth sweep, no jitter | Retained; exact `cr008` parity and nominal 50-game audit. |
| 2 | `converged` | 250 turns, 25 HP, 999 birth sweeps, no jitter | Retained; exact `cr008` parity, alternative convergence profile. |
| 3 | `drift_a` v2 | 250 turns, 25 HP, 1 post-spawn Jacobi pass, ±1 px seed/seat/turn/event jitter, domain `0xA5A5D00D5EED1234`, exact `gold` Turn-0 map, symmetric Jacobi play/clamp/snap | Retained stress test; non-degenerate, 180°-equivariant, deterministic. |
| 4 | `drift_b` v2 | 250 turns, 25 HP, 0 post-spawn passes, ±2 px jitter, domain `0x5A5AC0FFEE8899AA`, exact `gold` Turn-0 map, symmetric Jacobi play/clamp/snap | Retained complementary stress test; non-degenerate, 180°-equivariant, deterministic. |
| 5–6 | Unused reserve | — | — |

## Verification commands

```sh
D=products/code_royale/experiments/cr011/w0/physics
B=build/cr011/w0/physics
mkdir -p "$B"

# Strict C++17
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "$D/mechanics_test.cpp" -o "$B/mechanics_test"
"$B/mechanics_test"
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "$D/audit_50_games.cpp" -o "$B/audit_50_games"

# ASan + UBSan
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer "$D/mechanics_test.cpp" -o "$B/mechanics_test_san"
"$B/mechanics_test_san"
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer "$D/audit_50_games.cpp" -o "$B/audit_50_games_san"

# Multi-TU header smoke compile (two separate including TUs link cleanly)
cat > "$B/tu1.cpp" <<'EOF'
#include "sim_adapter.hpp"
const char* tu1_profile() {
    return cr011::physics::profileName(cr011::physics::Profile::DriftA);
}
EOF
cat > "$B/tu2.cpp" <<'EOF'
#include "sim_adapter.hpp"
#include <cstdio>
const char* tu1_profile();
int main() { std::puts(tu1_profile()); return 0; }
EOF
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -I"$D" "$B/tu1.cpp" "$B/tu2.cpp" -o "$B/tu_smoke"
"$B/tu_smoke"

# 50-game aggregate audit (private runs directory passed on CLI only)
python3 "$D/run_physics.py" --runs-dir /path/to/private/runs/code_royale
python3 "$D/run_physics.py" --runs-dir /path/to/private/runs/code_royale \
  --binary "$B/audit_50_games_san" --out /tmp/opencode/audit_50_sanitized.json

# Hygiene
python3 -m factory.publish hygiene --staged
```

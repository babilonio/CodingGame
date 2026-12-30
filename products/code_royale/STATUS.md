# Code Royale · Status and Continuation Playbook

Single operational reference for resuming Code Royale work inside the [game bot factory](../../factory/SPEC.md). Read this alongside [factory/ONBOARDING.md](../../factory/ONBOARDING.md) and [HANDOFF.md](../../HANDOFF.md) before launching new experiments, allocating splits, or running live games.

## 1. Current snapshot (29 December 2026)

| Dimension | Current state | Source of truth |
| --- | --- | --- |
| **Live ranked bot** | **CR-015** (`42147867`, SHA-256 `9a37d06fb6eb…`, `37,923` bytes) — **SETTLED LEGEND #111 / 154** (Global **#111 / 6,381**, Legend rating **`20.45`**, **`54W–54L–2D`** in Legend across 110 battles; promoted out of Gold at **`25.62`** vs. Empress Boss `25.02` with **`58W–31L–1D`**, **`0.0%` early deaths** across 90 Gold battles). Prior Gold #10 release **CR-005** (`42109365`) remains archived for rollback. | [42147867.cpp](releases/42147867.cpp) · [arena.json](history/arena.json) · [cr015-gold.json](history/cr015-gold.json) · [cr015-legend.json](history/cr015-legend.json) · [attribution.json](history/attribution.json) |
| **Verified CR-015 gates** | Sealed 480-layout qualification **46/46 PASS** (`92,160` games: **+16.88 pp** Gold panel, `701W–9D–250L` direct vs. CR-005, `2` vs. `31` early deaths, `+8.39 pp` fortress). Bounded 7-pair live screen **PASS** (`+0.1429`, `1` improved — 30–20 Empress Boss win — `6` unchanged, `0` worsened, `0` faults across `1,659` turns). Independent Neon release approval + byte-verified readback. | [cr015/final_qualification.json](experiments/cr015/final_qualification.json) · [cr015/live.json](experiments/cr015/live.json) · [cr015/review_release.json](experiments/cr015/review_release.json) · [cr015/release.json](experiments/cr015/release.json) |
| **Legend rules fingerprint** | `Legend:f6e907bb97d774da936065518b390ab12ca00d5ffd45410b4ac7ecec32f7df37` (identical statement digest to Gold). | Verified via `python3 -m products.code_royale rules --online` |
| **Settled Legend signals** | Over half of Legend games (**61 / 110**) ended at the 250-turn HP limit (`27` enemy queen kills vs. `21` own deaths, `4.55%` early deaths). Notable seat asymmetry: Seat 0 **`31W–25L` (`55.4%`)** vs. Seat 1 **`23W–29L–2D` (`42.6%`)**. | [cr015-legend.json](history/cr015-legend.json) |
| **Spent layout identities** | `3,557` historical effective 48-bit layout identities are permanently spent after CR-015's 480-layout sealed qualification (`3,077` excluded prior + `480` sealed). Never reuse for tuning or validation. | [cr015/final_qualification_split.json](experiments/cr015/final_qualification_split.json) |
| **Side experiments (excluded from CR-015)** | **CR-016** (enemy-Queen contact + barracks demolition: `-0.24 pp`, rejected) and **CR-017** (nearest-Knight tie fix from Neon review: `0.00 pp`, 0 changed rows; carry forward in `cr018+`). | [cr016/README.md](experiments/cr016/README.md) · [cr017/README.md](experiments/cr017/README.md) |

### First checks for any new agent

Run read-only verification before changing code or allocating splits:

```sh
# 1. Re-verify CR-015 sealed qualification and release readback (read-only)
cd products/code_royale/experiments/cr015
python3 qualify.py verify
python3 qualification_breakdown.py
python3 release.py check

# 2. Verify repository baselines and factory status from repo root
cd ../../../..
make PRODUCT=code_royale phase2
python3 -m factory.tickets list
```

> **League-split telemetry convention:** Submission `42147867` played 90 Gold battles before `2026-12-29T22:01:46.220Z` (`runs/factory/telemetry.sqlite3` & `runs/factory/cr015-Gold.sqlite3` → [cr015-gold.json](history/cr015-gold.json), [attribution.json](history/attribution.json)) and 110 Legend battles after (`runs/factory/cr015-Legend.sqlite3` → [cr015-legend.json](history/cr015-legend.json)). Keep future refreshes separated by promotion timestamp.
>
> **Do not touch frozen files:** Keep `bot.cpp`, `releases/*.cpp`, `cr015/candidate.cpp`, and all spent split ledgers immutable. Never reuse excluded/spent layout seeds for tuning or re-evaluation.

---

## 2. Experiment lineage (`CR-002` → `CR-017`)

| ID | Summary | Offline result | Live result / disposition | Reference |
| --- | --- | --- | --- | --- |
| **CR-002 – CR-004** | Bronze survival, anti-kiting spiral, economy recovery | Passed | Shipped (`42047344`, `42051591`, `42109100` → Bronze #70) | [README.md](README.md) |
| **CR-005** | 3-step forward tactical search + economy opening | `+39.3 pp` vs. CR-004 | **Shipped (`42109365`) · Gold #10 (live baseline)** | [CR-005.md](experiments/CR-005.md) |
| **CR-006** | Kotlin-ported sim + Gold holdout | `+2.03 pp` (CI crossed 0, late deaths doubled) | **HOLD (offline)** | [cr006/README.md](experiments/cr006/README.md) |
| **CR-007** | Partial Gold calibration + sustained production | `+15.60 pp` Gold holdout | **BLOCKED (live `-0.125`, `2–6` vs. `3–5`)** | [Gold-screens.md](experiments/Gold-screens.md) |
| **CR-008** | Empress-Boss Giant siege + endgame tuning | `+24.15 pp` Gold holdout | **BLOCKED (live `0.000`, `3–5` vs. `3–5`)** | [Gold-screens.md](experiments/Gold-screens.md) |
| **CR-009** | Knight evasion + deficit barracks priority | `+4.06 pp` (missed `+5 pp` bar) | **HOLD (offline)** | [cr009/README.md](experiments/cr009/README.md) |
| **CR-010** | Hardened CR-005 shell on 2-axis 320-layout arena | Passed 11/11 (`+7.32 pp`) | **HOLD (live `INCONCLUSIVE` on Game 9, `0/4` conversions)** | [cr010/README.md](experiments/cr010/README.md) |
| **CR-011 (r11)** | Clean redesign, 4-profile arena (`gold`, `converged`, `drift_a`, `drift_b`), 8-turn evasion beam | Passed dev & val (`+11.42 pp`), **failed 5/46 sealed** | **HOLD (offline)** | [cr011/r11/README.md](experiments/cr011/r11/README.md) |
| **CR-012** | Joint raid planner (movement + build/repair/upgrade inside search) | `+0.91` / `+1.17 pp` vs. r11 (over-converted mines) | **Dev only** | [cr012/README.md](experiments/cr012/README.md) |
| **CR-013** | Mine-protection rules inside joint raid planner | Passed dev, failed 3/46 fresh val | **FAIL (4/8 live response deadlines, turns 26–38)** | [cr013/README.md](experiments/cr013/README.md) |
| **CR-014** | 18 ms iterative-deepening deadline + 64-px spatial bin index | Passed timing (`9.32 ms` p99 `-O2`) | **Live deadline regression PASS (4/4 completed)** | [cr014/README.md](experiments/cr014/README.md) |
| **CR-015** | Ordered multi-unit contacts + Queen mass + exact separation | Dev **46/46**, Val **46/46**, **Sealed 46/46 (`+16.88 pp`, `701–9–250` vs. CR-005)** | **Shipped (`42147867`) · Gold `58W–31L–1D` (`0.0%` early deaths) → SETTLED LEGEND #111 / 154 (`54W–54L–2D`, rating `20.45`)** | [cr015/README.md](experiments/cr015/README.md) |
| **CR-016** | Enemy-Queen contact + barracks demolition in raid search | `-0.24 pp` vs. CR-015 (improved 1-turn fidelity only) | **Rejected (dev)** | [cr016/README.md](experiments/cr016/README.md) |
| **CR-017** | Nearest-Knight distance-tie selection fix | `0.00 pp` (0/2,304 rows changed vs. CR-015) | **Carry-forward bugfix for post-CR-015** | [cr017/README.md](experiments/cr017/README.md) |

---

## 3. Structural constraints and proven bottlenecks

Any continuation—heuristic, search, or learning-based—must respect these facts established by prior experiments:

1. **Deployment limits (CodinGame Gold/Legend):** Single standalone C++17 file **≤ 100,000 bytes** (`CR-015` is `37,923` bytes), CPU-only, **1,000 ms** turn 1, **50 ms** turns 2+. Strict warnings + ASan/UBSan clean.
2. **Sim-to-real physics gap (primary failure mode):** None of the four local physics profiles reproduces exact live Gold endings ([cr014/replay_audit.json](experiments/cr014/replay_audit.json), [cr011/w0/physics/README.md](experiments/cr011/w0/physics/README.md)). CR-007, CR-008, and CR-010 all scored strongly offline and failed live. Even CR-015's gain over CR-013 against historical bots dropped from `+8.59 pp` on nominal Gold to `+0.31 pp` under `Drift A` ([cr015/robustness.json](experiments/cr015/robustness.json)).
3. **Live timing sensitivity:** Offline validation/qualification runs full search depth (`adapter.hpp` extends the clock), whereas server CPU load and compiler flags are unknown. Forcing depth-4 truncation on CR-015 cost `-4.17 pp` on dev ([cr015/sensitivity.json](experiments/cr015/sensitivity.json)).
4. **Panel saturation:** CR-015 already scores **93.62%** on the 7-opponent Gold panel and **96.41%** against the simulated fortress bosses (`617/640`). Further offline optimization against the same static panel risks overfitting rather than beating live Gold/Legend opponents.
5. **Untapped macro/opening ceiling:** [cr011/research/README.md](experiments/cr011/research/README.md) showed that hindsight-optimal opening choice raised win rate from `69.88%` to `81.21%` (`+11.33 pp`), while a simple rule-based detector gained only `+0.13 pp`. Micro raid planning alone leaves macro economy, opening adaptation, and siege timing under-optimized.

---

## 4. Ordered continuation playbook (factory-aligned)

Work strictly in phase order. Do not skip Phase 1 to start new candidate development unless CR-015 fails or is explicitly held.

### Phase 1 · Legend loss forensics (**COMPLETE** — 30 December 2026)

Completed across all 110 settled Legend battles and 70 cached full replay logs (`54/54` losses + `16` contrasting T250 wins; `15,664` turns): [cr018/forensics.md](experiments/cr018/forensics.md) · [cr018/forensics.json](experiments/cr018/forensics.json) · [cr018/PLAN.md](experiments/cr018/PLAN.md).

Empirical findings that set the `CR-018` execution order:
1. **Close T250 losses (`16 / 33` within `≤ 10 HP`, median gap `4 HP`):** Opponents trained first in `15/16` close losses (`4.3–6.2` Knight hits behind by T40), and `10/29` of our Giants lacked a Knight follow-up within 15 turns against `~5.8`-tower walls.
2. **Queen deaths (`21` total, `5` early ≤ T100):** Knight production matched through T40 (`59/60`), then collapsed (`83/271`) with T80 income dropping to `3.35/6.47`.
3. **Seat-1 gap (`42.6%` vs. `55.4%`):** Inconclusive on the 17 shared opponents (`p = 0.161` wins, `p = 0.490` deaths), but code audit found a real directional heading asymmetry at `releases/42147867.cpp:596` (absolute 5-heading set breaks 180° rotation symmetry → isolated as `Arm M`).
4. **Empirical track reorder:** Nominal physics matched only 1/280 exact endings across profiles (`17.7–19.9` summed HP error on 4-HP-median defeats) while the 7-script panel is saturated at `93.6%` and missing Legend archetypes (**Fast Fortress**, **Staggered Economy**, **Repeated Late Siege**). Therefore `CR-018` runs **Track B + D audit → Track C (`M`, `O`, `S`, `OS` on `B0 = CR-017`)** first, and defers **Track A** (learned residual leaf) until those foundations are in place.

---

### Phase 2 · CR-018 execution & search + learning roadmap

Active plan: [cr018/PLAN.md](experiments/cr018/PLAN.md) (baseline `B0 = CR-017`, carrying forward the verified nearest-Knight tie fix). Execute in this evidence-updated order: **Step 1 (Track B challengers + D diagnostic audit) → Step 2 (Track C isolated arms `M`/`O`/`S`/`OS`) → Step 3 (Track A compact learned residual leaf if C plateaus on the stronger panel)**.

#### Explicit non-goal: Pure end-to-end Deep RL

**Do not pursue end-to-end PPO/SAC/DQN policies outputting raw `(x, y)` / `BUILD` / `TRAIN` actions.** Under Code Royale's constraints:
- End-to-end RL aggressively exploits our imperfect offline simulator (compounding the sim-to-real gap already seen in CR-007/008/010).
- Hybrid continuous + discrete + multi-barracks actions over variable site counts (`12–24`) and 250-turn sparse horizons are sample-inefficient and prone to non-transitive self-play cycles.
- Large policy networks cannot fit inside the `100 KB` single-file / `50 ms` CPU-only server budget.

#### Ordered research tracks (highest expected ROI first)

| Priority | Track | Core idea | Why it targets our actual bottleneck | Factory exit criteria (dev → val → qual) |
| --- | --- | --- | --- | --- |
| **1 (Highest ROI)** | **Track A · Compact learned leaf evaluator inside search** (`Texel tuning` / `TD(λ)` / tiny quantized MLP) | Keep explicit C++ search for geometry, collisions, and legal actions; learn leaf evaluation weights (`~2k–6k` int8/float16 parameters, `≤ 8 KB` encoded in C++17) from self-play + panel continuations across **all 4 physics profiles** (`gold`, `converged`, `drift_a`, `drift_b`). | Replaces hand-tuned raid/mine/HP tradeoff constants (`5.0` tower penalty, mine-conversion cutoffs) and trains explicitly for **cross-physics robustness** rather than nominal-Gold overfitting. Suggested as next step in [cr011/research/README.md](experiments/cr011/research/README.md). | Must beat frozen lead on **all 4 physics profiles** (especially `Drift A` historical bots) and on **withheld opponent families**; optional calibration check against archived live replays; `< 100 KB` source and p99 latency inside budget. |
| **2 (High ROI)** | **Track B · Automated exploiter discovery** (`CMA-ES` / AlphaStar-lite population) | Evolve parameterized/scripted counter-bots specifically optimized to beat the frozen lead (`CR-015` or successor), uncovering blind spots (rush timings, mine-denial lines, giant-siege timing). | Breaks panel saturation (`93.6%` Gold panel / `96.4%` fortress) and creates stronger, genuinely diverse sparring partners before spending live games. | Evolved exploiters must be grouped into **new named opponent families**, held out by whole family during evaluation, and verified fault-free on calibration splits before joining any qualification panel. |
| **3 (Medium-High ROI)** | **Track C · Macro & opening adaptation** (`RHEA` / Portfolio Greedy Search / online opponent belief) | Extend search beyond raid defense to macro decisions (opening economy vs. rush, training cadence, giant-siege switch) using Rolling-Horizon Evolutionary Algorithm (RHEA) or Portfolio Greedy Search with shifted-plan reuse across turns. | Directly targets the `+11.33 pp` hindsight opening gap and late-game offense/siege trade-offs that micro raid planning alone cannot solve. | Must show paired gain on both **deficits and leads**, retain early survival and late Knight production, and stay within the cooperative `18 ms` turn deadline under worst-case branching. |
| **4 (Force multiplier)** | **Track D · Live-vs-sim physics calibration** | Use archived live replays (local `runs/code_royale/`) to isolate the remaining turn 26–38 divergence (`replay_audit.json`), or widen physics domain randomization so offline selection correlates with live paired outcomes. | Every offline search or learning algorithm is upper-bounded by offline-to-live transfer fidelity. | Measurable reduction in replay command/HP divergence across archived live games without leaking private logs or seeds into tracked files. |

#### Factory rules for all learning / ML experiments

1. **Isolation & provenance:** Create a new directory `products/code_royale/experiments/crNNN/` with a written `PLAN.md`, frozen baseline SHA-256, deterministic training seed, and reproducible C++ weight-export recipe.
2. **Storage hygiene:** Store large training datasets, self-play replay buffers, checkpoints, and raw model weights outside the Git repository in configured external model storage (never commit binary weights, SQLite DBs, raw replays, or absolute home paths). Only the compact, auditable C++17 source (or reproducible quantized weight table embedded in `candidate.cpp`) enters the experiment candidate.
3. **Anti-mirage discipline:**
   - Train and tune **strictly on development layouts** (or freshly generated training-only seeds explicitly recorded in the exclusion ledger so they can never enter validation/qualification).
   - Never reuse any of the `3,557+` historically excluded/spent 48-bit layout identities for validation or qualification.
   - Require **leave-one-family-out** generalization and **all-4-profile robustness** (`gold`, `converged`, `drift_a`, `drift_b`) before requesting Tier 3 review.
   - Pass strict C++17 warnings, ASan/UBSan, `< 100 KB` file size, worst-case protocol latency (including unoptimized / cutoff sensitivity checks), and independent non-implementer review before any live game.
4. **Tier assignment ([factory/ONBOARDING.md](../../factory/ONBOARDING.md)):**
   - **Tier 1 (offline workers):** Data generation harnesses, unit/mechanics fixtures, feature extractors, exploiter scaffolds, sanitizer/latency regressions.
   - **Tier 2 (strategy prototyping):** Search/evaluator integration, RHEA/portfolio prototypes, development ablations and failure-mode analysis.
   - **Tier 3 (independent review & live barrier):** Split-exclusion audit, frozen evidence reproduction, anti-mirage checklist, bounded live screen (`factory.job`), and ranked submission/readback.

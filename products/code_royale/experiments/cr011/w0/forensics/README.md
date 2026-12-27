# CR-011 Wave 0 · DS-0A — 50-game live replay forensics

Offline forensic reproduction of the evidence in `PLAN.md` §1 from the 50
completed live Gold replays. No network or CodinGame API calls are made, and
no frozen control or other worker directory is modified.

## Hypothesis and bounded configuration ledger

- **Hypothesis:** the §1 observational counts (paired opening double-punch,
  warning-filtered purchases, and the CR-010 Giant-barracks episode loop) and
  the nominal Gold simulator parity totals are reproducible from the recorded
  command streams without any strategy tuning.
- **Configuration cap:** 1 fixed configuration; zero sweeps and zero tuning.
  The only simulator profile used is the audited nominal Gold profile
  (`turns=250`, `knight_hp=25`, `birth_passes=1`).
- **Negative/bounded result:** no simulator or policy changes were made. The
  §1.1 repeat-opponent failure table (e.g. 34 repeat-opponent losses) is not
  recomputed because this worker reads only the 50 replay files and paired
  manifests, not the private telemetry database. The observed 100-battle
  aggregate already embedded in `cr006_raw/manifest.json` is emitted separately.

## Deliverables

| File | Purpose |
|---|---|
| `parse_replays.py` | Offline parser, hash/score verifier, provenance-tagging summary builder and deterministic CSV writer |
| `reconstruct.cpp` | Strict C++17 helper wrapping frozen `cr008/sim.hpp` for reconstructed state and matching-policy prefix checks |
| `test_forensics.py` | Unit tests plus optional live-corpus integration and byte-identical repeat tests |
| `summary_50_games.json` | Sanitized aggregate summary; every metric is tagged `observed`, `reconstructed`, or `inferred` |
| `paired_events.csv` | 50 per-game structural rows with provenance-prefixed columns (`observed__`, `reconstructed__`, `inferred__`) |
| `README.md` | Methodology, reproduced counts, verification evidence and discrepancies |

## Corpus and verification

`parse_replays.py --runs-dir <private-runs-dir>` loads:

- **32 screen replays** from `CR-007.paired.json` and `CR-008.paired.json`,
  matching replay files by computed raw-file SHA-256 against the expected
  `report_sha256` (8 pairs × 2 versions per screen). All 32 computed replay
  digests match the expected manifest digests
  (`replay_sha256_verified_against_expected = true`), and all scores, turns
  and results are verified.
- **8 completed CR-010 replays** (Pairs 0–3, baseline + candidate) via
  `<runs-dir>/CR-010/plan.json`. For each replay the wrapper `original`
  fields (`game_id`, `options`, `seat`, `opponent`, `scores`), rules, source
  hash (`obj.sha256` against the plan's baseline/candidate source digest),
  log/summary scores and turns were verified. Source-hash verification is
  reported separately as `source_sha256_verified = true`. The plan contains no
  expected replay-file digest, so `replay_sha256_computed` is recorded but
  `replay_sha256_verified_against_expected = false`.
- **10 `cr006_raw` ranked replays** via `<runs-dir>/cr006_raw/manifest.json`.
  Seat, game ID, scores and turns verified against the manifest
  (`scores_verified = true`). The manifest provides no expected replay-file
  digest and no source hash, so `replay_sha256_computed` is recorded while
  `replay_sha256_verified_against_expected` and `source_sha256_verified` are
  both `false`.
- **Excluded Pair 4 metadata** (`game_id` 952709999, seat 0, numeric opponent
  ID 2049267) is documented separately under `corpus.excluded_incomplete_pair4`
  and is **not** counted among the 50 games. The failed replay record
  (`game_id` 954481489, scores `[11.0, -1.0]`, 1 timeout notice) is metadata
  only, and `opponent_timeout` is reported as observed only when that
  supporting failed replay file is actually present; without it the reason is
  `unverified`, `opponent_timeout_observed` is `false`, and the corpus entry
  is downgraded from `observed` provenance. Plan pairs 5–7 had no replay files
  and are listed as unstarted.
- **Total: 50 completed games** (20 completed pairs, one baseline opening per
  pair = 20 baseline openings, plus 10 ranked replays).

No `/home/` paths, opponent nicknames, raw replay frames or stdout lines are
written into tracked outputs. Numeric agent IDs appear only where `PLAN.md`
names them for a specific finding.

## Evidence levels and method

- **Observed:** parsed two-line commands (`BUILD`/`MOVE`/`WAIT` + `TRAIN` site
  IDs), referee warning lines, scores, recorded turns, hashes, and COUNT-based
  command-derived structural features (tower target sequences, Giant orders,
  explicit MOVE counts). Warning extraction maps each `$N: [WARNING] ...` on
  the turn's replay summary to seat `N`.
- **Reconstructed:** nominal Gold replay of both recorded command streams with
  frozen `cr008/sim.hpp` (`gold` profile). Pre-step state supplies mines,
  income and cash before the first valid TRAIN; `events.travel` supplies BUILD
  travel turns; the first `events.build == 2` supplies first Knight-barracks
  completion; simulator site centers supply tower-target distances. Matching-
  policy prefixes compare frozen recorded policies (`CR-005` release
  `42109365`, CR-007/8/10 candidates) with the recorded command streams.
- **Inferred:** warning-filtered purchases and unit types. A TRAIN line is
  rejected in full if any training-rejecting warning applies to that player's
  turn (`Barracks N is training`, `Training too many creeps (...)`,
  `Cannot spawn from ...`, duplicate-training warnings). BUILD-only warnings
  such as `Cannot rebuild: training is in progress` do **not** reject a valid
  simultaneous TRAIN line. Unit type is inferred from the latest earlier
  observed `BARRACKS-*` BUILD request on the same site, with an ambiguity flag
  when the site shows multiple prior barracks types.
- **Opening double-punch:** first two inferred valid purchases (site IDs in
  command order) are on the same site exactly 5 turns apart. Medians use all
  20 baseline games (one baseline per completed pair) and all 10 ranked games.
- **Same-target Giant episodes:** consecutive-turn `BUILD <site>
  BARRACKS-GIANT` orders on the same site form an episode; a gap >1 turn or a
  target-site switch starts a new episode. Uninterrupted chronological runs
  join adjacent turns regardless of target.

## Reproduced PLAN §1 numbers

### §1.2 Opening and economy (20 baseline openings)

| Metric | PLAN CR-005 | Reproduced CR-005 | PLAN Opponents | Reproduced Opponents | Provenance |
|---|---:|---:|---:|---:|---|
| Median first Knight barracks request | T5 | T5 | T10 | T10 | observed |
| Median reconstructed first Knight barracks completion | T8.5 | T8.5 | T11.5 | T11.5 | reconstructed |
| Median first valid TRAIN | T9.5 | T9.5 | T12.5 | T12.5 | inferred |
| Median reconstructed mines at first TRAIN | 1 | 1 | 2 | 2 | reconstructed |
| Median reconstructed income at first TRAIN | 3 | 3 | 4 | 4 | reconstructed |
| Median reconstructed cash before first TRAIN | 116 | 116 | 147 | 147 | reconstructed |
| Median interval to second valid TRAIN | 10 | 10 | 5 | 5 | inferred |
| Same-barracks first two purchases 5 turns apart | **1/20** | **1/20** | **12/20** | **12/20** | inferred |
| Median explicit MOVE orders through T20 | 2 | 2 | 11 | 11 | observed |
| Reconstructed BUILD travel turns through T20 (total) | 178 | 178 | 48 | 48 | reconstructed |
| Median first-three-tower target count by T40 | 2.5 | 2.5 | 2 | 2 | observed |
| Median distinct tower targets over game | 5 | 5 | 6 | 6 | observed |
| Median reconstructed T15 income | 5 | 5 | 4 | 4 | reconstructed |

The 10 ranked replays independently reproduce **1/10 CR-005 vs 6/10
opponents** five-turn opening double-punches and second-purchase intervals
**12 vs 5 turns**.

### §1.3 Warning-aware purchases and unit mix

- Agent `1934990` CR-008 baseline: **29 requested barracks IDs**, **9 training
  warnings rejecting 9 full TRAIN lines**, **16 rejected requested IDs**,
  leaving **13 inferred valid purchases**. Successful simultaneous valid
  orders occur at **T103, T125, T148, T168, T196** (5 turns). Early valid
  single purchases are T20, T25, T79.
- Boss streams (10 streams on 5 maps): **134 warning-filtered TRAIN IDs, all
  134 inferred Knight purchases**.
- CR-010 completed candidate games: **38 purchases, all 38 inferred Knight
  purchases**.
- Structured numeric-ID streams match PLAN approximations: `7048639` 4
  streams = 68 Knight / 2 Giant; `7047973` 4 = 55 / 3; `7002915` 4 = 51 / 1;
  `1887747` 2 = 13 / 0. Archer attribution is flagged as ambiguous where site
  repurposing occurs.

### §1.4 Boss routing and tower geometry

- Boss: **1,673 MOVEs across 2,488 recorded turns = 67.24%**, first 20 turns
  **112 MOVEs**, **0** reconstructed BUILD travel turns.
- CR-005 across the five baseline Boss maps: **7 explicit MOVEs** and **51**
  reconstructed BUILD travel turns through T20.
- New Boss map (CR-010 Pair 0) first three distinct tower targets and
  reconstructed pairwise center distances:
  - Boss: targets `18, 5, 7`, turns `15, 24, 43`, distances `~237, 256, 255`.
  - CR-010: targets `9, 20, 17`, turns `14, 23, 58`, distances `~298, 256, 449`.
  - CR-005: targets `9, 20, 4`, turns `14, 23, 60`, distances `~298, 739, 638`.
- Across five baseline Boss maps: median third distinct tower request
  **T35 Boss vs T57 CR-005**; median largest first-three-target edge
  **282.0 vs 626.3 px**.

### §1.5 CR-010 Pair 0 candidate Giant-barracks failure

- **33 `BARRACKS-GIANT` orders** across **8 same-target episodes**,
  **7 uninterrupted chronological runs**, **T106–T189** (84 turns; requests
  consume **39.29%** of the interval), **26 orders at site 1 / 7 at site 0**.
- Episodes: `(1, T106, 1)`, `(1, T115–119, 5)`, `(1, T127–130, 4)`,
  `(1, T139–145, 7)`, `(1, T162–163, 2)`, `(1, T171–177, 7)`,
  `(0, T178–179, 2)`, `(0, T185–189, 5)`.
- All 33 are reconstructed as BUILD travel turns. First trip starts with
  reconstructed **77** gold and the second with **51**. Five of the first five
  episodes are followed immediately by MOVE.
- All **17** candidate training purchases use Knight barracks site 3; **0**
  Giant TRAIN purchases. Boss has **12** valid training purchases. Observed
  terminal score is **44–66**.

### §1.6 CR-010 Pair 3 defensive failure

- Recorded own-command divergence first on **T27** (identical through T26);
  opponent commands remain identical through **T72** (first difference T73).
- Third valid TRAIN: **CR-005 T71 vs CR-010 T74**; valid purchases by T85:
  **4 vs 3**. Recorded terminal turns **220 vs 87**; reconstructed death turns
  **163 vs 61**.
- First-three own tower target edges: CR-005 `256.1, 456.7, 445.5`; CR-010
  `456.7, 624.2, 233.7`. Opponent edges `265.2, 286.5, 241.2`.
- Nominal reconstruction at T27 (CR-010 candidate): Queen `(1506, 970)`,
  own HP **49** vs **55**, **4** pursuing Knights, nearest **52 px** (rounded
  integer; PLAN says approximately 51), highest own tower HP **172**. First
  policy divergence is T21.

### §1.7 Simulator parity

| Dataset | Games | Summed abs terminal HP error | Exact HP pairs | Exact duration | Outcome sign |
|---|---:|---:|---:|---:|---:|
| CR-007 screen | 16 | 159 | 0 | 10 | 14 |
| CR-008 screen | 16 | 217 | 0 | 8 | 11 |
| Screen combined | 32 | **376** | 0 | 18 | 25 |
| Additional ranked | 10 | **162** | 0 | 4 | 8 |
| CR-010 completed | 8 | **51** | 0 | 4 | 7 |
| **Combined** | **50** | **589** | **0** | **26** | **40** |

CR-010 matching-policy prefixes are **[23, 23, 32, 32, 15, 16, 20, 20]**,
median **21.5 turns**. Across the 42 pre-CR-010 games the median prefix is 25;
across all 50 it is 25.

### §1.1 Observed 100-battle manifest aggregate (context only)

`cr006_raw/manifest.json` observes 100 CR-005 Gold battles: 59 wins, 40 losses,
1 draw, 2 early deaths, avg 203.91 turns, endings: 47 at turn limit, 27 enemy
Queen destroyed, 20 own Queen destroyed, 6 opponent faults. This is included
as observed manifest metadata, not re-derived from replay rows.

## Discrepancies and qualifications

1. **No Go/No-Go discrepancies:** `12/20 vs 1/20`, `6/10 vs 1/10`, `13` valid
   purchases from `29` requested IDs, and `33` Giant orders across `8`
   episodes (`26/7`, T106–T189, 7 runs) all reproduce exactly.
2. **§1.1 failure table:** the 100-battle repeat-opponent analysis (34 losses
   across 66 repeat games etc.) is telemetry-derived and was not read; only the
   observed manifest aggregate above is reproduced.
3. **Nearest-pursuing-knight rounding:** reconstructed T27 state gives 52 px
   (integer-rounded) versus PLAN's approximate 51.
4. **Reconstruction vs observed score in Pair 0:** observed terminal score is
   44–66; nominal command reconstruction yields 43–70, part of the documented
   589 summed HP error.
5. **Metric definitions:** "first-three-tower target count by T40" is defined
   as the count among the first three distinct tower-request sites whose first
   request turn is ≤40; this reproduces the PLAN medians 2.5 vs 2. Giant
   episode grouping follows same-site adjacent turns (target switch splits).
6. **Unit type attribution:** inferred from prior observed `BARRACKS-*`
   requests; sites repurposed between barracks types are flagged ambiguous.
7. **Hash verification scope:** all 50 games have a computed replay digest,
   but expected raw replay digests exist only for the 32 paired screen
   replays. CR-010 wrappers verify a source-code SHA-256 (8 games), and the 10
   ranked replays have no expected digest or source hash. All 50 scores are
   verified. Computed replay digests are never reported as verified against an
   expected digest where none exists.
8. **Requested TRAIN IDs and timeout evidence:** requested TRAIN IDs are
   `observed` in both JSON and CSV (via the `observed__` CSV prefix).
   `opponent_timeout` is only marked observed when the supporting Pair 4
   failed replay is present; otherwise the claim is `unverified`.
9. **Reconstruction freshness:** the helper binary is keyed by a transitive
   dependency SHA-256 manifest produced with `g++ -MM` (covering frozen
   `cr008/sim.hpp`, release and candidate sources) plus compiler flags; any
   change triggers a clean rebuild.

## Verification

Run from the repository root (private runs path is supplied only on the CLI):

```sh
# Strict C++17 compile
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  products/code_royale/experiments/cr011/w0/forensics/reconstruct.cpp \
  -o build/cr011/w0/forensics/reconstruct

# ASan+UBSan compile and full 50-game run
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror \
  -fsanitize=address,undefined -fno-sanitize-recover=all \
  products/code_royale/experiments/cr011/w0/forensics/reconstruct.cpp \
  -o build/cr011/w0/forensics/reconstruct_san
python3 products/code_royale/experiments/cr011/w0/forensics/parse_replays.py \
  --runs-dir <private-runs-dir> --out-dir /tmp/cr011_san \
  --reconstruct-bin build/cr011/w0/forensics/reconstruct_san

# Unit, deterministic repeat, and live-corpus integration tests
CR011_RUNS_DIR=<private-runs-dir> python3 -m unittest -v \
  products/code_royale/experiments/cr011/w0/forensics/test_forensics.py

# Regenerate tracked outputs deterministically
python3 products/code_royale/experiments/cr011/w0/forensics/parse_replays.py \
  --runs-dir <private-runs-dir> \
  --out-dir products/code_royale/experiments/cr011/w0/forensics

# Hygiene
python3 -m factory.publish hygiene --staged
```

Error-path debug binaries and dependency stamps are built only under
`build/cr011/w0/forensics/` (ignored, never committed).

## Dependency and artifact hashes

- `PLAN.md`: `b2d53bea1a39e41d0341351434c107bdac1cb77faa63a7e7f67d6378cae49701`
- Frozen `cr008/sim.hpp`: `d959c761ecb156cc395aaf834870cbb1ec3424f9b51f21e076679f50d69e19ca`
- CR-005 release `42109365.cpp`: `35cd81c66f0b4a6b40677bb5e1cbfad6dcd46c5c443ee1442fb6bc22f820ef57`
- CR-007 candidate: `23640a3cb2336ce1c79771058081e95a441b94cfe86b367a14bb036219ec05ff`
- CR-008 candidate: `5d1e7858926e2be4c4d37b6cb168e421bf3d9ff1e221fc3b1d7534bc6382c722`
- CR-010 candidate: `0dfc9e3a76f178ebb9e67a8018578718321bfc7f5c17b99764e972c71bd2f514`
- `summary_50_games.json`: `197f04392d654f6d83026b81145a517f6f23937c63d4b21b75d663b577a88fbf`
- `paired_events.csv`: `bfa5720428202387b1e539d0a8adcf306a2c4a2bc594665954c53984683e1c3b`

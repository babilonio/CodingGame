# CR-010 · HOLD (Offline PASS, Live Screen INCONCLUSIVE → Pivot to CR-011)

Frozen standalone candidate [candidate.cpp](candidate.cpp) **PASSED all 11/11 non-compensatory gates** on the one-shot sealed **320-layout** two-axis offline qualification (25,600 games total: 12,800 candidate + 12,800 baseline across `gold` and `converged` physics profiles, zero warnings, zero faults).

**Live bot status:** Production Gold release [42109365.cpp](../../releases/42109365.cpp) remains **unchanged**. The subsequent live Gold + Empress Boss paired screen stopped `INCONCLUSIVE` on Game 9 (Pair 4 opponent timeout) after `0/4` loss conversion on Pairs 0–3, so **CR-010 is held** and we are pivoting to a clean architectural redesign (**CR-011**).

## Provenance

- **Candidate:** [candidate.cpp](candidate.cpp) (`SHA-256: 0dfc9e3a76f178ebb9e67a8018578718321bfc7f5c17b99764e972c71bd2f514`)
- **Baseline:** [42109365.cpp](../../releases/42109365.cpp) (`SHA-256: 35cd81c66f0b4a6b40677bb5e1cbfad6dcd46c5c443ee1442fb6bc22f820ef57`)
- **Freeze manifest:** [freeze.sha256](freeze.sha256) (13/13 `OK` before and after evaluation)
- **Sealed split:** [holdout.seeds](holdout.seeds) ([holdout.sha256](holdout.sha256): `3c62ead294cf3ad4a9d7f44350a64ffaa096e8ebaa2d666edc3ec9860c189576`)
  - 320 unique effective 48-bit seeds, sampled once with `random.Random(2026122710)` in `[1, 10^9)`
  - Balanced: exactly 20 layouts for each of the 16 starting HP values (`25, 30, ..., 100`)
  - Zero 48-bit overlap with 920 excluded historical/private seeds (prior `cr005..cr009` splits, `LIVE_AND_DIAG_SEEDS`, `git grep seed=` in `HEAD` and `ab8f1f8`, and read-only scan of 683 local run files)
- **Arena manifest:** `cr010-wave3-dependency-manifest-v4` (`SHA-256: 9672d85db113d25ebffc136f72e6058b9574a7cf785c5f2e6927b1c8d1dbeadb`)
- **Scorecard:** [qualification.json](qualification.json) · [qualification.md](qualification.md)
- **Sealed-split policy:** Spent after this single run. No tuning or re-evaluation on `holdout.seeds`.

## Non-Compensatory Gates (11/11 PASS)

| Gate | Result | Gold | Converged |
| --- | --- | --- | --- |
| `overall_gain` | PASS | **+7.32 pp** (95% CI **[+5.60, +9.05]**) | **+7.64 pp** (95% CI **[+5.85, +9.43]**) |
| `direct_empress` | PASS | **61.17%** (+7.42 pp vs 53.75%) | **60.94%** (+7.03 pp vs 53.91%) |
| `enemy_hp` | PASS | overall **−3.45**, empress **−2.89**, proxies **−3.27** | overall **−3.54**, empress **−2.59**, proxies **−3.54** |
| `late_knights` | PASS | overall **1.075×** (min scope `baseline_wins` **0.999×**) | overall **1.065×** (min scope `baseline_wins` **0.991×**) |
| `win_retention` | PASS | overall **86.5%** (1590/1838), empress **89.4%** (296/331) | overall **86.9%** (1594/1835), empress **86.4%** (287/332) |
| `survival` | PASS | early **95 vs 116** (−21), late **319 vs 481** (−162), own HP **+2.66** | early **102 vs 129** (−27), late **315 vs 481** (−166), own HP **+2.70** |
| `production` | PASS | gold **1.070×**, batches **1.058×**, knights **1.052×**, hits **1.161×** | gold **1.073×**, batches **1.061×**, knights **1.052×**, hits **1.169×** |
| `subgroups` | PASS | worst `empress_v3` **+3.91 pp** (bar ≥ −2.0 pp) | worst `hp:25-45` **+2.13 pp** (bar ≥ −2.0 pp) |
| `axis2_h2h` | PASS | vs `cr005` **56.17%**, vs `cr007` **38.20%** (base 30.08%) | vs `cr005` **56.88%**, vs `cr007` **37.66%** (base 31.41%) |
| `hygiene` | PASS | 0 warnings, 0 faults (cand & base) | 0 warnings, 0 faults (cand & base) |
| `matrix_integrity` | PASS | 12,800/12,800 exact keys (cand & base), all groups nonempty | 12,800/12,800 exact keys (cand & base), all groups nonempty |

## Axis 1 Summary (3,840 games/profile/policy)

| Scope | n | Gold Score | Gold Gain pp | Gold eHP Δ | Conv Score | Conv Gain pp | Conv eHP Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Overall | 3,840 | 56.59% | +7.32 | −3.45 | 56.69% | +7.64 | −3.54 |
| `empress` (direct) | 640 | 61.17% | +7.42 | −2.89 | 60.94% | +7.03 | −2.59 |
| `empress_v3` (indep.) | 640 | 79.92% | +3.91 | −3.65 | 79.30% | +6.33 | −4.49 |
| `rampart` | 640 | 59.30% | +7.66 | −2.31 | 60.16% | +6.41 | −2.90 |
| `grow` | 640 | 54.69% | +7.19 | −2.94 | 55.78% | +7.81 | −3.28 |
| `wall` | 640 | 42.66% | +6.95 | −4.27 | 41.25% | +7.97 | −3.05 |
| `blitz` | 640 | 41.80% | +10.78 | −4.65 | 42.73% | +10.31 | −4.90 |
| Seat 0 / Seat 1 | 1,920 ea | 55.91% / 57.27% | +7.19 / +7.45 | −3.43 / −3.47 | 55.26% / 58.13% | +7.01 / +8.28 | −3.18 / −3.89 |
| HP 25–45 | 1,200 | 56.67% | +5.54 | −1.27 | 53.08% | +2.13 | −0.94 |
| HP 50–70 | 1,200 | 57.96% | +7.79 | −3.21 | 61.46% | +12.58 | −4.75 |
| HP 75–100 | 1,440 | 55.38% | +8.40 | −5.47 | 55.73% | +8.13 | −4.69 |

## Axis 2 Head-to-Head Summary (640 games/ref/profile)

| Reference | Gold CR-010 | Gold CR-005 | Gold Gain pp | Conv CR-010 | Conv CR-005 | Conv Gain pp |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `cr005` | 56.17% | 50.00% | +6.17 | 56.88% | 50.00% | +6.88 |
| `cr007` | 38.20% | 30.08% | +8.13 | 37.66% | 31.41% | +6.25 |
| `cr008` | 34.69% | 24.77% | +9.92 | 36.72% | 23.28% | +13.44 |
| `cr009` | 53.28% | 47.73% | +5.55 | 53.91% | 47.34% | +6.56 |

Full breakdown is recorded in [qualification.md](qualification.md) and [qualification.json](qualification.json). Intervals resample entire layouts (10,000 resamples, integer half-points) and do not capture simulator-vs-live or opponent uncertainty.

## Live Gold + Empress Boss Screen (Partial — INCONCLUSIVE → HOLD)

- **Job:** `job-1798373115736082510-dea801a9` (stopped after Pair 4 opponent timeout; zero candidate faults)
- **Pre-play plan:** `preplay_plan_sha256: 5141311627c67191476cf973f3969c0c2662cfa0c009a0713d71e9f0c85b87d8` · `cohort_sha256: ccf56515290f9a4c3fc6f87dabae19cb6c954e20a130f3a7ff213221333ef379`
- **Rules:** `Gold:f6e907bb97d774da936065518b390ab12ca00d5ffd45410b4ac7ecec32f7df37`
- **Interruption:** Game 9 (Pair 4, `952709999`, baseline vs `2049267`) ended with an opponent timeout (`scores=[11.0, -1.0]` at T241), blocking the job as `INCONCLUSIVE` before Pairs 4–7 completed.

| Pair | Match | Seat | Baseline (`42109365`) | CR-010 (`0dfc9e3a`) | Gain | Notes |
| --- | --- | ---: | --- | --- | ---: | --- |
| 0 | Empress Boss (`seed=202612271`) | 0 | L `14–70` (T250, TR 12, late 2) | L `44–66` (T250, TR 17, late 6) | 0 | `+30` own HP, `−4` enemy HP, 33 `BARRACKS-GIANT` orders across 8 aborted trips |
| 1 | `952685166` (`7002915`) | 1 | L `0–50` (T190, TR 6, late 0) | L `10–50` (T250, TR 11, late 3) | 0 | Survived +60 turns to T250, `+10` own HP |
| 2 | `953532231` (`7050693`) | 0 | L `0–1` (T97, TR 4) | L `0–10` (T95, TR 7) | 0 | Both died before T100; enemy kept `+9` HP |
| 3 | `952679350` (`1887747`) | 1 | L `0–28` (T220, TR 13, late 3) | L `0–48` (T87, TR 3, late 0) | 0 | Early-death regression after T27 `substeps=1` divergence |

- **Totals (Pairs 0–3):** `0W–4L` vs `0W–4L` (`0/4` conversions), own HP `14 → 54` (`+40`), enemy HP `149 → 174` (`+25`), TRAIN requests `35 → 38`, late T181+ TRAIN `5 → 9`.
- **Decision:** **HOLD** — keep production Gold release `42109365` unchanged and pivot to a clean architectural redesign (**CR-011**) rather than re-running incremental tweaks on the `CR-005` shell.

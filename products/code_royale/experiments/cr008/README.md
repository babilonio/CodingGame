# CR-008 · Code Royale Gold

**ADVANCE on all preregistered offline gates against BOTH `42109365` (Gold `#10`)
and `cr007` (held candidate).** On the single sealed reserved holdout (`128`
disjoint layouts × both seats × `9` Gold + Empress-Boss-caliber opponents =
`2,304` `live-Gold` matches per policy), [candidate.cpp](candidate.cpp) scored
**`61.83%`** (`.618273`) versus **`37.67%`** (`.376736`) for `42109365` and
**`52.37%`** (`.523655`) for `cr007`:

* **vs `42109365`:** **`+24.15 pp`** paired gain, 95% whole-layout bootstrap CI
  **`[+20.38, +27.89]`** (gate `>= +5.0 pp`), direct head-to-head **`72.46%`**
  (gate `> 55%`), worst subgroup **`+16.80 pp`** across all 14 subgroups (gate
  `>= -2.0 pp`), early/late deaths **`6 / 168` vs `99 / 291`**, own terminal HP
  **`46.38` vs `38.85` (`+7.53`)**, enemy terminal HP **`37.98` vs `45.19`
  (`-7.21`)**.
* **vs `cr007`:** **`+9.46 pp`** paired gain, 95% whole-layout bootstrap CI
  **`[+6.73, +12.22]`** (gate `> 0`), direct head-to-head **`55.47%`** (gate
  `> 55%`), every one of the 14 subgroups positive (`+2.73 pp` to `+14.65 pp`),
  and mean enemy terminal HP reduced from **`47.11 → 37.98` (`-9.14` HP/game)**
  with Giant purchases rising **`0.04 → 0.71`** and Queen Knight hits rising
  **`15.37 → 24.61`**.
* **Pinned sensitivity (`200` turns / `30` Knight HP):** **`62.00%`**
  (`.620009`), **`+24.74 pp`** `[+20.86, +28.71]` over `42109365` (`73.44%`
  H2H) and **`+8.16 pp`** `[+5.47, +10.92]` over `cr007` (`56.64%` H2H,
  `-7.31` enemy HP).

All work ran 100% offline with zero network calls, platform games, submissions,
or modifications to protected controls.

## Sequence and evidence

1. [Live replay forensics & simulator check](validation.md) audited all 8 live
   CR-007 Gold + Empress Boss pairs (16 games) and confirmed `live-Gold`
   (`250 / 25 / 1` birth pass) achieves the lowest total HP error (`321`),
   highest exact durations (`22 / 26`), and highest W/D/L agreement (`22 / 26`)
   across all 26 recorded Gold replays while reproducing CR-007's paired own/opp
   HP shift (`+137 / +62` sim vs `+151 / +67` live).
2. [Preregistration](protocol.md), [Gold + Boss panel](panel.hpp), disjoint
   balanced splits (`dev.seeds`, `holdout.seeds`), and
   [panel qualification](qualification.csv) were locked and committed at
   `3bde435` prior to challenger work (`preregistered.sha256`). On `dev.seeds`,
   the upgraded panel reproduced CR-007's live offense deficit (`enemy_hp`
   rising `41.89 → 45.12` and `0.00` Giants across all 7 scripted styles).
3. [Development selection](selection.md) and [single-factor ablations](ablations.csv)
   used `dev.seeds` only. [Freeze](freeze.sha256) was committed at `9840fc5`
   prior to the single reserved holdout invocation. Standalone C++17 candidate
   SHA-256: `5d1e7858926e2be4c4d37b6cb168e421bf3d9ff1e221fc3b1d7534bc6382c722`.
4. The reserved split is **spent** ([holdout.json](holdout.json),
   [endpoints.csv](endpoints.csv), `23,040` matches). `test_cr008.py`
   independently reconstructs all statistical, head-to-head, subgroup, survival,
   offensive-conversion, and zero-warning gates from `endpoints.csv`.

## Reserved holdout results

Model | Policy | W / D / L | Score | CR-008 gain in pp [95% CI] | Own / Enemy HP | Deaths T1–100 / later
---|---|---|---:|---|---|---:
Gold | **CR-008** | 1374 / 101 / 829 | **.618273** | — | **46.38 / 37.98** | **6 / 168**
Gold | `cr007` | 1134 / 145 / 1025 | .523655 | **+9.46 [+6.73, +12.22]** | 47.91 / 47.11 | 6 / 151
Gold | `42109365` | 844 / 48 / 1412 | .376736 | **+24.15 [+20.38, +27.89]** | 38.85 / 45.19 | 99 / 291
Gold | `42109100` | 79 / 13 / 2212 | .037109 | +58.12 [+55.01, +61.15] | 15.21 / 58.01 | 129 / 1257
Gold | `42051591` | 73 / 14 / 2217 | .034722 | +58.36 [+55.36, +61.31] | 15.87 / 58.33 | 128 / 1252
Pinned | **CR-008** | 1400 / 57 / 847 | **.620009** | — | **40.14 / 31.49** | **79 / 156**
Pinned | `cr007` | 1203 / 75 / 1026 | .538411 | **+8.16 [+5.47, +10.92]** | 40.86 / 38.81 | 74 / 148
Pinned | `42109365` | 829 / 59 / 1416 | .372613 | **+24.74 [+20.86, +28.71]** | 31.14 / 38.74 | 253 / 322
Pinned | `42109100` | 116 / 4 / 2184 | .051215 | +56.88 [+53.26, +60.44] | 11.25 / 52.82 | 591 / 940
Pinned | `42051591` | 125 / 3 / 2176 | .054905 | +56.51 [+52.78, +60.18] | 11.42 / 53.37 | 568 / 936

Gold subgroup | `42109365` | `cr007` | **CR-008** | Gain vs `42109365` | Gain vs `cr007`
---|---:|---:|---:|---:|---:
Seat 0 | .3685 | .5382 | **.6198** | +25.13 pp | +8.16 pp
Seat 1 | .3850 | .5091 | **.6168** | +23.18 pp | +10.76 pp
HP 25–45 | .4132 | .5604 | **.6549** | +24.17 pp | +9.44 pp
HP 50–70 | .3590 | .4965 | **.5819** | +22.29 pp | +8.54 pp
HP 75–100 | .3611 | .5156 | **.6181** | +25.69 pp | +10.24 pp
Empress Boss fortress (`empress`) | .4375 | .5664 | **.7109** | +27.34 pp | +14.45 pp
Heavy 2–3 tower wall (`wall`) | .3516 | .4824 | **.5703** | +21.88 pp | +8.79 pp
Denial / mine-raider (`denial`) | .3945 | .5527 | **.6641** | +26.95 pp | +11.13 pp
Giant siege (`siege`) | .4082 | .4297 | **.5762** | +16.80 pp | +14.65 pp
Archer fortress (`fortress`) | .3926 | .5605 | **.6738** | +28.13 pp | +11.33 pp
Multi-barracks blitz (`blitz`) | .2930 | .4961 | **.5820** | +28.91 pp | +8.59 pp
Adaptive switcher (`adaptive`) | .3105 | .4277 | **.5078** | +19.73 pp | +8.01 pp
Direct vs `42109365` | .5000 | .6973 | **.7246** | +22.46 pp | +2.73 pp
Direct vs `cr007` | .3027 | .5000 | **.5547** | +25.20 pp | +5.47 pp

Gold offense, economy & survival | `42109365` | `cr007` | **CR-008**
---|---:|---:|---:
Mean own / enemy terminal HP | 38.85 / 45.19 | 47.91 / 47.11 | **46.38 / 37.98**
Mean mined gold | 992.70 | 1178.42 | **1003.15**
Mean Knight / Giant purchases | 12.62 / 0.28 | 14.85 / 0.04 | **11.73 / 0.71**
Mean Knight contacts on enemy Queen | 17.36 | 15.37 | **24.61**
Mean immediate mine payout denied | 6.41 | 6.32 | **7.63**
Mean idle `WAIT` turns | 3.35 | 8.70 | **6.03**
Both alive at T250 / mean HP margin | 1677 / -4.17 | 1978 / +0.76 | **1634 / +2.93**
Limit losses by 1–3 HP | 212 | 278 | **189**

## Verification

* Zero command warnings or faults across all `23,040` holdout games.
* Zero compiler warnings under `-std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror`.
* `-O2` and `ASan+UBSan` builds both passed `check --mode strategy --count
  10000 --seed 995` twice internally with all `19` output SHA-256 digests
  identical (10,000-probe SHA-256:
  `e918bd7e0fcb69d46a881753da31ce0d9c326a4483552b330f939bbfe0071ed2`).
* Later-turn latency over `65,870` interactive replies (including pipe I/O):
  **p50 `0.0480 ms`**, **p95 `0.1645 ms`**, **p99 `0.2104 ms`** (`< 10 ms`),
  **max `2.3128 ms`** (`< 20 ms`); first-turn max **`2.5557 ms`** (`< 1000 ms`).

```sh
D=products/code_royale/experiments/cr008
python3 -B "$D/build.py"
PYTHONPATH=. python3 -B "$D/latency.py"
python3 -B "$D/checks.py"
python3 -m unittest products.code_royale.tests.test_cr008 -v
sha256sum -c "$D/controls.sha256"
(cd "$D" && sha256sum -c preregistered.sha256 freeze.sha256 results.sha256)
python3 -m factory.publish hygiene
```

# CR-008 Preregistration

Offline only. Zero network calls, platform games, submissions, or changes to
frozen baselines, releases, or prior experiments. The decision target is
simultaneous offline improvement over **both** ranked Gold release `42109365`
and held candidate `cr007` on a Gold + Empress-Boss-caliber opponent panel.

## Sampling and decision

* Use `splits.py` seed `800995`, explicitly rejecting all `cr005` development
  and holdout maps, `cr006` dev and holdout seeds, `cr007` dev and holdout
  seeds, and all 26 recorded live/diagnostic replay seeds. Accept 3 balanced
  layouts per starting HP (`25, 30, ..., 100`) for `dev.seeds` (48 layouts)
  and 8 per starting HP for `holdout.seeds` (128 layouts).
* Evaluate both seats against 9 opponents: 7 independent Gold-calibrated
  styles (`empress`, `wall`, `denial`, `siege`, `fortress`, `blitz`,
  `adaptive`) plus direct comparators `42109365` and `cr007`. Development has
  `48 × 2 × 9 = 864` games per policy; reserved holdout has `128 × 2 × 9 =
  2,304` games per policy per profile (`23,040` holdout games across 5
  policies and 2 profiles).
* Only `dev.seeds` (and diagnostic replay inspection) may guide design and
  ablations. Commit `candidate.cpp` and `freeze.sha256` before the single
  reserved evaluation (`run.py --holdout`), which evaluates both `live-Gold`
  (`250` turns, `25` Knight HP, `1` birth sweep) and `pinned` sensitivity
  (`200` turns, `30` Knight HP, converged birth).
* Score `1 / 0.5 / 0` for win / draw / loss. Average the 18 paired differences
  within each layout and resample the 128 whole-layout means 10,000 times with
  replacement using `random.Random(800996)` (95% CI at sorted indices `249`
  and `9749`).

## Preregistered ADVANCE gates (`live-Gold`)

1. **Beats `42109365` decisively:** 95% whole-layout bootstrap CI lower bound
   `>= +0.050` (`+5.0 pp`), direct head-to-head vs `42109365` `> 0.55`
   (`55%`), every marginal subgroup difference (`empress`, `wall`, `denial`,
   `siege`, `fortress`, `blitz`, `adaptive`, `42109365`, `cr007`, `low` HP
   25–45, `middle` HP 50–70, `high` HP 75–100, `seat0`, `seat1`) `>= -0.020`
   (`-2.0 pp`), and both own zero-HP death windows (`T1–100` and `T101–250`)
   individually `<= 42109365`.
2. **Beats `cr007` with genuine offensive conversion:** 95% whole-layout
   bootstrap CI lower bound strictly `> 0.0`, direct head-to-head vs `cr007`
   `> 0.55` (`55%`), and **mean enemy terminal HP strictly lower than
   `cr007`** (`candidate.enemy_hp < cr007.enemy_hp`).
3. **Sensitivity & technical gates:** positive paired gain over both
   `42109365` and `cr007` under `pinned` (`200 / 30`), zero command warnings
   or faults across all policies and profiles, standalone deterministic
   single-file C++17 source with zero compiler warnings (`-Wall -Wextra
   -Wpedantic -Werror`), later-turn p99 `< 10 ms` and max `< 20 ms` via
   `latency.py`, identical output hashes across `-O2` and ASan+UBSan on
   `products.code_royale check --mode strategy --count 10000 --seed 995`,
   passing `test_cr008.py`, and `python3 -m factory.publish hygiene` reporting
   `0` issues. `HOLD` on any failed gate.

## Panel qualification on `dev.seeds` before challenger work

All 7 scripted opponents use an independent public-observation 5-substep
steering and kiting engine and never invoke ranked or candidate code:
* `empress`: 3-tower heavy fortress (`785` HP armor, towers established by
  T15/T21/T30) with protected backline mines and steady 1–2 barracks Knights.
* `wall`: 2–3 heavy tower repair turtle (`790` HP armor) with protected
  backline economy, late shelter when ahead, and counter-Giant against `>=3`
  hostile towers.
* `denial`: fast forward 2-barracks Knight pressure + reachable mine/barracks
  queen raids.
* `siege`: Giant-first tower breaker (`>=1` hostile tower, `income >= 4`)
  backed by Knights.
* `fortress`: 3-tower bunker + Archer anti-Giant / anti-Knight support.
* `blitz`: multi-barracks (`2–3` Knight barracks) tempo snowball + Giant
  breaker against `>=3` towers.
* `adaptive`: switches between Giant siege (on tower count or `>=1100`
  combined enemy tower HP), heavy tower defense, and opportunistic mine raids.

[Qualification](qualification.csv) on the 48 development layouts confirms alignment
with live Gold: `42109365` scores `.4051` overall, while `cr007` scores `.5266`
— surging in own HP (`36.41 → 46.10`) yet leaving **higher enemy terminal HP**
(`41.89 → 45.12`), buying **`0.00` Giants** across all 7 scripted styles, and
scoring `< .50` against `wall` (`.4740`), `denial` (`.4896`), `blitz`
(`.4896`), and `adaptive` (`.4323`).

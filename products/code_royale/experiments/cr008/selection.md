# CR-008 Development Selection

Locked preregistration, Gold + Empress-Boss-caliber opponent panel, and
disjoint splits (`dev.seeds` 48 layouts, `holdout.seeds` 128 layouts) at
`3bde435` prior to creating `candidate.cpp`. All exploratory sweeps and
[final single-factor ablations](ablations.csv) ran strictly on `dev.seeds`
(`48 × 2 × 9 = 864` games per policy).

## Surgical changes over `CR-007`

1. **Tower-count and tower-HP Giant siege (`giant = 3`, `siegeHP = 1250`,
   `heavyFortHP = 1450`):**
   Trigger `BARRACKS-GIANT` against `>= 3` hostile towers or `>= 2` massive
   towers with combined HP `>= 1250` (`noSiegeHP` drops overall score by
   `1.74 pp` and raises enemy terminal HP `34.31 → 36.16`; reverting to
   `giant = 4` collapses score `0.6765 → 0.5376` and spikes enemy terminal HP
   `34.31 → 44.92`). Against single-barracks mega-fortresses (`hostileHP >=
   1450`, e.g., Empress Boss), lower Giant build income from `6` to `5` while
   keeping `6` against multi-barracks blitzers (`noHeavyFort` loses `2.14 pp`
   overall and `4.17 pp` on `empress`). Once `BARRACKS-GIANT` is built, allow
   training at `income >= 5 || gold >= 140` when `>= 2` towers (`>= 900` HP)
   remain.
2. **Prevent non-critical tower repairs from hijacking production and siege
   (`hijackCap = 400`, `second = 8` after T45 or `cash >= 160` late):**
   In `CR-007`, friendly towers below `650` HP omitted the `dist(s, enemy)`
   penalty applied to empty barracks sites, perpetually hijacking `want = 4`
   (`BARRACKS-GIANT`) and `want = 2` (2nd `BARRACKS-KNIGHT`) whenever 3–4
   friendly towers decayed. Restricting barracks hijacks to towers below `400`
   HP (`hijack650` loses `3.30 pp` overall, `8.85 pp` on `empress`, and raises
   enemy HP `34.31 → 37.35`) and unlocking a 2nd Knight barracks at `income >=
   8` after `T45` (`second9` loses `1.91 pp`) breaks the tower-polishing loop
   while preserving injured towers.
3. **Threat- and endgame-safe double-wave synchronization (`sync = 3`):**
   Keep double-barracks synchronization against `>= 2` hostile towers only
   when threats are not adjacent (`nearest > 220`) and not trailing after
   `T210` (`noSync` loses `0.41 pp` and raises enemy HP `34.31 → 34.95`).
4. **Simulated 18th heading toward repairable cover in `dodge()` (`simPull`):**
   Add a 5-substep-simulated candidate step toward the best friendly tower
   needing repair plus a small `-4` tie-breaker against idle `WAIT` when not
   touching a repairable tower. Removing `simPull` is the second largest
   regression (`0.6765 → 0.6163`, `-6.02 pp`, late deaths `52 → 80`, idle
   `WAIT`s `5.96 → 9.45`). Keep 5-turn horizon (`shortMicro` drops to `0.5399`)
   and protected mining / tower reclamation (`noRecovery` drops to `0.6516`).
5. **HP-differential-aware `finale` (`hpFinale = 1`) & opportunistic safe
   demolition (`demolish = 140`):**
   In the last 16 turns, camp tower cover only when leading or tied (`q.hp >=
   enemy.hp`) and cut off Knight training early only when strictly leading
   (`q.hp > enemy.hp`), always training until `remaining <= 5` when trailing or
   tied (`noFinale` loses `0.87 pp` overall and `1.56 pp` direct vs `cr007`).
   Outside `danger`, step onto adjacent enemy mines or barracks within `140`
   travel distance when outside all hostile tower ranges.

## Development summary (`dev.seeds`, 864 games)

* **CR-008 candidate:** **`.676505`** (`own_hp = 46.77`, `enemy_hp = 34.31`,
  `7` early / `52` late deaths, `0.71` Giants, `28.29` Knight hits).
* **Gold `#10` (`42109365`):** `.405093` (`own_hp = 36.41`, `enemy_hp = 41.89`,
  `22` early / `135` late deaths) — CR-008 gains **`+27.14 pp`**, `73.96%`
  direct head-to-head.
* **Held `cr007`:** `.526620` (`own_hp = 46.10`, `enemy_hp = 45.12`, `5` early
  / `62` late deaths) — CR-008 gains **`+14.99 pp`**, **`58.85%`** direct
  head-to-head, **`+0.66` higher own HP**, and **`-10.81` lower enemy HP**.
* Diagnostic sanity check across the 8 live `cr007-v1` seeds/seats against
  matched panel archetypes improves aggregate score `3.0/8 → 4.0/8` and flips
  total HP margin from `-111` (`42109365`) and `-60` (`cr007`, `0` Giants) to
  `**+8**` (`432` own HP vs `424` enemy HP, `2` Giants).

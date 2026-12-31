# LOCM-003 · Silver-Loss Forensics & Offline Full-Rules Upgrade

Status: **Offline package frozen, awaiting Gold promotion binding and independent Kimi 3.1 Pro review.** No live CodinGame API calls were made, no Silver/Gold job or live plan was created, no shared databases were modified, and sealed split `qualification-03` (512 balanced layouts) remains strictly unspent.

| Artifact | Value |
| --- | --- |
| Candidate | [candidate.cpp](candidate.cpp) (`18,206` bytes) |
| Candidate SHA-256 | `f7425da3c6089a63eee74ad62bba2abe87c4b86cef616a5fbebdf47dd8ba5cc9` |
| Incumbent baseline (`LOCM-002`, `42161339`) | `ef153ea0e57174b621f4975f3cb9bb76a8521397d15f8924592905120092512b` |
| Splits digest (`splits.json`) | `62174d091f448d3bd46398142ec82d9861d9d5f3826dce2c517694c4d838076d` |
| Reserved unspent split | `qualification-03` (`512` layouts, `256` dense / `256` sparse) |

## Silver & Bronze loss forensics (`42161339`)

Audited all `320` archived Bronze (`134W–6L`) and Silver (`152W–28L`: Seat 0 `83–7`, Seat 1 `69–21`) battles read-only (`34` total losses). Exact legal continuation enumeration (`tactics.py`) and expansion-count replay probing (`forensics.py`) confirmed:

- **0 missed lethals** and **0 search node-cap hits** (`maxNodes <= 4,224` vs `12,500` cap) across all `34` losses.
- **Draft / attrition deficit:** `LOCM-002` drafted lighter curves (`3.33–3.46` avg cost vs opponent `3.84–4.13`), fewer Guards (`7.33–9.29` vs `8.67–11.57`), and fewer Red removal items (`0.17–0.57` vs `1.20–2.00`), leaving `shortHand <= 2` in **23/34** losses and `enemyWide >= 4` (3+ enemy creatures) in **25/34** losses.
- **Seat 1 coin/tempo drop:** In Silver Seat 1 losses, turn-1 coin spend was followed by turn-2 summon rate falling to **`0.62`** (vs **`0.90`** in Seat 1 wins) and `t3power` falling to **`+1.81`** (vs **`+3.30`** in wins).
- **Missing opponent-reply defense:** **`5/34`** final loss positions (`957336361`, `957349287`, `957349693`, `957350362`, `957350373`) had a surviving legal line against an immediate enemy board lethal.
- **Empty-deck fatigue:** **`2/34`** losses (`957349287`, `957350373`) suffered unmodeled fatigue damage.

## Key upgrades vs `LOCM-002`

1. **Calibration-learned 160-card draft priors + curve/synergy shaping:** Combines three draw-window priors from calibration-only self-play with seat-aware 1–2 drop targets (`9` Seat 1 vs `8` Seat 0), Guard/removal/carrier balance, and high-cost curve caps.
2. **Seat 1 bonus-mana bridge preservation:** Preserves the Seat 1 bonus mana when a 3-drop bridges the curve without a competing same-cost play.
3. **256-subset reserve hand-mask evaluation:** Values held flexible removal/buffs/answers (`151`, `53`, `139`, `116`, Red items, Green buffs) and tracks next-turn burn potential across remaining hand masks.
4. **Exact empty-deck fatigue & turn-50/51 tracking:** Models empty-deck checks before hand-cap cancellation and switches deck counts to `0` at battle turn `50/51`.
5. **Dual-criteria beam & opponent-reply minimax:** Expands up to `18,000` nodes with `74` value + `16` reach beam slots (22-action bound, `32,768`-slot transposition table) and evaluates top `56` finalists with a bounded opponent-reply attack minimax (`budget=240`) including rune-draw denial and visible-lethal avoidance.

## Offline sparring calibration (`calibration-03`, 192 layouts)

Three distinct full-rules opponent policies (`tempo`, `fortress`, `artifacts`) meaningfully challenged frozen `LOCM-002` in both seats (wins vs `LOCM-002` out of `192` games per seat):

| Opponent | Seat 0 wins | Seat 1 wins |
| --- | ---: | ---: |
| `tempo` | `74 / 192` | `87 / 192` |
| `fortress` | `122 / 192` | `152 / 192` |
| `artifacts` | `139 / 192` | `146 / 192` |

## Development results (`development-03`, 384 layouts, 3,072 matched pairs)

All subgroup 95% whole-layout bootstrap lower bounds (`2,000` resamples) are strictly positive, with **0 candidate or opponent warnings/faults** across `280,001` candidate turns.

| Slice | Baseline (`LOCM-002`) | Candidate (`LOCM-003`) | Gain | 95% CI |
| --- | ---: | ---: | ---: | --- |
| **Overall** | `1,260 / 3,072` (`41.02%`) | **`2,229 / 3,072` (`72.56%`)** | **`+31.54 pp`** | `[+28.87, +34.28 pp]` |
| **Seat 0** | `706 / 1,536` (`45.96%`) | **`1,221 / 1,536` (`79.49%`)** | **`+33.53 pp`** | `[+30.08, +37.17 pp]` |
| **Seat 1** | `554 / 1,536` (`36.07%`) | **`1,008 / 1,536` (`65.62%`)** | **`+29.56 pp`** | `[+26.11, +33.20 pp]` |
| `incumbent` (`LOCM-002`) | `384 / 768` (`50.00%`) | `598 / 768` (`77.86%`) | `+27.86 pp` | `[+24.87, +30.73 pp]` |
| `tempo` | `448 / 768` (`58.33%`) | `560 / 768` (`72.92%`) | `+14.58 pp` | `[+10.42, +18.88 pp]` |
| `fortress` | `219 / 768` (`28.52%`) | `519 / 768` (`67.58%`) | `+39.06 pp` | `[+34.77, +43.36 pp]` |
| `artifacts` | `209 / 768` (`27.21%`) | `552 / 768` (`71.88%`) | `+44.66 pp` | `[+40.76, +48.83 pp]` |
| `dense` stratum | `610 / 1,536` (`39.71%`) | `1,129 / 1,536` (`73.50%`) | `+33.79 pp` | `[+30.27, +37.37 pp]` |
| `sparse` stratum | `650 / 1,536` (`42.32%`) | `1,100 / 1,536` (`71.61%`) | `+29.30 pp` | `[+25.20, +33.33 pp]` |

Leave-family-out minimum 95% lower bound: **`+24.31 pp`** (omitting `artifacts`).

## Parity, safety & latency

| Check | Result |
| --- | --- |
| Ranked replay parity (`Bronze`+`Silver`) | `320` games, `159` cards, `17,735` actions, **`0` divergences** |
| Official Java full-rules oracle | `252` games, **`160` cards**, `18,307` actions, **`0` divergences** |
| Strategy check | **`5,000` turns, PASS** |
| ASan + UBSan check | **`1,000` turns, PASS** |
| Development latency (`3,072` games) | turn-0 max **`5.82 ms`**, battle-0 max **`1.06 ms`**, later p99 **`0.95 ms`**, max **`4.13 ms`** |
| Protocol stress latency (`5,000` batches) | turn-0 max **`1.86 ms`**, p99 **`1.75 ms`**, max **`4.63 ms`** |

## Read-only audit commands for Kimi 3.1 Pro

```sh
python3 -B -m products.legends_of_code_magic.experiments.locm003.audit
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798706309997978170-2e86b58a
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798707250331648870-788a1ff9
sha256sum -c runs/legends_of_code_magic/locm003/start.sha
make PRODUCT=legends_of_code_magic phase2
```

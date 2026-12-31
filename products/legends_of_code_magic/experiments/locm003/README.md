# LOCM-003 · Silver-Loss Forensics & Offline Full-Rules Upgrade

**Released as CodinGame submission `42162209` — `GOAL_REACHED`: settled Legend `#36 / 253` (global `#36 / 3,517`, score `24.51`).** Offline engine frozen in `99ee45a`; Gold job `job-1798715674623949705-588cecb6` passed sealed qualification, the 12-pair live screen, and Kimi 3.1 Pro final `APPROVE_RELEASE` review (0 findings) with the exact same source.

| Artifact | Value |
| --- | --- |
| Candidate | [candidate.cpp](candidate.cpp) (`18,206` bytes) |
| Candidate SHA-256 | `f7425da3c6089a63eee74ad62bba2abe87c4b86cef616a5fbebdf47dd8ba5cc9` |
| Incumbent baseline (`LOCM-002`, `42161339`) | `ef153ea0e57174b621f4975f3cb9bb76a8521397d15f8924592905120092512b` |
| Gold gate manifest | [gates.json](gates.json) (`b775dc92c7796f1fe830b4e92b671db68c5be57f7e9c5df2470acc0f26035af6`) |
| Qualification runner | [qualify.py](qualify.py) (`12ff22363e6a350b3431daf958c9e1f2dcc0c6ad6dfb0f27ab028c50662ba289`) |
| Private Gold live plan | `runs/legends_of_code_magic/LOCM-003.plan.json` (`272f940af665acc41de5992d11ac9690a9baba33038a849a887c40e38e2ecea2`) |
| Live plan cohort digest | `9c4cdaccffa530784a292c195aaf3aaf7599d31b98b361871d59ef1fade8f080` (`12` pairs / `24` games) |
| Development report digest | `9f572f7a9d2063bcdbc9a95ec59787115b9f60e96fe17606105d4bdd5ada85f1` |
| Splits digest (`splits.json`) | `62174d091f448d3bd46398142ec82d9861d9d5f3826dce2c517694c4d838076d` |
| Completed sealed split | `qualification-03` (`512` layouts, `256` dense / `256` sparse) |

## Gold live screen binding

`LOCM-002` (`42161339`) settled Gold `#2 / 309` at `23.79` vs boss `2086046` (`24.02`, `136W–84L`, `61.82%`). The predeclared plan bound `12` distinct Gold opponents (`3` Seat-0 losses, `3` Seat-1 losses, `3` Seat-0 wins, `3` Seat-1 wins; exact `expected_options` Java 8 order; `min_pairs: 12`, `min_gain: 0.125`; replay IDs `957371773`, `957372630`, `957372719`, `957373195`, `957373243`, `957373737`, `957370974`, `957370976`, `957370979`, `957370980`, `957370983`, `957370984`).

## Silver and Bronze loss forensics (`42161339`)

All 320 ranked games reconstructed under the same 160-card rules. The two environment statements differ in the Bronze introduction, an item note and formatting. The replay comparison verified picks, accepted actions, warnings and outcomes. Silver finished 152–28 (Seat 0 **83–7**, Seat 1 **69–21**) and Bronze 134–6 (65–5 and 69–1).

### Opening tempo

These are descriptive comparisons within Silver Seat 1. Opponent mix and the shared draft constrain causal interpretation. Power means friendly attack minus enemy attack immediately after our action sequence.

| Measure | 21 losses | 69 wins |
| --- | ---: | ---: |
| Turn-one summon | 19/21 | 60/69 |
| Turn-one bonus spent | 16/21 | 55/69 |
| Turn-two summon | 13/21 | 62/69 |
| Turn-two summon after spending the bonus on turn one | 9/16 | 49/55 |
| Mean turn-two mana spent | 1.38 | 1.94 |
| Mean power after turns three / five | +1.81 / +1.38 | +3.30 / +6.28 |
| Nonpositive power after turn five | 9/21 | 6/69 |

Spending both mana on turn one was common in both groups. The larger gap came on the follow-up. Seven of the eight turn-two summon misses in losses had no affordable creature. The losing decks still averaged 10.24 creatures costing at most two, close to 10.39 in wins. The candidate rewards saving the bonus when it opens a three-drop and there is no second two-drop. A blanket delay would sacrifice playable openings. Seat 0 losses retained +6.86 power on turn five versus +7.20 in wins. All six Bronze losses also had positive turn-five power and lasted at least 13 own turns.

### Draft and attrition

Both players draft 30 cards from identical offers. In Silver losses, our mean deck had 6.89 creatures costing five or more against 10.36, 7.82 Guards against 10.11 and 0.57 Red items against 1.39. We drafted more Charge (4.36 vs 3.71), Drain (6.14 vs 4.61), Lethal (3.46 vs 2.36) and Ward (4.25 vs 3.64), but fewer Breakthrough bodies (4.11 vs 5.79). The imbalance favored early trades over durable threats and removal. Bronze losses were more extreme with 12.50 cheap creatures, 0.17 Red items and 0.83 bonus draws vs 6.83, 2.00 and 2.67.

Silver losses had 51 Green uses, 10 Red uses and eight Blue uses (six creature targets, two face). Sixteen decks had no Red item. Final actionable turns started behind Guards in 22/28 games, including 11 with multiple Guards. Opponents finished above five health in 24/28. Across both leagues, 23/34 losses included a hand of two or fewer cards and 25/34 had at least four turns facing three or more creatures.

### Tactical limits

- An independent search of legal continuations found **zero missed immediate lethals in 467 actionable loss turns**. The baseline reproduced every recorded decision. Instrumented searches peaked at 2,965 nodes in losses and 4,224 across all games against a 12,500 limit. This leaves room for beam ordering errors and longer-term mistakes.
- **30/34** opponents could finish using the board alone. Only Bronze game `957336361` had a last-turn alternative that prevented that visible lethal. It may still have lost to hidden cards. Two Silver finishes required cards from hand, including removal plus Charge in `957349693` and the all-ability creature in `957350362`. Two ended on the next fatigue draw (`957349287`, `957350373`).
- Silver Seat 1 losses broke zero opposing runes through turn five vs 35 total in wins. The evidence supports a lack of early pressure. It does not show that excessive early rune breaks caused these losses. The search prices extra draws only when hand space and deck permit them, and checks when a Guard trade enables lethal.

### Loss inventory

The four most frequent Silver opponents accounted for 25/28 losses. Their winning decks varied substantially. Opponent `7032734` averaged 13.38 expensive creatures, `6937551` averaged three Red items, `2424365` averaged 5.83 Charge creatures and `4935397` averaged 10.8 Guards.

| League | Opponent ID | Seat 0 game IDs | Seat 1 game IDs |
| --- | --- | --- | --- |
| Silver | `7032734` | `957350083`, `957350341` | `957349293`, `957349664`, `957349685`, `957350314`, `957350373`, `957350426` |
| Silver | `6937551` | `957349719`, `957350389` | `957349287`, `957350200`, `957350385`, `957350388` |
| Silver | `2424365` | `957350431` | `957349509`, `957349693`, `957350000`, `957350365`, `957350413` |
| Silver | `4935397` | `957349743` | `957349744`, `957350292`, `957350362`, `957350402` |
| Silver | `3491972` | — | `957349137` |
| Silver | `3123059` | — | `957349359` |
| Silver | `2080309` | `957350382` | — |
| Bronze | `2071904` | `957336138`, `957336330`, `957336347` | `957336353` |
| Bronze | `3426300` | `957335985` | — |
| Bronze | `3858270` | `957336361` | — |

## Key upgrades vs `LOCM-002`

1. The draft combines three draw windows from calibration self-play. It targets nine low-cost attacking creatures in Seat 1 and eight in Seat 0, rewards efficient removal and Guards, and discounts excess buffs and expensive cards.
2. On early Seat 1 turns, the search gives a small bonus to preserving the extra mana when it enables a stronger follow-up.
3. For each of up to 256 hand subsets, the evaluator tracks potential next-turn damage and the value of holding flexible answers. It distinguishes using removal to kill a threat from spending it on a minor target. The damage estimate assumes suitable buff targets and a clear path to face.
4. The engine checks for an empty deck before applying the eight-card hand cap. It accounts for forced fatigue on each player's 51st battle turn.
5. The beam retains up to 74 lines by value and 16 by reach. It considers interleaved summons, attacks and item targets with an 18,000-node cap and a 32,768-slot transposition table. For each of up to 56 finalists, it searches up to 240 enemy attacks across legal sequences, including stopping to deny rune draws. Hidden cards remain uncertain. The shared draft informs risk estimates for removal and burst damage.

## Offline sparring calibration

The private reservation uses Java’s 48-bit seed identity. It excludes prior LOCM splits, replay seeds and the first 10,000 integers. Each split balances Guard-dense and Guard-sparse offers. Draft training used only the 1,024 calibration layouts. [fit.cpp](fit.cpp) estimates card strength by position in the shuffled deck (first six, next five, next five). 1,048,576 randomized two-action rollout games informed the candidate and 589,824 greedy games informed sparring. These are training samples on reused layouts. All reported match scores come from fresh processes under the full referee.

The first 192 calibration layouts tested the panel. Tempo emphasizes immediate damage and Charge. Fortress emphasizes Guards, removal, and denying rune draws. Artifacts prioritizes items, draw and Ward and evaluates both face and trade replies. The columns identify **LOCM-002’s seat**.

| Opponent | Wins vs Seat 0 | Wins vs Seat 1 |
| --- | ---: | ---: |
| `tempo` | `74 / 192` | `87 / 192` |
| `fortress` | `122 / 192` | `152 / 192` |
| `artifacts` | `139 / 192` | `146 / 192` |

## Development results (`development-03`, 384 layouts, 3,072 matched pairs)

All subgroup 95% whole-layout bootstrap lower bounds (`2,000` resamples) are strictly positive, with **0 candidate or opponent warnings/faults** across `280,001` exchanges in the candidate games (`140,126` candidate decisions).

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

Against the incumbent alone, LOCM-003 won 331/384 in Seat 0 and 267/384 in Seat 1. Each gain uses the same seed, seat and opponent as the baseline. The incumbent row uses LOCM-002 self-play as the baseline. Intervals describe paired percentage-point differences across layouts. They are offline estimates and do not establish a live Legend ranking.

## Parity, safety & latency

The upstream Java engine at `1aacfeafcf183b9e3bd79b037391e990b9a49749` matched 251,823 ranked lines and 224,732 generated lines (220 full-rules and 32 reduced-pool games). The candidate probe independently replayed accepted actions through its own legal move generator, comparing hand masks, mana, health, runes, draws and creature state. Coverage included all six abilities, all three item colors, Blue face use and empty decks.

| Check | Result |
| --- | --- |
| Ranked replay parity (`Bronze`+`Silver`) | `320` games, `159` cards, `17,735` actions, **`0` divergences** |
| Official Java full-rules oracle | `252` games, **`160` cards**, `18,307` actions, **`0` divergences** |
| Strategy check | **`5,000` turns, PASS** |
| ASan + UBSan check | **`1,000` turns, PASS** |
| Development latency (`3,072` games) | turn-0 max **`5.82 ms`**, battle-0 max **`1.06 ms`**, later p99 **`0.95 ms`**, max **`4.13 ms`** |
| Protocol stress latency (`5,000` turns) | turn-0 max **`1.86 ms`**, p99 **`1.75 ms`**, max **`4.63 ms`** |

## Sealed qualification (`qualification-03`, 512 fresh layouts, 4,096 pairs)

Executed once after Kimi 3.1 Pro `APPROVE_SEALED_AND_LIVE_SCREEN` authorization. All subgroup 95% whole-layout bootstrap lower bounds (`2,000` resamples) passed with **0 candidate or opponent warnings/faults** across `370,883` exchanges in the candidate games. Report SHA-256: `1b332f85c78d9c8bb3845b4ac09469a27521624d9bcf446c956519c0c6cfc5e1`.

| Slice | Baseline (`LOCM-002`) | Candidate (`LOCM-003`) | Gain | 95% CI |
| --- | ---: | ---: | ---: | ---: |
| **Overall** | `1,684 / 4,096` (`41.11%`) | **`2,902 / 4,096` (`70.85%`)** | **`+29.74 pp`** | `[+27.42, +32.15 pp]` |
| **Seat 0** | `943 / 2,048` (`46.04%`) | **`1,552 / 2,048` (`75.78%`)** | **`+29.74 pp`** | `[+26.61, +32.81 pp]` |
| **Seat 1** | `741 / 2,048` (`36.18%`) | **`1,350 / 2,048` (`65.92%`)** | **`+29.74 pp`** | `[+26.56, +33.06 pp]` |
| `incumbent` (`LOCM-002`) | `512 / 1,024` (`50.00%`) | `774 / 1,024` (`75.59%`) | `+25.59 pp` | `[+23.05, +28.12 pp]` |
| `tempo` | `573 / 1,024` (`55.96%`) | `734 / 1,024` (`71.68%`) | `+15.72 pp` | `[+11.82, +19.73 pp]` |
| `fortress` | `303 / 1,024` (`29.59%`) | `698 / 1,024` (`68.16%`) | `+38.57 pp` | `[+34.86, +42.19 pp]` |
| `artifacts` | `296 / 1,024` (`28.91%`) | `696 / 1,024` (`67.97%`) | `+39.06 pp` | `[+35.25, +42.97 pp]` |
| `dense` stratum | `837 / 2,048` (`40.87%`) | `1,489 / 2,048` (`72.71%`) | `+31.84 pp` | `[+28.56, +35.11 pp]` |
| `sparse` stratum | `847 / 2,048` (`41.36%`) | `1,413 / 2,048` (`68.99%`) | `+27.64 pp` | `[+24.17, +30.96 pp]` |

Leave-family-out minimum 95% lower bound: **`+24.09 pp`** (omitting `artifacts`). Latency (`4,096` games, `177,376` later turns): turn-0 max **`2.49 ms`**, battle-0 max **`1.25 ms`**, later p99 **`0.97 ms`**, max **`5.32 ms`**.

## Gold live paired screen (12 pairs, 24 games)

Generated programmatically in [LOCM-003.paired-summary.json](../LOCM-003.paired-summary.json) (report SHA-256 `5139e7426938f9ead4e0fab2bd6c3c882c81732b0f1484effc2e7a6c8f1a0557`; frozen plan `272f940af665acc41de5992d11ac9690a9baba33038a849a887c40e38e2ecea2` unchanged via `--work-plan`).

| Slice | Pairs | Baseline W-D-L | Candidate W-D-L | Mean gain |
| --- | ---: | ---: | ---: | ---: |
| **Overall** | `12` | `7-0-5` | **`10-0-2`** | **`+0.250`** |
| **Seat 0** | `6` | `4-0-2` | **`5-0-1`** | **`+0.167`** |
| **Seat 1** | `6` | `3-0-3` | **`5-0-1`** | **`+0.333`** |

`4` improved, `7` unchanged, `1` worsened (`min_gain: +0.125`, verdict `PASS`, `0` candidate faults, `0` baseline faults).

## Live release outcome (`42162209`, `GOAL_REACHED`)

Authorized release verified with exact readback (`source_sha256 == readback_sha256 == f7425da3c6089a63eee74ad62bba2abe87c4b86cef616a5fbebdf47dd8ba5cc9`). All `480 / 480` battles synced into private telemetry and exported in [attribution.json](../../history/attribution.json).

| League | Rules | Rank | Score / Boss | Battles | W-D-L | Seat 0 / Seat 1 |
| --- | --- | --- | --- | ---: | --- | --- |
| Gold | `Gold:6adb864b…` | `1 / 309` | `27.17 / 24.53` | `220` | `174-0-46` (`79.09%`, `+17.27 pp` vs `LOCM-002`) | `95-15` (`86.36%`) / `79-31` (`71.82%`) |
| **Legend** | `Legend:6adb864b…` | **`36 / 253`** (`36 / 3,517` global) | **`24.51 / —`** | `260` | **`153-0-107` (`58.85%`)** | `90-40` (`69.23%`) / `63-67` (`48.46%`) |

## Read-only audit commands for Kimi 3.1 Pro

Run from the repository root with the private evidence present. The default `locm003.audit` mode requires an unspent qualification split and intentionally fails after qualification. The explicit post-qualification mode checks the recorded review and ledger, recomputes both matrices and latency from stored measurements, and verifies the Bronze/Silver archive, fitted tables and [offline evidence hashes](offline-digests.json). Neither mode plays games or registers seeds.

```sh
python3 -B -m products.legends_of_code_magic.experiments.locm003.audit --post-qualification
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798706309997978170-2e86b58a
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798707250331648870-788a1ff9
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798715674623949705-588cecb6
```

The separate `make PRODUCT=legends_of_code_magic phase2` regression run passed 137 factory tests, 28 product tests, strict comparison and four mutation controls. It writes local reports.

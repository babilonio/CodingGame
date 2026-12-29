# CR-011 development candidate

**Offline only.** CR-005 remains the production bot. Revision 7 passed development but failed three checks in [fresh validation](../w5/README.md). The independent arena review remains open. Sealed qualification and live testing did not proceed.

[Standalone C++17 source](candidate.cpp) · [Full development evaluation](dev_report.json) · [Arena methodology](../w2/README.md)

## Play style

The Queen develops mines, places Knight barracks toward the opponent, and reinforces nearby towers. She tracks one construction target at a time. She estimates the arrival of visible Knights and upcoming enemy purchases before starting a trip. A stalled or interrupted project triggers a site and role cooldown. The evasion search keeps four candidate paths for four turns and simulates up to eight pursuing Knights, obstacle collisions, and friendly tower fire. This local approximation omits other units and future spawns.

When low on income, the Queen can open or upgrade a sheltered mine while the nearest Knight is still distant. She can convert a weak third tower if another tower covers the site and income has dropped to two or less. The search rewards overlapping tower coverage and penalizes fleeing beyond the defensive ring. When choosing a new project with production and defense already in place, she avoids exposed economic and production sites near enemy Knight barracks.

The opening can delay the first Knight purchase until another is affordable five turns later. Two ready barracks can save for a simultaneous attack. A durable enemy wall can trigger a Giant barracks project. The bot checks current income and cash for follow-up Knights and permits only one active or training Giant. The estimate assumes continued income. It does not model every possible mine loss or enemy repair.

## Seven development trials

Each version played 9,216 simulated matches on the same 96 development layouts, both seats, seven panel opponents, five historical bots, and four physics profiles. Gains use equal family weighting against CR-005. Direct scores count draws as half. These are exploratory comparisons on reused maps. Each revision may change multiple decisions.

| Revision | Gold panel gain | Direct score vs CR-005 on Gold | Wasted travel per game |
|---|---:|---:|---:|
| Knights only | +0.30 pp | 53.91% | 18.66 |
| Conditional siege | +8.18 pp | 63.54% | 15.65 |
| Finish short trips and avoid contested sites | +8.29 pp | 62.50% | 14.06 |
| Earlier barracks and stricter trip limits | +2.04 pp | 35.94% | 11.26 |
| Restored opening and timed trips | +8.42 pp | 61.46% | 11.62 |
| Restore sheltered income and relax siege funding | +7.94 pp | 62.76% | 11.82 |
| Stay under overlapping tower fire and avoid enemy spawns | +10.72 pp | 65.36% | 11.60 |

## Selected development version

Revision 7 passed 46 of 46 checks. It scored 88.13% against the Gold panel compared with 77.41% for CR-005. The paired layout bootstrap interval for the gain was +7.57 to +13.91 percentage points. This interval does not account for selection on the same layouts. Direct Gold results against CR-005 were 124 wins, 3 draws and 65 losses. Against CR-008 the score was 42.97%.

Revision 6 improved the compact fortress result but failed six checks, including early deaths and overall Gold gain. Revision 7 returned to revision 5's siege funding and added stricter protection for mine recovery, a stronger incentive to stay in tower range and a check for incoming Knights near proposed construction. The changes were tested together, so the results do not isolate their individual effects.

The four checks missed by revision 5 now pass.

- The compact fortress score improved by 4.69 percentage points against baseline.
- The combined Boss gain was 5.21 points against a target of 5.
- The bot held 95 of 118 baseline wins against the economic double-punch opponent, exactly the minimum needed.
- The candidate had zero early deaths from the second seat on the Gold panel. Across both seats, CR-011 had one early death in 1,344 games and CR-005 had nine.

Useful late Knight batches per exposed turn were 95.14% of baseline, only just above the 95% threshold. The Boss opponents remain weak proxies for the real Boss. The source hash, runner manifest, standalone latency and all gate results are in the development report.

## Reproduce

From this directory, run the focused protocol checks or the complete development evaluation. The evaluator runs verification automatically and returns 1 if any performance threshold fails.

```sh
python3 verify.py --arena
python3 ../w2/cr011_arena.py evaluate --candidate external --split dev
```

The optional arena sanitizer check compared the optimized and ASan/UBSan builds on 112 panel matches and 80 direct matches across all four physics profiles. Both builds produced byte-identical result rows. The standalone protocol check also matched the adapter for all 750 turns.

The runner manifest includes compiler and relative paths. Repeating from a different directory can rebuild the binary. Latency measurements are machine-dependent. The saved report was generated from the parent directory.

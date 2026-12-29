# CR-017 nearest Knight ties

CR-017 fixes the Knight-selection issue found in Neon's CR-015 review. When
more visible Knights compete for the eight modeled slots than fit, all strictly
nearer Knights are selected before distance ties are resolved in public input
order. The 690-unit radius, cap of eight and collision order are unchanged.

The targeted regression and 10,000 randomized selection cases passed in both
strict and ASan/UBSan builds. The inherited mechanics and training checks also
passed. The [protocol check](verification.json) matched the full-search adapter
on all 870 turns, recorded zero truncations in 1,794 traced searches, and
measured 12.50 ms at p99 and 13.93 ms maximum after turn one. CR-015's known
limitations remain: across 6,144 local engagements, Queen damage matched, with
64 missing barracks demolitions and 89 other state mismatches.

The [matched Gold comparison](pooled_gold.json) used the 96 original development
layouts, both seats and 12 opponents. All 2,304 result rows were identical to
CR-015: zero changed outcomes or aggregate measurements. This shows
that the tie case did not arise in a way that altered these games; it does not
show that the correction is unnecessary or beneficial on every possible input.

| Opponent group | Games per bot | Changed rows | Score change |
|---|---:|---:|---:|
| [Four primary](focus_gold.json) | 768 | 0 | 0.00 pp |
| [Eight others](transfer_gold.json) | 1,536 | 0 | 0.00 pp |
| All | 2,304 | 0 | 0.00 pp |

No fresh validation, sealed qualification or online games were used. CR-017 is
not part of frozen CR-015's qualification. A later candidate incorporating this
fix needs its own evidence chain.

Reproduce from this directory with:

```sh
bash check.sh
python3 protocol.py
python3 compare_knights.py
```

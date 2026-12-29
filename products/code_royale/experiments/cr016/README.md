# CR-016 barracks contact and the second Queen

**Keep CR-015 as the lead candidate.** The corrections improved local
prediction fidelity, with no demonstrated improvement in game score.

The [planner](candidate.cpp) now resolves contacts with both Queens in seat
order. It assumes the opposing Queen does not move voluntarily. Before
structure actions it removes an enemy mine or barracks when our Queen is
touching it and it is the closest site. This can prevent a batch from
spawning on the turn its timer would reach zero.

[The shared test](../cr015/test.cpp) exercises 96 development layouts, two
seats, 16 directions, with and without a scheduled spawn. Each of the 6,144
cases starts with one to eight attacking Knights. All matched on Queen
damage, both Queen positions, Knight count, positions and health, and the
scheduled barracks state. CR-015 missed 64 demolitions and had 89 other
state differences. The test only checks isolated, single-turn encounters.

| Gold opponents | CR-015 | CR-016 | Change |
|---|---:|---:|---:|
| [Focus](focus_gold.json) | 75.72% | 75.39% | −0.33 pp |
| [Transfer](transfer_gold.json) | 87.17% | 86.98% | −0.20 pp |

The [pooled comparison](pooled_gold.json) lost 5.5 points across 2,304
games, a change of −0.24 percentage points. The paired 95% interval was
−0.65 to +0.15 points, resampling whole maps. Four layouts improved, nine
regressed and 83 were unchanged. Both versions recorded two early deaths.
Neither received warnings or faults. No new maps or live games were used.

Run the following from this directory after the CR-015 development
comparison. The scripts use the saved CR-015 matrices and check their
digests. Run protocol timing separately on an idle machine.

```sh
bash check.sh
python3 compare_queens.py
python3 protocol.py
```

[Protocol checks](verification.json) passed over 870 inputs. The default
build matched the full-search adapter and measured 10.98 ms at p99 and
11.84 ms maximum after turn one. No searches were truncated in 1,794
traced raids. The strict and sanitized tests passed in all three modes.

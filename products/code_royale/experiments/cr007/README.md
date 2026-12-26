# CR-007 · Code Royale Gold

**ADVANCE on the preregistered offline gates.** [Candidate](candidate.cpp)
scored 77.95% against 62.35% for 42109365, a paired **+15.60 percentage
points** with 95% whole-layout interval **[+12.30, +18.95]**. All 13
subgroups improved. Both death windows improved. Pinned sensitivity was
+13.11 points. The pinned referee and live engine still differ.
No network calls, platform games, submissions or release changes were made.
Promotion and live strength remain unverified.

## Sequence and evidence

1. [Replay audit](validation.md) at 45323ab. [T1–12 differences](turn_diffs.csv)
   use recorded/model order, blank for agreement and an e prefix for the
   opposing seat. Reducing the post-birth collision sweep count fixes both
   T7 inputs but T8 still diverges. Gold absolute HP error fell 241→162
   and exact warning streams rose 5→6 of 10. Exact final HP pairs stayed
   at zero. This is partial calibration.
2. [Protocol](protocol.md), [opponents](panel.hpp) and balanced splits
   committed at 5635288, with [qualification](qualification.csv) and a
   warning aggregation fix at ba1df83. A compile-only name qualification
   at 804367a preceded candidate fixtures. No seed overlap with CR-005 or
   CR-006. Seven scripts share a new steering engine independent of the
   ranked code. The eighth opponent is the release itself.
3. [Development selection](selection.md) and [ablations](ablations.csv)
   used 48 layouts only. [Freeze](freeze.sha256) d39cd6e preceded the
   only reserved invocation. SHA-256 of the standalone C++17 source is
   `23640a3cb2336ce1c79771058081e95a441b94cfe86b367a14bb036219ec05ff`.
4. The reserved split is **spent**. [Summary](holdout.json) and
   [terminal states](endpoints.csv) cover 128 layouts × both seats ×
   eight opponents × four policies × two profiles, 16,384 simulated
   matches. The tests independently reconstruct the score, confidence
   intervals, subgroups, survival and warning gates from those endpoints.
   Each interval uses 10,000 paired whole-layout bootstrap resamples.
   Uncertainty about mechanics and panel composition is outside those
   intervals.

## Reserved results

Model | Policy | W / D / L | Score | Candidate gain in pp [95% CI] | Deaths T1–100 / later
---|---|---|---:|---|---:
Gold | Candidate | 1565 / 63 / 420 | .779541 | — | 4 / 60
Gold | 42109365 | 1241 / 72 / 735 | .623535 | +15.60 [12.30, 18.95] | 33 / 114
Gold | 42051591 | 272 / 41 / 1735 | .142822 | +63.67 [59.99, 67.41] | 117 / 715
Gold | 42109100 | 223 / 31 / 1794 | .116455 | +66.31 [62.57, 70.02] | 94 / 796
Pinned | Candidate | 1568 / 32 / 448 | .773438 | — | 33 / 88
Pinned | 42109365 | 1296 / 39 / 713 | .642334 | +13.11 [9.77, 16.41] | 113 / 137
Pinned | 42051591 | 379 / 18 / 1651 | .189453 | +58.40 [53.74, 62.87] | 363 / 603
Pinned | 42109100 | 396 / 16 / 1636 | .197266 | +57.62 [53.00, 61.96] | 347 / 634

Gold subgroup | 42109365 | Candidate | Gain in pp
---|---:|---:|---:
Seat 0 | .6318 | .7891 | +15.72
Seat 1 | .6152 | .7700 | +15.48
HP 25–45 | .6461 | .8094 | +16.33
HP 50–70 | .6172 | .7586 | +14.14
HP 75–100 | .6100 | .7721 | +16.21
Denial | .7168 | .8730 | +15.63
Giant siege | .5527 | .7285 | +17.58
Archer fortress | .6367 | .7441 | +10.74
Multi-barracks tempo | .6895 | .8496 | +16.02
Synchronized Knights | .6133 | .7344 | +12.11
Economy | .7090 | .8145 | +10.55
Adaptive | .5703 | .7207 | +15.04
Direct vs 42109365 | .5000 | .7715 | +27.15

Gold production and survival | 42109365 | Candidate
---|---:|---:
Mean mined | 1072.97 | 1203.81
Mean batches accepted / completed | 13.83 / 13.60 | 15.07 / 14.99
Mean Knight / Giant purchases | 13.47 / .36 | 14.85 / .21
Mean longest purchase drought | 37.79 | 34.73
First collapses / recovered within 30 / censored | 652 / 341 / 118 | 568 / 335 / 112
Mean Knight contacts / immediate payout denied | 26.61 / 5.88 | 25.41 / 5.61
Both alive at limit / mean HP margin | 1497 / +4.31 | 1592 / +8.96
Limit losses by 1–3 HP | 134 | 112

Survival and HP conversion improved even with fewer Knight contacts.
Recovery among uncensored collapses improved from 341/534 to 335/456.
On Denial specifically, gold rose 950→1070, purchases 12.37→13.50
and late deaths fell 8→3. First collapses increased 81→87, recoveries
39→47 and censored windows 11→17. Under pinned rules Denial was the
smallest score gain (+6.45 points), with late deaths rising 9→11 in
that subgroup. Aggregate pinned deaths declined in both windows.
Production totals depend on game duration.

## Verification

Zero command warnings or faults across both profiles and all policies.
O2 and ASan+UBSan each passed the strategy check twice internally, 17
cases, the training sequence and 10,000 probes at seed 995. All 19
output digests matched, including probe SHA-256
`ccd6715c4e1d8e21416e9ea05d78997ff493c7b0e13309fd11104bc027a989fd`.
The CLI's report directory alone was redirected into the experiment.
No compiler warnings. Later-turn p99 **0.2042 ms**, maximum **1.7241 ms**
over 66,170 replies including pipe I/O. First-turn maximum 2.0231 ms
over 194 starts. Timing includes duplicate development Siege traces for
both seats and duplicate synthetic probes. The arena also matched each
control executable on eight development matches. Timing is machine-specific.

From the repository root, these checks leave the reserved split alone.
The optional replay commands use R pointing at the offline evidence.

```sh
D=products/code_royale/experiments/cr007
python3 -B "$D/build.py"
PYTHONPATH=. python3 -B "$D/latency.py"
python3 -B "$D/checks.py"
python3 -B "$D/validate.py" "$R"
python3 -B "$D/hypotheses.py" "$R"
python3 -m unittest products.code_royale.tests.test_cr007 -v
sha256sum -c "$D/controls.sha256"
(cd "$D" && sha256sum -c preregistered.sha256 freeze.sha256 results.sha256)
python3 -m factory.publish hygiene
```

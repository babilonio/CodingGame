# CR-009 preregistration

Offline decision against 42109365 only. No baseline edits. Hypothesis:
improve the release's immediate Knight evasion and protect income during
waves without rewriting the opening, siege, training or endgame. Test a
small factorial on development, preferring simple changes with high win
retention, survival and late pressure. No candidate tuning on recordings.

[splits.py](splits.py), RNG 900995, excludes CR-005 through 008 benchmark
seeds and staged replay seeds. For each of 16 HP values 25..100 by five,
sample 3 dev and 10 reserved layouts without replacement. Both seats ×
five equally weighted [opponents](diagnosis.md) per layout. Dev 480 games
per policy. Freeze standalone source, analysis and harness in Git before
one reserved run of both policies × 1600 games × two physics profiles.
No adjustments after opening. Primary Gold 250/25/one birth sweep.
Sensitivity 250/25/converged. All scores win/draw/loss 1/.5/0.

## ADVANCE only if all pass

* Gold mean paired gain ≥5 pp, lower end of two-sided 95% percentile
  interval >0. Resample 160 entire layout means with replacement 10000
  times via random.Random(900996). Sorted indices 249 and 9749. Report
  each marginal seat, HP band (25–45, 50–70, 75–100), opponent and
  pooled non-Boss. None below −2 pp. Empress score ≥.50 and gain ≥3 pp.
  Positive overall gain on converged, Empress gain ≥0 there.
* Retain ≥80% of baseline full wins as wins overall and against Empress.
  Zero-HP deaths T1–100 and later each ≤ baseline, mean own HP no lower,
  mean enemy HP at most 1 higher.
* Mean completed batches, Knight purchases and mined gold each ≥95% of
  baseline, Knight contacts ≥95%. On paired games **both** reaching T181,
  T181+ Knight purchases per exposed turn ≥95% of baseline overall and
  ≥90% separately against Empress and on baseline wins. Sum purchases /
  sum (turns − 180) separately per policy on each common set. Require
  nonempty sets and positive reference rates. Report raw totals too.
* Zero warnings and faults on both profiles for both sides. C++17 with
  strict warnings, mechanics and regression tests pass. O2 and ASan+UBSan
  strategy checks match including 10000 probes seed 995. Interactive dev
  later p99 <10 ms and max <20 ms, first max <1000 ms. Staged hygiene
  clean. HOLD on any failure. ADVANCE means eligible for independent
  review only. Layout intervals omit panel and physics uncertainty.

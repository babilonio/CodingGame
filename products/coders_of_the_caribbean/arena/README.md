# COTC-001 review and continuation

## Independent review first

The local checkout contains a frozen candidate, a private incumbent source readback, archived battles, an exclusion ledger and a paired plan. From the repository root, reproduce the development evidence without playing new games.

```sh
p=coders_of_the_caribbean
r=runs/$p
j=$(cat "$r/job_id")
python3 -m factory.job status "$j"
python3 -m products.$p.experiments.cotc001.audit
python3 -m products.$p.arena.latency
python3 -m factory.job --actor astra-implementation run-plan "$j" "$r/COTC-001.plan.json" --baseline "$r/previous.cpp" --dry-run
```

Keep job status and replay files private. The audit uses the original plan before report paths are appended. It checks hashes, replays all archived games, verifies the seed ledger and matrices, recomputes paired statistics and tests the zero-gain and fault controls. A second person or agent must inspect the referee bridge, candidate search and fallback, calibration, exclusions, qualification rules and engine timings. Record that assessment on the ticket before spending qualification. An independent final job approval comes only after all required gates pass.

### Referee and evidence

The upstream repository contains a single Java file and omits the original host. [Bridge.java](Bridge.java) supplies the host lifecycle, resets entity IDs between games and handles the timeout callback. [referee.py](referee.py) checks both the revision and the Java source digest, removes override annotations and joins the sources in a temporary build directory. Match rules stay in the pinned upstream code. To restore only the checkout on another machine, use Java 17 with the compiler module and run the following in a fresh run directory.

```sh
git clone https://github.com/CodinGame/coders-of-the-caribbean.git runs/coders_of_the_caribbean/referee
git -C runs/coders_of_the_caribbean/referee checkout --detach 0478489c0a3a18163b87a773d53902847bd98a81
```

[Parity](parity.py) compared all 153 archived Silver outcomes, including one timeout, over 8,029 turns. The prior bot logged enough information to verify all 13,614 friendly ship centers, headings, speeds and rum values before acting. The traces do not expose every hidden mine or enemy state.

[Calibration](matches.py) played all pairings on 18 balanced layouts in both seats. The minimum win rate against the incumbent was 20%. Battery won 31/36, convoy 33/36 and pursuit 9/36. Battery and convoy both use projected fire. Convoy prioritizes assignment and braking, while pursuit closes on weak enemies and fires at current positions. Review their independence and the panel's limited ability to distinguish strong candidates.

The 48-bit Java seed ledger retires 153 historical, 18 calibration and three sets of 18 development layouts. The first run preceded the final fallback and formatting changes. The second preceded the latency module, which changed the manifest's file set. All three are retired. The reproducible third development run scored 108 wins against 24 incumbent wins in 108 pairs. The gain was +0.778 points per game with a 95% layout bootstrap interval of +0.713 to +0.843. This result cannot establish league strength.

### Qualification and release

1. After independent review, run `python3 -m products.coders_of_the_caribbean.arena.qualify 01 --sealed` exactly once. It spends 96 fresh layouts before play, 32 per fleet size, across three families and both seats. The resulting 576 pairs cost 1,152 offline games. Any interruption retires the split.
2. Review [the complete predicates](qualify.py) and private report. Require positive lower bounds overall and with each family omitted, positive gains per seat, family and stratum, and zero faults or warnings for both sides. Use 2,000 whole-layout resamples with random seed 43. The horizon counts participation in the first 30 turns. Short games stay in the primary estimate. The bridge has no separate warning channel. Invalid orders or process failures abort collection. The incumbent may emit ignored, out-of-map shots.
3. Bind the actual verdict and report through `factory.job record-gate` with gate ID `matrix` and the [frozen configuration digest](../experiments/cotc001/gates.json). Never substitute development results. Stop on any non-PASS or change to inputs. The sealed report is under `runs/coders_of_the_caribbean/qualification-01/report.json`.
4. After evidence review, verify the authenticated account, Silver fingerprint, quota, incumbent ID and readback. The private plan selects eight distinct opponents from recent ranked games, four games per seat, covering all fleet sizes. Its original SHA-256 and cohort SHA-256 are in [evidence.json](../experiments/cotc001/evidence.json). Require all eight pairs, no attributable faults and a mean gain of at least 0.125. Use the factory job's `run_paired_plan` with `CodinGameConnector` and `ResourceScheduler` for serialized execution. Check pending operations first. Respect the shortest quota window and reconcile ambiguous requests before resuming.
5. The independent reviewer records the final verdict with `factory.job review`. Only after approval, use the job's authorized release with the connector and scheduler, first in dry-run mode. Check live prerequisites again, submit once and verify byte-for-byte readback. Reconcile any timeout before further mutation. Publish only sanitized aggregates and record usage and the verified submission in the campaign. Observe promotions as described in the [product guide](../README.md).

# MPR-001 qualification review

**Historical prequalification snapshot.** See the [release checkpoint](../../README.md#ranked-submission-42157394) for the later submission and partial screen. Job `job-1798672426392464451-cdebb55e` expires 31 December 2026 at 23:13:46 UTC. The [candidate](candidate.cpp), [gates](gates.json), [evidence](evidence.json) and private Gold plan are frozen. No sealed split, live game or submission has been spent. Campaign release authority remains off.

## Read-only checks at freeze time

Use this checkout with its private artifacts. These commands do not call the live API, generate seeds or spend a split. The product audit reconstructs build manifests, checks the exclusion ledger, verifies both CSV sidecars and all matrix keys, recomputes 33 gates and negative controls and compares the aggregates with the published evidence. It expects the prequalification ledger.

```sh
j=job-1798672426392464451-cdebb55e
m=products.mad_pod_racing.experiments.mpr001
python3 -B -m factory.audit "$j"
python3 -B -m "$m.audit"
python3 -B -m "$m.silver"
python3 -B -m unittest discover -s products/mad_pod_racing/tests -v
python3 -B -m factory.job --actor astra-implementation run-plan "$j" runs/mad_pod_racing/MPR-001.plan.json --baseline products/mad_pod_racing/bot.cpp --dry-run
python3 -B -m factory.publish hygiene
```

To repeat offline measurements, run `python3 -m "$m.parity"` and `python3 -m "$m.latency"`. These can rebuild local binaries. The strict build is 12,225 source bytes. Strategy passed 5,000 turns and ASan/UBSan passed 1,000. The eight full races and four dense sessions measured 5.60 ms first-turn maximum, 3.50 ms later p99 and 9.71 ms later maximum.

## Physics evidence and unresolved question

**Live multi-turn Gold replay parity is pending.** Submission 8428179 fails on Gold initialization. All 200 sampled histories stopped at the first action pair, including 198 with both scores zero. The local C++ kernel matched the Python referee for 15,366 transitions and 1,299 collisions. The independent [public one-pod fixture](https://github.com/Pduhard/mad-pod-racing-referee-cpp/blob/fd5d88f80865df795fbe81e1f4bf6ea63fa7598a/validate/fixture_870433349.txt) matched both racers' positions, velocities and headings over 140 turns. Its raw data stays in the ignored checkout. Neither comparison establishes four-pod spawn order, shared BOOST, simultaneous finishes or server scoring in Gold.

Kimi should decide whether to require a separately authorized two-game diagnostic probe before qualification. The 24-game job budget is fully allocated to the screen. A probe needs its own budget and review. For a diagnostic source only, prepend `#define TRACE_INPUT` to the candidate to record observed pod rows on stderr. Run `python3 -B -m "$m.replay_parity" PRIVATE_REPORT.json` against saved test-game JSON. The checker compares all four observed states before each action pair, the finish turn and the winner. It rejects missing states. Ordinary API logs can omit input, and the frozen candidate emits no debug trace. Action-only screen logs can check outcomes but cannot establish full parity. Preserve the frozen source and plan.

## Search and evaluation

The eight-turn planner shifts its previous joint plan, keeps six elites and tries up to 240 proposals against pursuit and interception models. A 42 ms cutoff limits search, with a legal policy available first. It reassigns roles by progress and projected velocity and considers dual racing, pre-turns, BOOST and collision shields. Enemy heading, cooldowns and available boost are estimates. BOOST timing is searched heuristically and has no optimality guarantee.

Development used 20 layouts, both seats and all three [families](../../arena/README.md). The candidate won 119 of 120 races versus 16 for the baseline. Both sides recorded zero faults and warnings. The panel separates baseline strategies well but is nearly saturated against this candidate. Local success does not predict promotion. See the [aggregate breakdown](evidence.json) for each family, omitted family, seat, checkpoint count and their intersections.

The reserved qualification design has 48 unseen layouts, 12 per count, and 288 matched pairs. The coordinator generates the fresh split only after independent clearance. Score every scheduled game with equal family weight and 4,000 whole-layout bootstrap draws. Require strictly positive overall and leave-one-family-out lower bounds, gains above zero by family, seat and stratum, no negative family-by-stratum gain and zero warnings or faults. Stop on failure or incomplete evidence. Retire the entire split on any attempt.

The private match plan compares the Gold port with MPR-001 on 12 distinct explicit maps, four against boss 471666 and eight against the top Gold ranks. Match targets use seat zero and synthetic pair keys. The live gate requires all 12 pairs, gain at least 0.125 and no candidate fault. The SHA-256 is pinned in the paired gate. Use a separate work copy for any later authorized execution. Keep independent release review separate from this qualification decision.

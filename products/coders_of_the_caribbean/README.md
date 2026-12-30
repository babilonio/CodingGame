# Coders of the Caribbean

The [puzzle](https://www.codingame.com/multiplayer/bot-programming/coders-of-the-caribbean) was already in Silver when onboarding began on 30 December 2026. The [existing release](history/attribution.json) is submission 17169922, settled at 100%, Silver 1111/1417, rated 12.43 against a 30.19 boss. Its 153 battles since promotion on 27 November were 80 wins, 72 losses and one draw.

**COTC-001 cleared independent adversarial pre-qualification review (Kimi 3.1 Pro: APPROVE_SEALED_SPLIT; 0 CRITICAL / 0 HIGH findings).** [Candidate](experiments/cotc001/candidate.cpp) · [Evidence](experiments/cotc001/evidence.json) · [Required gates](experiments/cotc001/gates.json) · [Review instructions](arena/README.md). Executing sealed qualification and the 8-pair Silver live screen before independent final release review.

## Run locally

From the repository root, use the standard Phase 2 checks. These need Python and a C++17 compiler. The [online judge's referee](https://github.com/CodinGame/coders-of-the-caribbean) and Java 17 are needed only for the local match and replay tools.

```sh
make PRODUCT=coders_of_the_caribbean phase2
python3 -m products.coders_of_the_caribbean case fleet
python3 -m products.coders_of_the_caribbean probe 5
python3 -m products.coders_of_the_caribbean.arena.latency
```

[bot.cpp](bot.cpp) and [reference.py](reference.py) are the nearest-barrel port pair. Each reads a complete turn and emits one order per surviving friendly ship in input order. The protected sequence exercises three, two and one ship. [contracts.py](contracts.py) checks count, geometry, syntax, speed and cannon range. Historical logs allow ignored out-of-bounds shots from the old submission. The current offline checks reject those shots.

The experimental bot searches six turns ahead with a beam of 40 distinct poses per ship. It reserves friendly hulls and nearby rum, remembers mines beyond visibility, projects enemy motion and cannon impacts, and considers firing when coasting. It approximates collisions using occupancy penalties. It does not model every simultaneous movement or enemy decision and does not lay mines. The independent Java referee determines match outcomes.

## Campaign

[The objective](objective.json) requires settled Legend. The local campaign is `cotc-legend-01`, with one of 12 metered attempts reserved (0 committed), zero external evaluations and zero releases. The ticket planner created [COTC-001](tickets.json) and the queue records [review status](history/tickets.json). The job is `job-1798644440114246215-b269a167`, owned by `astra-implementation`, with a single 24-hour attempt ending 31 December 2026 at 15:27:20 UTC, 16 test games and one submission. If the job expires, start a new bounded attempt through the factory and rebind evidence before spending anything.

Keep the prior source, logs, seeds, matrix CSVs and live plan private under the ignored product run directory. The factory stores context-keyed observations in one telemetry database. On promotion, read the live rules and league history again. Bound each slice by its actual UTC entry and exit times, use the matching rules fingerprint, and verify the current submission before ingesting. Use explicit battle IDs for an older context when the live fingerprint has changed. Check for 100% settlement and completed Legend battles on the verified submission before reporting success.

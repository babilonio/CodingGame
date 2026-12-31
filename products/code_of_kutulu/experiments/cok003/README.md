# COK-003 · Full-rules Code of Kutulu

**Review status: APPROVED for Bronze release by Gemini Neon (`gemini-4-neon-review`) at `7c88b9f0fb59738713e26271f654b240380c694c` (`release_ready: true`).** Sealed `qualification-03` (`46/46` gates, `0` warnings/faults) and the 12-pair / 24-game Bronze live screen (`10-0-2` vs `3-0-9`, `mean_gain: +0.583333`, `0` faults) both passed. Submission `42165847` remains the incumbent at settled Bronze `2/680` until release. Campaign `cok-legend-01` authorizes neither release nor rollback.

Ticket `COK-003` and job `job-1798752875133375833-b9c60dc1` belong to `astra-implementation` on base `42223230139304153e1584320bb744fce2d2dc9d`. The limits are 24 games, one submission, four attempts and 86,400 seconds. Six offline gates (`strategy`, `sanitizer`, `latency`, `bronze-parity`, `development-03`, `qualification`) and the Bronze `live-paired` screen passed. Commit `70bb2baf782a23f164d82c44ff7691e32c85e02e` resolved the cross-product `events.seq` seeding collision, restoring green `make PRODUCT=code_of_kutulu phase2`.

## What cost the incumbent games

The 80 Bronze results were 25 wins, 4 draws and 51 losses. Across the losses, 28 deaths came directly from slashers, 7 from wanderers and 16 from passive decay. Slashers landed 231 hits, including hits on 30 final turns. The first-ranked opponents took 88 slasher hits. The incumbent took 98 wanderer hits. These counts cover each player's entire life, so exposure differs.

* The incumbent cast no skills. First-ranked opponents cast 59 PLANs across 32 losses. Nominal PLAN recovery including other players' casts was 588 for the incumbent versus 1,734 for the winners, before the 250 cap.
* Winners cast 71 LIGHTs in 29 losses. Removing all light for just the current tick with positions and random draws fixed changed zero immediate wanderer hits on either side. Diversions can affect later turns. These logs cannot establish how many outcomes a different policy would have reversed.
* The incumbent was stunned for 18 turns in nine losses and took six hits while stunned. YELL can prevent a move or a new cast. Existing effects and occupied shelters keep healing through a stun.
* Of 36 losses on shelter maps, winners drew more shelter healing in four. Nominal totals were 35 versus 80. Shelter denial alone explains little of the observed gap.
* All 80 Bronze headers differed from the Wood 3 defaults. Lonely loss differed in 65, grouped loss in 53, spawn delay in 62 and lifetime in 73. The ten map sizes and counts are 13x13 (4), 15x13 (8), 15x15 (13), 17x17 (8), 19x19 (14), 20x16 (6), 20x18 (6), 20x20 (11), 21x20 (6), 22x18 (4).

Wood 1 used the same mechanics with a smaller pool. It yielded 43 wins, 3 draws and 10 losses. Six losses ended in a lethal slasher hit. Headers differed from defaults in 55/56 games.

## Replay evidence and limits

The archive stores commands, summaries, tooltips and results. The [public referee](https://github.com/JohnnyGuye/code-of-kutulu/tree/6b9b7c8b21e8c9c4ff5af53f12999a648b4c6253) reconstructs the missing inputs. The Java shim replaces the viewer and game manager, omitting an unused reference to an unpublished maze. The local checkout under `build/cok003/upstream` and private logs are needed for reproduction. Java 17 and a C++17 compiler suffice.

* All 80 Bronze and 56 Wood 1 battles matched. The comparison covers headers, maps, starts, entity multisets after all 8,188 turns (101,707 rows), summaries, deaths, timeout frames, scores and ranks. Replaying the incumbent on reconstructed inputs reproduced all 7,836 of its commands.
* Entity parity is against the independent Java reconstruction. The archive has no direct per-turn entity trace. The simulator consumes seeded Java draws for minion creation and target shuffles. Weighted paths use stable distance buckets with turn-rotated neighbor order. No observed next positions or tie overrides enter the simulation.
* The online bot lacks the seed and future moves. It estimates tied targets deterministically and learns movement patterns per opponent. Its seven-ply beam keeps up to 18 branches, prices remaining skills, projects YELLs, shelter depletion and refills, and tracks slasher target memory. It returns the last completed depth at a 12 ms guard, with WAIT as the initial fallback. Noncanonical explorer IDs use a movement-only fallback.

## Matched development results

Each comparison uses the same seed, seat and three rivals. Fields use either three frozen COK-002 binaries or three instances of one full-rules policy. The latter are one-step policies with different priorities for camping, traps, endurance, kiting and pursuit. They provide no direct evidence of a particular online league. All 16 maps occur twice in development with seeded headers. Bootstrap intervals use 4,000 resamples of whole seed blocks, retaining all seats and fields together. Scores give half credit to a shared first place.

| Matched group | COK-002 | COK-003 | Gain | 95% interval |
|---|---:|---:|---:|---:|
| Calibration | 10.42% | 75.78% | 65.36% | 55.21% to 73.44% |
| Development | 9.24% | 72.33% | 63.09% | 57.62% to 68.36% |
| Seat 0 | 9.64% | 75.52% | 65.89% | 57.81% to 73.70% |
| Seat 1 | 8.33% | 70.83% | 62.50% | 54.17% to 70.31% |
| Seat 2 | 10.68% | 68.49% | 57.81% | 50.52% to 65.10% |
| Seat 3 | 8.33% | 74.48% | 66.15% | 58.07% to 73.96% |
| incumbent | 32.03% | 86.72% | 54.69% | 46.09% to 62.11% |
| camper | 6.64% | 66.80% | 60.16% | 50.39% to 69.92% |
| trapper | 3.12% | 66.80% | 63.67% | 53.91% to 73.05% |
| endurance | 3.91% | 68.75% | 64.84% | 55.47% to 74.22% |
| kiter | 4.30% | 70.70% | 66.41% | 56.25% to 76.56% |
| rusher | 5.47% | 74.22% | 68.75% | 58.59% to 78.12% |
| shelter | 9.75% | 76.42% | 66.67% | 60.80% to 72.25% |
| bare | 8.12% | 63.33% | 55.21% | 44.58% to 65.62% |

Development passed 46/46 checks with zero warnings and faults. The candidate finished 540/31/197 versus 34/74/660 in wins/draws/losses. The smallest leave-one-family-out lower bound was 56.25%. The panel registered only calibration and development, excluding 338 historical seeds under Java's 48-bit identity. Qualification reserves 48 fresh seeds, all four seats and six fields.

Factory verification passed 5,000 strategy turns and 1,000 ASan/UBSan turns. The legacy synthetic sessions use noncanonical IDs. A separate 1,334-turn sanitizer run exercised all five actions on reconstructed and stress inputs. In 140 sessions and 8,028 decisions, turn-zero maximum was 12.08 ms, later p99 3.57 ms and later maximum 7.92 ms. With the development matrix running concurrently, startup peaked at 35.41 ms against its 1,000 ms allowance.

**Repository check is GREEN since `70bb2baf782a23f164d82c44ff7691e32c85e02e`.** Commit `70bb2baf` deterministically remaps colliding cross-product archived `events.seq` values during fresh DB seeding in `factory/tickets.py` while keeping both historical `history/tickets.json` archives intact. `make PRODUCT=code_of_kutulu phase2`, all 44 product tests, all five `cok003.test_offline` tests, port and strategy checks, strict comparison and four mutation checks pass. The former own-PLAN rejection test now exercises full-rules acceptance. COK-002's historical rebind matches the adapter at the base commit. Its pre-qualification audit pins that revision and will detect the newer adapter as drift.

## Sealed qualification-03 results (PASS — spent once)

Source: `runs/code_of_kutulu/cok003/qualification-03/report.json` (SHA-256 `edba162cce1cbff1bed2bfcbb9e8388651fd2075d1ff2dff3ed558a1e7e6d204`, manifest SHA-256 `5736566f479cff4c3a0c8cb93a0caf94a6f07d13735cddb268f520cb7ef81bca`), approved by `gemini-4-neon-review` (attestation SHA-256 `1917f64bcee36b1377ffdef325c066e96014ca5277b594948e532287d36627c5`). 48 fresh layouts, 1,152 matched pairs, `46/46` gates **PASS**, `0` warnings and `0` faults across all roles. Candidate finished `841/42/269` versus incumbent `79/134/939` (`65/79` retained, `699/939` converted). Slasher hits dropped `3,269` → `998`, shelter healing rose `1,650` → `18,170`, and active casts totaled `2,338` PLAN, `1,618` LIGHT and `1,492` YELL.

| Matched group | COK-002 | COK-003 | Gain | 95% interval |
|---|---:|---:|---:|---:|
| Overall | 12.67% | 74.83% | +62.15% | 57.81% to 66.23% |
| Seat 0 | 12.50% | 75.87% | +63.37% | 57.12% to 69.27% |
| Seat 1 | 13.19% | 76.39% | +63.19% | 57.12% to 68.75% |
| Seat 2 | 8.33% | 72.74% | +64.41% | 58.68% to 69.79% |
| Seat 3 | 16.67% | 74.31% | +57.64% | 49.31% to 65.28% |
| camper | 10.42% | 73.44% | +63.02% | 55.47% to 70.31% |
| endurance | 5.99% | 67.19% | +61.20% | 53.39% to 68.75% |
| incumbent | 33.85% | 86.20% | +52.34% | 46.61% to 57.81% |
| kiter | 4.43% | 67.71% | +63.28% | 56.25% to 70.57% |
| rusher | 10.68% | 76.56% | +65.89% | 57.81% to 73.70% |
| trapper | 10.68% | 77.86% | +67.19% | 59.11% to 74.74% |
| bare | 12.22% | 65.56% | +53.33% | 44.86% to 60.56% |
| shelter | 12.88% | 79.04% | +66.16% | 61.87% to 70.39% |

Leave-family-out gains and 95% lower bounds: `-camper` `61.98%` / `57.71%`; `-endurance` `62.34%` / `58.07%`; `-incumbent` `64.11%` / `59.17%`; `-kiter` `61.93%` / `57.34%`; `-rusher` `61.41%` / `56.98%`; `-trapper` `61.15%` / `56.82%`.

## Bronze live paired screen (PASS — 24 games used)

Executed via `--work-plan runs/code_of_kutulu/COK-003.work.plan.json` (leaving frozen `runs/code_of_kutulu/COK-003.plan.json` untouched at `806d440db517a95633757020f10f51b67fb1a55217a93cc512700f6bf45eb0b8`):

* Report: `runs/code_of_kutulu/paired-20261231T220725.422859Z.json` (SHA-256 `073804eb8151730c52933d0e9b1c696cf97221b3c9d66edc7e31221150fdf9e1`), manifest SHA-256 `c6aae130652278942a57a3b85cb9e5a9e71bc2e657996326abdcf35e7a841474`, cohort SHA-256 `16dcab173c5770c57d59b04c6f656258075cdc30963f17a2d36fd73a3cb56740`.
* Result (from published `COK-003.paired-summary.json`): verdict **`PASS`**, `complete: 12`, `games_used: 24`, candidate **`10-0-2`** (`0` faults) vs incumbent **`3-0-9`** (`0` faults), `improved: 8`, `unchanged: 3`, `worsened: 1`, **`mean_gain: 0.5833333333333334`** (threshold `min_gain: 0.125`, `min_pairs: 12`).
* Boss `1957340` (`6` pairs): candidate **`5-0-1`** vs incumbent **`0-0-6`**, `mean_gain: 0.833333`.
* Non-Boss (`6` pairs): candidate **`5-0-1`** vs incumbent **`3-0-3`**, `mean_gain: 0.333333`.

## Frozen and published artifacts

| Artifact | SHA-256 |
|---|---|
| Candidate source | `8062cfbd219ef37d235b805c4ff4a3f2c3349c12b204cd51e7a434bab323381b` |
| Candidate binary | `75a939d3c26f66dc88a45d5f91d561b6dee163b1ed610179d9d23c1cdcf758bf` |
| Incumbent source | `0d8db800a54a65ad9029023211167262dfe2470dca2a3656efb53c605f413074` |
| Gate file | `12ee1d65ac0cb1d28720fad5474edcc4062fdb656dd4f8a7d4f7db631099745e` |
| Gate manifest | `1dda1de0d41c982cc95880a472325a6901398330b93492efeb7bbcfe35fb2dd4` |
| Replay parity | `e4403cb0a49aee05dfd542a9e5db24fa091873be4776d28fd267531b7b18ad61` |
| Development | `ef02cea69c2105468d527fe562bc3c62abb39b4fb1b3c07fde49d42fe4920099` |
| Latency | `5b4989658b9826b303a2832da45fc31cdb8b60ab412589943614e4d4be792823` |
| Plan | `806d440db517a95633757020f10f51b67fb1a55217a93cc512700f6bf45eb0b8` |
| Cohort | `16dcab173c5770c57d59b04c6f656258075cdc30963f17a2d36fd73a3cb56740` |
| Packet pins | `22fc41bde9b557c3119f3345857a080fee8d8e8850946237c423e8e9655a475a` |
| Qualification report | `edba162cce1cbff1bed2bfcbb9e8388651fd2075d1ff2dff3ed558a1e7e6d204` |
| Live paired report | `073804eb8151730c52933d0e9b1c696cf97221b3c9d66edc7e31221150fdf9e1` |
| Published paired summary | `a00c12fc7dca1fd4b2569e64032df8ecde51592bd7786fc2bcaf63ada6f63ff7` |
| Published paired log | `5bc0dd78e4603fb58541712761a7dd592b66eb7db6cbecf4adf95b2fe96d4f8e` |
| Published plan copy | `56b84c384469a31c931a7a98c88623219de874df2d0598f76c76274e9d52af78` |
| Published gates | `330ce1696d8daa933866263dbe2142a5d2579dc541aaa04580fa3d1e0a78ce7c` |
| Tickets catalog | `5bd47a2e59e9322728c68896e0634dc205c4e8578de45246a780a8d6a31ffb18` |
| Ticket history | `86376ed310aa33a75ab78fe0d0e3281606b5b66138619f6837d056dde9914963` |

Rules `Bronze:3afc7c32bb34967000dd2c330404fed1cd6790380ff50fb34d0eeae8dc2845c2`. The Bronze match plan uses 12 fresh seeds and seat zero. Boss 1957340 appears six times, twice per opponent position. The six most frequent non-boss Bronze opponents in the archive each appear five times. Frequency is a proxy for repeated upper-table matchups. Both boss and peer groups use three pairs per execution order.

## Read-only Gemini Neon final review checks

Note: `products.code_of_kutulu.experiments.cok003.audit` is the historical pre-qualification barrier checker (it expects `qualification-03` unspent and zero external operations).

```sh
python3 -B -m factory.audit --db runs/code_of_kutulu/tickets.sqlite3 job-1798752875133375833-b9c60dc1
python3 -B -m factory.job --db runs/code_of_kutulu/tickets.sqlite3 pending --product code_of_kutulu
make PRODUCT=code_of_kutulu phase2
python3 -B -m unittest -b products.code_of_kutulu.experiments.cok003.test_offline factory.tests.test_publish
python3 -B -m factory.publish hygiene
```

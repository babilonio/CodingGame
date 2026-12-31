# LOCM-001 · Wood 3

**Pending independent final release review by Kimi 3.1 Pro.** All 7 required gates in [gates.bootstrap.json](gates.bootstrap.json) are recorded `PASS` on zero-incumbent bootstrap release job `job-1798706309997978170-2e86b58a` (`release_ready: false` until Kimi records independent `review`). No submission or release approval has been executed.

Campaign `locm-legend-01`, ticket `LOCM-001`, implementer `astra-implementation`.
- **Superseded attempt-1 job**: `job-1798704121547176286-65cd8d79` — reconciled (`op-1798706050109251899-2d4ad035` completed with `reconciled_report_sha256: f678a22762efffce71f4966cec0e3d9a7f93ea6e024650bc6cbd985bf1d74082`) and cleanly stopped (`0` pending operations) because the Wood 3 `min_gain: 0.05` screen ceiling-saturated (zero live incumbent, baseline `5-0`, candidate `6-0` incl. opponent `6128327` DQ on `PICK 7` which triggered `Invalid battle action` in `arena/referee.py`).
- **Active bootstrap release job**: `job-1798706309997978170-2e86b58a` (`max_attempts=2`, `max_games=0`, `max_submits=1`, `lease_seconds=86400`).

| Frozen input / artifact | SHA-256 |
| --- | --- |
| [Candidate](candidate.cpp), 7181 bytes | `b42364357fd38933bdd1cd9fc0532a384f146df87cc9d52512e9c97e82c482a3` |
| `build/legends_of_code_magic/candidate` | `3c9d35cd768eff9fe1dca19c296f0091c163a5cc04b19afd8c5e8ca352a14d59` |
| [Baseline](../../bot.cpp) | `f1472c3f0f0651522cd91b5965fa8bcc2d7b73461eb46fdb373b161f3c42e89e` |
| Diagnostic source | `1581b5404bac85f57ad7fe15f312cac90e22bc17a82a735b3a8a7d5b9b3f6bd2` |
| Diagnostic targets | `8050382dda0f0e1eb834b046fb60952de7d8bfca46a92ccb60825696b94b1ce2` |
| Paired plan v2 | `150e47f84a36819fee114961589af2dcc4cdcb7900af0a7ac3a4b4747f814fa1` |
| Original paired plan, archived unplayed | `a886f32bce9b3b525f9ed2adb65e64441e967ee01b65d2201eaa468f787a9dc5` |
| Original [gates.json](gates.json) | `c13a08075fbefed02cd22174fa4272296a0a3cd83de1b528ef5bfdd66d1b3698` |
| Bootstrap [gates.bootstrap.json](gates.bootstrap.json) | `5de931cef4b809a74b39dbbe27362b21a1f53258af01fb76c9d479560270bdd5` |
| Published [LOCM-001.gates.json](../LOCM-001.gates.json) | `a6430caabc265dc529459beef603022075d1fffdb9ffae117f73ba9a23c9a253` |
| Private `qualification-01.json` | `e74f19daf2ef4dd48b0512c47b24e4807fc3d0a1f1e647c98d9fe2c2305d7846` |
| Sanitized [qualification.json](qualification.json) | `a28862d6e535fb4c2cc56fd3ba0cb391a0e655a602acbb0115a625f27d6176c2` |
| Private `live_bootstrap_report.json` | `4f10ec5472ded541639ec6b764679c29b55cb35316da9b6cc3d4775e86cf02f6` |
| Sanitized [live-bootstrap.json](live-bootstrap.json) | `d66761bedd4b0baf96a7250103c7de4063c5caa9d4d1a4405303bda4d2aabcea` |

## Search and offline verification

Draft scoring combines attack, survival thresholds, cost efficiency and shortages in the opening curve. Battle search takes immediate lethal, otherwise enumerates target assignments and chooses an affordable summon subset for the surviving board space. Wood 3 creatures cannot attack on arrival or trigger effects, so deferred summons preserve the legal outcomes. The turn simulator applies retaliation, deaths, face damage and rune breaks. The evaluation estimates the opponent's next attack and draw pressure. A fixed attack order, hand valuation and a 16384-node limit make the search approximate. The clock guard checks every 128 nodes at 25 ms and a legal PASS is available.

- `strategy`: `verify --count 5000` PASS on frozen candidate (`3c9d35cd…`).
- `sanitizer`: `verify --sanitize --sanitize-count 1000` PASS on `candidate_san` (`8e2e4bc4…`, `interactive-20261231T083839.179401Z.json`).
- `parity`: Java oracle matched 24,790 lines across 36 games (`oracle.json`).
- `latency` / [development.json](development.json): 576 pairs, 560 vs 206 wins (`+0.614583`, 95% CI `+0.576389` to `+0.652778`), turn-0 max `1.789 ms`, later p99 `0.055 ms`, max `0.095 ms`. Historical report pinned via [development-rebind.json](development-rebind.json).

## Sealed `qualification-01` — PASS

192 fresh layouts, 1,152 matched pairs (2,304 offline games). All predicates passed with zero warnings and zero faults on both sides (`turns`: baseline 85,921, candidate 84,204). Latency: turn-0 max `1.9705 ms`, later p99 `0.0584 ms`, later max `0.2189 ms`.

| Group | Pairs | Baseline W | Candidate W | Gain | 95% CI |
| --- | ---: | ---: | ---: | ---: | --- |
| Overall | 1152 | 443 | 1106 | +0.575521 | +0.548611 .. +0.601563 |
| Family: tempo | 384 | 121 | 381 | +0.677083 | +0.640625 .. +0.716146 |
| Family: control | 384 | 187 | 348 | +0.419271 | +0.367188 .. +0.466146 |
| Family: beam | 384 | 135 | 377 | +0.630208 | +0.593750 .. +0.664062 |
| Seat 0 | 576 | 237 | 566 | +0.571181 | +0.519097 .. +0.623264 |
| Seat 1 | 576 | 206 | 540 | +0.579861 | +0.527778 .. +0.630208 |
| Stratum: scarce | 576 | 236 | 562 | +0.565972 | +0.527778 .. +0.604167 |
| Stratum: rich | 576 | 207 | 544 | +0.585069 | +0.541667 .. +0.626736 |
| Cross: scarce_tempo | 192 | 65 | 191 | +0.656250 | +0.604167 .. +0.708333 |
| Cross: rich_tempo | 192 | 56 | 190 | +0.697917 | +0.640625 .. +0.750000 |
| Cross: scarce_control | 192 | 100 | 182 | +0.427083 | +0.359375 .. +0.494792 |
| Cross: rich_control | 192 | 87 | 166 | +0.411458 | +0.343750 .. +0.479167 |
| Cross: scarce_beam | 192 | 71 | 189 | +0.614583 | +0.562500 .. +0.666667 |
| Cross: rich_beam | 192 | 64 | 188 | +0.645833 | +0.588542 .. +0.703125 |
| Omit beam | 768 | 308 | 729 | +0.548177 | +0.516927 .. +0.578125 |
| Omit control | 768 | 256 | 758 | +0.653646 | +0.623698 .. +0.684896 |
| Omit tempo | 768 | 322 | 725 | +0.524740 | +0.490885 .. +0.554688 |

Retention: `439/443` (`99.10%`); conversion: `667/709` (`94.08%`). See generated [qualification.json](qualification.json).

## Live Wood 3 evidence & zero-incumbent bootstrap rationale

Both authorized diagnostic probes matched the Wood 3 rules fingerprint and verified production Java 8 `game_options` ordering (`seed\nshufflePlayer0Seed\ndraftChoicesSeed\nshufflePlayer1Seed` returned for request `draftChoicesSeed\nshufflePlayer0Seed\nseed\nshufflePlayer1Seed`; root cause: `seed` and `shufflePlayer0Seed` collide in Java 8 `Hashtable` bucket 9). Traced exchanges: `36` (11 battle plies, vs Boss `2064944`) and `35` (9 battle plies, vs rank 1 `6154482`), zero warnings/faults/unexpected stderr. Note: rank 1 passed all 34 exchanges in probe 2, so probe 1 supplies opponent combat coverage.

In the Wood 3 `LOCM-001.v2.plan.json` screen (pairs `3..7` complete plus `gid=8` candidate), every game confirmed `Wood 3`, exact server `expected_options`, and zero candidate faults:
- Local baseline `bot.cpp`: **`5-0`** (100% WR vs Boss `2064944` and ranks 1–4 `6154482`, `5378945`, `6394249`, `6234661`).
- Frozen candidate `candidate.cpp`: **`6-0`** (`5` clean wins + `1` opponent DQ win vs `6128327` in `957320848`, frame 69 `PICK 7`, `scores=[0.0, -1.0]`). Combined with the `2-0` diagnostic probes: **`8-0`** across all 6 top Wood 3 opponents with **`0` candidate faults**.

Because **zero live incumbent submission exists in Wood 3** and the local baseline itself sweeps Wood 3 `5-0`, a `min_gain: 0.05` live paired screen against Wood 3 opponents is ceiling-saturated at `0.00`. Frozen `candidate.cpp` beats `bot.cpp` by `+0.575521` across 1,152 sealed pairs and is `8-0` live with zero faults. Tracked follow-up **`LOCM-002`** will handle opponent disqualification (`scores=[0.0, -1.0]`) cleanly in `arena/replay_parity.py` and `adapter.py` before Wood 2.

## Read-only checks for Kimi 3.1 Pro

```sh
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798706309997978170-2e86b58a
python3 -B -c 'from products.legends_of_code_magic.arena import panel; panel.audit("development-01"); panel.audit("qualification-01")'
python3 -B -m products.legends_of_code_magic.arena.replay_parity runs/legends_of_code_magic/diagnostic_probe/probe_boss.json runs/legends_of_code_magic/diagnostic_probe/probe_top_wood3.json
python3 -B -m factory.job --db runs/legends_of_code_magic/tickets.sqlite3 pending --product legends_of_code_magic
make PRODUCT=legends_of_code_magic phase2
python3 -B -m factory.publish hygiene
```

Only after an independent affirmative `APPROVE_RELEASE` verdict, record approval on `job-1798706309997978170-2e86b58a` as `kimi-3.1-pro-review`. Do not run `release`, live games, or submissions during review.

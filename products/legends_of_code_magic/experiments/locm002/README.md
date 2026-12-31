# LOCM-002 · Final release review handoff

All seven required gates in [gates.json](gates.json) are `PASS` on job `job-1798707250331648870-788a1ff9` in campaign `locm-legend-01` (implementer `astra-implementation`, `release_ready: false` pending Kimi 3.1 Pro's independent final **`APPROVE_RELEASE`** review). No submission or release approval has been executed.

| Artifact | SHA-256 |
| --- | --- |
| [Candidate](candidate.cpp), 13,622 bytes | `ef153ea0e57174b621f4975f3cb9bb76a8521397d15f8924592905120092512b` |
| `build/legends_of_code_magic/locm002/candidate` | `c59355c9dd6568d94e7d196ea3b4d20fbc7e6b927b2ef2298aa0a12d0caaba0a` |
| Incumbent `42161193` (`runs/legends_of_code_magic/releases/42161193.cpp`) | `b42364357fd38933bdd1cd9fc0532a384f146df87cc9d52512e9c97e82c482a3` |
| Frozen [gates.json](gates.json) | `5b601c858604274c58d37cfe0b5f23695773a1532ac27362852bdf20c97c45de` |
| Published [LOCM-002.gates.json](../LOCM-002.gates.json) | `54d0428d9bf396599ee9cba78b508aac69f3799994363151e60a240b4f44053c` |
| Private `qualification-02.json` | `4441a718587ba6a489f245cf233620213e45605b3573d0f71c8b8ef0ba372d79` |
| Sanitized [qualification.json](qualification.json) | `5aedf108cf34f3e701b0db044abb616e2fb556f495a25ba3cc4e4c62ba5ce096` |
| Frozen live plan `LOCM-002.plan.json` | `4fdbcbde2e44f5221bba5e7eb8789011296c3fa7f870e61973daabdee3037eb0` |
| Private `paired-20261231T091755.624274Z.json` | `7f91977c4ceec88b8a2603d486daf4c15ac136ae83a12d4f1ed59bfed2075cf5` |
| Published [LOCM-002.paired-summary.json](../LOCM-002.paired-summary.json) | `6b738ae5b21033ab42a32c9856e304b84104ab2153fc7065c655c099fed3cb8c` |

Active rules: `Wood 2:486c66af697f86825baef8ccedcf52c496373a9df39820af3fbee0e7648d600b`. Cohort SHA-256: `2ce8d75b73ecb4790894eb3b1ea23a2e1e02a8abbc194e13c68289324e6f42d3`.

## Sealed `qualification-02` — PASS

192 fresh Wood 2 layouts, 1,152 matched pairs (2,304 games). Zero candidate warnings and zero candidate faults (incumbent `42161193` recorded 13,358 soft skips into Guard / board cap). Retention: `331/344` (`96.22%`); conversion: `545/808` (`67.45%`). Latency: first max `2.0471 ms`, later p99 `0.5837 ms`, later max `2.2451 ms`. See generated [qualification.json](qualification.json).

| Group | Pairs | Incumbent W | Candidate W | Gain | 95% CI |
| --- | ---: | ---: | ---: | ---: | --- |
| Overall | 1152 | 344 | 876 | +0.461806 | +0.433160 .. +0.493056 |
| Family: rush | 384 | 280 | 364 | +0.218750 | +0.169271 .. +0.270833 |
| Family: control | 384 | 47 | 300 | +0.658854 | +0.609375 .. +0.710938 |
| Family: lookahead | 384 | 17 | 212 | +0.507812 | +0.458333 .. +0.559896 |
| Seat 0 | 576 | 196 | 471 | +0.477431 | +0.439236 .. +0.519097 |
| Seat 1 | 576 | 148 | 405 | +0.446181 | +0.404514 .. +0.486111 |
| Stratum: dense | 576 | 156 | 416 | +0.451389 | +0.407986 .. +0.494792 |
| Stratum: sparse | 576 | 188 | 460 | +0.472222 | +0.437500 .. +0.510417 |
| Omit control | 768 | 297 | 576 | +0.363281 | +0.330729 .. +0.398438 |
| Omit lookahead | 768 | 327 | 664 | +0.438802 | +0.404948 .. +0.475260 |
| Omit rush | 768 | 64 | 512 | +0.583333 | +0.545573 .. +0.622396 |

## Live 12-pair Wood 2 screen — PASS

Executed once via `factory.job run-plan --work-plan ... --connector codingame --scheduler --delay 6.5 --auto-pace`. Every replay passed strict byte-for-byte `verify_identity` against the frozen Java 8 `expected_options` order with zero mismatches, zero pauses, zero candidate faults, and zero warnings.

| Cohort | Pairs | Incumbent `42161193` W-D-L | Candidate `LOCM-002` W-D-L | Mean gain |
| --- | ---: | --- | --- | ---: |
| Overall | 12 | `6-0-6` | `12-0-0` | `+0.500` (min `+0.125`) |
| Seat 0 | 6 | `3-0-3` | `6-0-0` | `+0.500` |
| Seat 1 | 6 | `3-0-3` | `6-0-0` | `+0.500` |

`improved: 6`, `unchanged: 6`, `worsened: 0`, `games_used: 24/24`, `submissions: 0`. All 6 historical Wood 2 losses (including 3 vs Boss `2064953`) converted to wins and all 6 historical wins retained. This cohort intentionally oversamples historical losses (6W/6L) and is not an unbiased ladder win-rate estimate. See generated [LOCM-002.paired-summary.json](../LOCM-002.paired-summary.json).

## Offline foundation & prior evidence

- Wood 2 archive parity: 40/40 battles (`43,954` Java lines, zero divergences). Incumbent `42161193` had 2,121/2,495 attacks blocked by Guard.
- Full-rules Java oracle: 252 games, all 160 cards, all `B/C/D/G/L/W` abilities, Green/Red/Blue items (incl. Blue face), rune breaks and empty-deck draws (`224,732` lines, zero divergences).
- Strategy (`5,000` turns) and sanitizer (`1,000` turns) PASS.
- [Development results](development.json): Wood 2 `454/576` vs `189/576` (`+46.0 pp`), full rules `478/576` vs `82/576` (`+68.8 pp`), zero candidate warnings/faults, max latency `2.363 ms`.
- Historical `LOCM-001` panel audits pass strictly against `1a79d935172d7f63817b72dbc116d68317ed3a9a`.

## Read-only checks for Kimi 3.1 Pro

```sh
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798707250331648870-788a1ff9
python3 -B -c 'from products.legends_of_code_magic.experiments.locm002 import panel; panel.audit("development-02"); panel.audit("full-02"); panel.audit("qualification-02")'
python3 -B -m factory.job --db runs/legends_of_code_magic/tickets.sqlite3 pending --product legends_of_code_magic
make PRODUCT=legends_of_code_magic phase2
python3 -B -m factory.publish hygiene
```

Only after an independent affirmative `APPROVE_RELEASE` verdict, record approval on `job-1798707250331648870-788a1ff9` as `kimi-3.1-pro-review`. Do not run `release`, live games, or submissions during review.

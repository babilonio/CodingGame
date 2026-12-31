# LOCM-002 · Wood 2 → Bronze (Released `42161339`)

**Released and completed.** Kimi 3.1 Pro returned `APPROVE_RELEASE` and recorded independent approval on `job-1798707250331648870-788a1ff9` at commit `fc6a1e5bf2901d81e763e1c55bf009a7ecafbbbe`. Submission **`42161339`** passed exact byte-for-byte readback (`ef153ea0e57174b621f4975f3cb9bb76a8521397d15f8924592905120092512b`, replacing `42161193`), swept Wood 2 **`41W–0L–0D`** (`#1/546`), swept Wood 1 **`60W–0L–0D`** (`#1/145`), and settled Bronze **`#1/1,626`** at **`134W–6L–0D`** (`95.71%` WR, score `30.93` vs boss `24.16`, global `#993/3,517`, eligible for Silver promotion).

## Settled live outcomes (`42161339`)

| League | Rules fingerprint | Peak rank | Score / Boss | Battles | W-D-L | Seat 0 / Seat 1 | Mean attacks / summons / turns |
| --- | --- | --- | --- | ---: | --- | --- | --- |
| Wood 2 | `Wood 2:486c66af697f86825baef8ccedcf52c496373a9df39820af3fbee0e7648d600b` | `1 / 546` | `25.62 / 18.98` | 41 | `41-0-0` (`100.0%`) | `19-0` / `22-0` | `15.71 / 8.10 / 36.32` |
| Wood 1 | `Wood 1:163a3b1ca2cb79ef439f0d33ae4ffe29578f0ed16724d5f4e407f562b53a0846` | `1 / 145` | `24.57 / 14.16` | 60 | `60-0-0` (`100.0%`) | `33-0` / `27-0` | `14.23 / 7.05 / 36.73` |
| Bronze | `Bronze:1e6116d8d9c8f16d6fadbe2573a84d7aec8a089d462821490b3e58f55c8fb472` | `1 / 1626` | `30.93 / 24.16` | 140 | `134-0-6` (`95.71%`) | `65-5` / `69-1` | `18.38 / 10.80 / 39.32` |

Wood 2 delta vs `42161193`: **`+22.5 pp`** win rate (`77.5% → 100.0%`), **`-46.67`** attacks/game (`62.38 → 15.71`). Bronze loss IDs: `957335985`, `957336138`, `957336330`, `957336347`, `957336353`, `957336361` (5/6 in seat 0).

## Artifacts & lineage

Campaign `locm-legend-01`, ticket `LOCM-002`, job `job-1798707250331648870-788a1ff9` (`state: completed`, `stage: done`, `release_ready: true`), implementer `astra-implementation`, independent reviewer `kimi-3.1-pro-review`.

| Artifact | SHA-256 |
| --- | --- |
| [Candidate](candidate.cpp), 13,622 bytes | `ef153ea0e57174b621f4975f3cb9bb76a8521397d15f8924592905120092512b` |
| `build/legends_of_code_magic/locm002/candidate` | `c59355c9dd6568d94e7d196ea3b4d20fbc7e6b927b2ef2298aa0a12d0caaba0a` |
| Incumbent `42161193` | `b42364357fd38933bdd1cd9fc0532a384f146df87cc9d52512e9c97e82c482a3` |
| Frozen [gates.json](gates.json) | `5b601c858604274c58d37cfe0b5f23695773a1532ac27362852bdf20c97c45de` |
| Private `qualification-02.json` | `4441a718587ba6a489f245cf233620213e45605b3573d0f71c8b8ef0ba372d79` |
| Sanitized [qualification.json](qualification.json) | `5aedf108cf34f3e701b0db044abb616e2fb556f495a25ba3cc4e4c62ba5ce096` |
| Frozen live plan `LOCM-002.plan.json` | `4fdbcbde2e44f5221bba5e7eb8789011296c3fa7f870e61973daabdee3037eb0` |
| Private `paired-20261231T091755.624274Z.json` | `7f91977c4ceec88b8a2603d486daf4c15ac136ae83a12d4f1ed59bfed2075cf5` |
| Published [LOCM-002.paired-summary.json](../LOCM-002.paired-summary.json) | `6b738ae5b21033ab42a32c9856e304b84104ab2153fc7065c655c099fed3cb8c` |

## Sealed qualification & live screen summary

- **Sealed `qualification-02`**: 192 fresh Wood 2 layouts, 1,152 matched pairs, **`876/1,152`** vs **`344/1,152`** (`+0.461806`, 95% CI `+0.433160..+0.493056`, minimum subgroup lower bound `+0.169271`, zero candidate warnings/faults, max latency `2.2451 ms`). See [qualification.json](qualification.json).
- **Live 12-pair Wood 2 screen**: **`12-0-0`** vs **`6-0-6`** (**`+0.500`** mean gain vs `0.125` threshold, `6` improved, `6` unchanged, `0` worsened, Seat 0 `6-0` vs `3-3`, Seat 1 `6-0` vs `3-3`, zero candidate faults/warnings, zero `expected_options` mismatches). See [LOCM-002.paired-summary.json](../LOCM-002.paired-summary.json).
- **Foundation**: Wood 2 archive parity `40/40` (`43,954` Java lines, zero divergences); full-rules Java oracle `252` games / all `160` cards (`224,732` lines, zero divergences); strategy `5,000` and sanitizer `1,000` PASS; [development.json](development.json) Wood 2 `454/576` vs `189/576`, full rules `478/576` vs `82/576`.

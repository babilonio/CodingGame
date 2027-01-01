# Code of Kutulu

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/code-of-kutulu) · campaign `cok-legend-01` · [COK-001 review packet](experiments/cok001/README.md) · [COK-002 review packet](experiments/cok002/README.md) · [COK-003 review packet](experiments/cok003/README.md)

**Gold, settled #1 / 445 (`27.86` vs boss `26.32`, global `#167 / 2,481`) — `eligible_for_promotion: true` for Legend after `COK-003` (`42166104`).** Active campaign `cok-legend-01` targets **settled Legend** (`tier == Legend`, settled, at least one sample). `COK-003` (`42166104`, source `8062cfbd…`, Astra 6.3 / Gemini Neon `APPROVE_RELEASE`) jumped from `COK-002`'s **`25-4-51` (`31.25%`)** to **`75-0-5` (`93.75%`, `+62.50 pp` WR, `+10.63` rating pts, `0` faults)** in Bronze, cleared Silver at **`73-2-15` (`81.11%`, `0` faults)**, and topped Gold at **`52-6-42` (`52.00%`, `0` faults)** using `PLAN`/`LIGHT`/`YELL`/`SLASHER`/`SHELTER`. Prior `COK-002` (`42165847`, source `0d8db800…`, DeepSeek V4.1 Flash / Gemini Neon `APPROVE_RELEASE`) swept `Wood 3 → Wood 2 → Wood 1 → Bronze #2 / 680` using `MOVE`/`WAIT` only (`0` faults across all `211` archived battles).

- **Wood 3 rules** (completed): `Wood 3:617227b314bc065ea5b361694af16a9d9c6cb7955443e098e98631b1901dab8e`
- **Wood 2 rules** (completed): `Wood 2:9bcc13f63bfbaa14c31432bc300970a1f36c5fb679e8ad26714ec79581a161a7`
- **Wood 1 rules** (completed): `Wood 1:52a08666acb63ef31cb9e4880efc5946b58677614ce05a622d44cb520297dc62`
- **Bronze rules** (completed): `Bronze:3afc7c32bb34967000dd2c330404fed1cd6790380ff50fb34d0eeae8dc2845c2`
- **Silver rules** (completed): `Silver:3afc7c32bb34967000dd2c330404fed1cd6790380ff50fb34d0eeae8dc2845c2`
- **Gold rules** (active — full rules unlocked: `PLAN`, `LIGHT`, `YELL`, `SLASHER`, `SHELTER`, `EFFECT_`): `Gold:3afc7c32bb34967000dd2c330404fed1cd6790380ff50fb34d0eeae8dc2845c2`

## Live release summary

Computed programmatically from `history/attribution.json` (`0` candidate faults across all `481` archived battles):

### `42166104` (`COK-003`, active settled incumbent — `eligible_for_promotion: true`)

| League | Rank | Score / Boss | Battles | W-D-L (1st-place WR) | Avg turns | Faults |
| --- | --- | --- | ---: | --- | ---: | ---: |
| Bronze | `1 / 680` (`951 / 2481` global) | `27.87 / 18.75` | `80` | `75-0-5` (`93.75%`) | `72.19` | `0` |
| Silver | `1 / 344` (`610 / 2481` global) | `26.76 / 20.29` | `90` | `73-2-15` (`81.11%`) | `92.78` | `0` |
| **Gold** | **`1 / 445`** (`167 / 2481` global) | **`27.86 / 26.32`** | `100` | **`52-6-42` (`52.00%`)** | `106.57` | **`0`** |
| **Total** | — | — | **`270`** | **`200-8-62` (`74.07%`)** | — | **`0`** |

### `42165847` (`COK-002`, prior archived release)

| League | Rank | Score / Boss | Battles | W-D-L (1st-place WR) | Avg turns | Faults |
| --- | --- | --- | ---: | --- | ---: | ---: |
| Wood 3 | promoted | — | `30` | `29-0-1` (`96.67%`) | `87.6` | `0` |
| Wood 2 | promoted | — | `45` | `40-0-5` (`88.89%`) | `86.29` | `0` |
| Wood 1 | promoted | — | `56` | `43-3-10` (`76.79%`) | `55.21` | `0` |
| **Bronze** | **`2 / 680`** (`952 / 2481` global) | **`17.24 / 18.91`** | `80` | **`25-4-51` (`31.25%`)** | `59.3` | **`0`** |
| **Total** | — | — | **`211`** | **`137-7-67` (`64.93%`)** | — | **`0`** |

## Wood 3 protocol baseline

Wood 3 is a strictly 4-player survival puzzle. Each explorer starts at sanity
250 and loses `sanityLossLonely` (3) per turn, or `sanityLossGroup` (1) when
another explorer is within Manhattan distance 2 ignoring walls. Wanderers spawn
on the `w` cells and spook explorers for 20 sanity before disappearing. The
protocol reads `width`, `height`, the grid, four header parameters
(`sanityLossLonely`, `sanityLossGroup`, `wandererSpawnTime`, `wandererLifeTime`)
and per-turn entities; it emits one `WAIT` or `MOVE x y` line within
`FIRST_MS = 1000` and `TURN_MS = 50`.

The frozen deterministic baseline is [reference.py](reference.py) with its exact
C++17 port [bot.cpp](bot.cpp). Unknown map characters are walkable, unknown
entity types are ignored, and only Wood 3 legal actions are emitted. The
[live-confirmed 4-player referee](arena/README.md), replay parity checker and
calibrated sparring panel live under `arena/`; COK-001 candidate and evidence
live under [experiments/cok001](experiments/cok001/README.md).

One coordinator-executed optionless discovery game (`957558972`) confirmed
live Wood 3 mechanics and passed strict replay parity; the implementer launched
zero live games, zero diagnostics, zero sealed qualification spends and zero
submissions. Release authority remains off.

Run `make PRODUCT=code_of_kutulu phase2` and
`python3 -B -m unittest discover -s products/code_of_kutulu/tests -v`.

# Code of Kutulu

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/code-of-kutulu) · campaign `cok-legend-01` · [COK-001 review packet](experiments/cok001/README.md) · [COK-002 review packet](experiments/cok002/README.md)

**Bronze, settled #2 / 680 (`17.24` vs boss `18.91`, global `#952 / 2,481`) after `COK-002` (`42165847`, promoted `Wood 3 → Wood 2 → Wood 1 → Bronze`).** Active campaign `cok-legend-01` targets **settled Legend** (`tier == Legend`, settled, at least one sample). Prior campaign `cok-gold-01` released `COK-002` (`42165847`, source `0d8db800…`, DeepSeek V4.1 Flash / Gemini Neon `APPROVE_RELEASE`) using Wood 3 `MOVE`/`WAIT` only; it swept `Wood 3`, `Wood 2`, and `Wood 1` and reached **#2 / 680** in `Bronze` with `0` candidate faults across all `211` archived battles.

- **Wood 3 rules** (completed): `Wood 3:617227b314bc065ea5b361694af16a9d9c6cb7955443e098e98631b1901dab8e`
- **Wood 2 rules** (completed): `Wood 2:9bcc13f63bfbaa14c31432bc300970a1f36c5fb679e8ad26714ec79581a161a7`
- **Wood 1 rules** (completed): `Wood 1:52a08666acb63ef31cb9e4880efc5946b58677614ce05a622d44cb520297dc62`
- **Bronze rules** (active — full rules unlocked: `PLAN`, `LIGHT`, `YELL`, `SLASHER`, `SHELTER`, `EFFECT_`): `Bronze:3afc7c32bb34967000dd2c330404fed1cd6790380ff50fb34d0eeae8dc2845c2`

## Live release summary

Computed programmatically from `history/attribution.json` (`0` candidate faults across all `211` archived battles of `42165847` / `COK-002`):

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

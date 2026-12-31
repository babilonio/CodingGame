# Legends of Code & Magic

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/legends-of-code-magic) · [Local referee](arena/README.md) · [LOCM-001 evidence](experiments/locm001/README.md) · [LOCM-002 evidence](experiments/locm002/README.md)

**Wood 2, settled #1 / 546 — `LOCM-002` passed all seven gates and awaits Kimi 3.1 Pro's final release review.** Campaign `locm-legend-01` targets Legend with settlement at 100%, no ranking in progress and a positive battle count. Submission `42161193` (`LOCM-001`, source `b4236435…`) swept Wood 3 `30W–0L–0D` (`#1/215`, promoted immediately to Wood 2) and settled Wood 2 `#1/546` at `31W–9L–0D` (`77.5%` WR, score `18.86` vs boss `19.07`, global `#2,760/3,517`).

- **Wood 3 rules** (completed): `Wood 3:25d6b6ee50b1f868f2adbb9381265aa71f7b43193fa312bde51683f6bf377f45`
- **Wood 2 rules** (active): `Wood 2:486c66af697f86825baef8ccedcf52c496373a9df39820af3fbee0e7648d600b` — unlocks `Breakthrough` (`B`), `Charge` (`C`), `Guard` (`G`), `myHealthChange`, `opponentHealthChange`, and `cardDraw`.

The progression is Wood 3 → Wood 2 → Wood 1 (Items) → Bronze (Lethal/Drain/Ward + Runes) → Silver → Gold → Legend. Refresh the statement, protocol, panel and referee at each promotion.

## Live release summary

| Submission | Ticket | League | Rank | Score / Boss | W-D-L | Seat 0 / Seat 1 |
| --- | --- | --- | --- | --- | --- | --- |
| `42161193` | `LOCM-001` | Wood 3 | `1 / 215` | `20.16 / 11.43` | `30-0-0` (`100.0%`) | `13-0` / `17-0` |
| `42161193` | `LOCM-001` | Wood 2 | `1 / 546` | `18.86 / 19.07` | `31-0-9` (`77.5%`) | `15-5` / `16-4` |

See generated [attribution.json](history/attribution.json) and [arena.json](history/arena.json).

## Protocol and baseline

The first two lines contain five integers per player. Read the opponent hand size and action count, consume exactly that many action lines, then read the card count and eleven fields per card. Zero mana identifies draft. A player gets 1000 ms on the first draft and first battle decision, then 100 ms. The synthetic checks use 100 ms for every subsequent decision, including the first battle.

The Python reference and C++17 port retain the tutorial greedy policy, skipping items and declining attacks into Guard. The active challenger lives in [LOCM-002](experiments/locm002/README.md). Run `make PRODUCT=legends_of_code_magic phase2` for tests, parity, strategy and four mutations across the expanded protocol.

## Current review barrier (`LOCM-002`)

[LOCM-002](experiments/locm002/README.md) (`job-1798707250331648870-788a1ff9`, source `ef153ea0…`) cleared:
- Sealed `qualification-02`: `876/1152` vs `344/1152` (`+0.461806`, 95% CI `+0.433160..+0.493056`, `0` candidate warnings/faults, max latency `2.245 ms`).
- Live 12-pair Wood 2 screen: **`12-0-0` vs `6-0-6`** (**`+0.500` mean gain**, `6` improved, `6` unchanged, `0` worsened, `0` candidate faults; Seat 0 `6-0` vs `3-3`, Seat 1 `6-0` vs `3-3`).

Awaiting Kimi 3.1 Pro's independent final **`APPROVE_RELEASE`** review before submission. The [Wood 3 evidence](experiments/locm001/README.md) retains its original source pins.

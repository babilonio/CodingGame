# Legends of Code & Magic

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/legends-of-code-magic) · [Local referee](arena/README.md) · [LOCM-001 evidence](experiments/locm001/README.md)

**Wood 2, settled #1 / 546 — preparing `LOCM-002`.** Campaign `locm-legend-01` targets Legend with settlement at 100%, no ranking in progress and a positive battle count. Submission `42161193` (`LOCM-001`, source `b4236435…`) swept Wood 3 `30W–0L–0D` (`#1/215`, promoted immediately to Wood 2) and settled Wood 2 `#1/546` at `31W–9L–0D` (`77.5%` WR, score `18.86` vs boss `19.07`, global `#2,760/3,517`).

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

The Wood 3 Python reference and standalone C++17 port rank offers by stats less mana cost, take kills that leave the attacker alive and spend mana on the most expensive available cards first. `make PRODUCT=legends_of_code_magic phase2` builds the Wood 3 baseline and exercises tests, parity, strategy and four mutations.

## Next iteration (`LOCM-002`)

1. Handle opponent disqualification (`scores=[0.0, -1.0]`) cleanly in `arena/replay_parity.py` and `adapter.py`.
2. Add full Wood 2 rules (`B`/`C`/`G` abilities, `myHealthChange`, `opponentHealthChange`, `cardDraw`) to the engine, local referee, oracle differential check, and search — fixing illegal attacks into `Guard` (Wood 2 `42161193` averaged `62.38` attacks/game vs `5.83` in Wood 3) and keeping the architecture ready to extend to Wood 1 Items and Bronze Lethal/Drain/Ward/Runes.
3. Audit `job-1798706309997978170-2e86b58a` with `python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798706309997978170-2e86b58a`.

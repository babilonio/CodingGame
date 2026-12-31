# Legends of Code & Magic

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/legends-of-code-magic) · [Local referee](arena/README.md) · [LOCM-001 evidence](experiments/locm001/README.md) · [LOCM-002 evidence](experiments/locm002/README.md) · [LOCM-003 evidence](experiments/locm003/README.md)

**Legend, settled #36 / 253 (`24.51`, global `#36 / 3,517`) — `GOAL_REACHED`.** Campaign `locm-legend-01` achieved settled Legend with settlement at 100%, no ranking in progress and 260 Legend battles (`480` total battles for `42162209` across Gold and Legend). Submission `42162209` (`LOCM-003`, source `f7425da3…`) topped Gold `#1 / 309` at **`174W–46L–0D` (`79.09%` WR, `+17.27 pp` over `LOCM-002`, score `27.17` vs boss `24.53`)** and settled Legend `#36 / 253` at **`153W–107L–0D` (`58.85%` WR, score `24.51`, global `#36 / 3,517`)**. Earlier submission `42161339` (`LOCM-002`, source `ef153ea0…`) swept Wood 2 **`41W–0L–0D`**, swept Wood 1 **`60W–0L–0D`**, settled Bronze `#1/1,626` at **`134W–6L–0D` (`95.71%` WR)**, settled Silver `#1/435` at **`152W–28L–0D` (`84.44%` WR)**, and settled Gold `#2 / 309` at **`136W–84L–0D` (`61.82%` WR, score `23.79` vs boss `24.02`, global `#254 / 3,517`)**.

- **Wood 3 rules** (completed): `Wood 3:25d6b6ee50b1f868f2adbb9381265aa71f7b43193fa312bde51683f6bf377f45`
- **Wood 2 rules** (completed): `Wood 2:486c66af697f86825baef8ccedcf52c496373a9df39820af3fbee0e7648d600b`
- **Wood 1 rules** (completed): `Wood 1:163a3b1ca2cb79ef439f0d33ae4ffe29578f0ed16724d5f4e407f562b53a0846`
- **Bronze rules** (completed, full 160-card rules): `Bronze:1e6116d8d9c8f16d6fadbe2573a84d7aec8a089d462821490b3e58f55c8fb472`
- **Silver rules** (completed, identical full 160-card gameplay rules vs Bronze): `Silver:6adb864b86ad76caedfa5a8e3c56338d3e552605ebd0c0ed7cc102a26df611cd`
- **Gold rules** (completed, identical gameplay rules vs Silver): `Gold:6adb864b86ad76caedfa5a8e3c56338d3e552605ebd0c0ed7cc102a26df611cd`
- **Legend rules** (completed, identical gameplay rules vs Gold): `Legend:6adb864b86ad76caedfa5a8e3c56338d3e552605ebd0c0ed7cc102a26df611cd`

The progression is Wood 3 → Wood 2 → Wood 1 → Bronze → Silver → Gold → Legend.

## Live release summary

| Submission | Ticket | League | Rank | Score / Boss | W-D-L | Seat 0 / Seat 1 |
| --- | --- | --- | --- | --- | --- | --- |
| `42161193` | `LOCM-001` | Wood 3 | `1 / 215` | `20.16 / 11.43` | `30-0-0` (`100.0%`) | `13-0` / `17-0` |
| `42161193` | `LOCM-001` | Wood 2 | `1 / 546` | `18.86 / 19.07` | `31-0-9` (`77.5%`) | `15-5` / `16-4` |
| `42161339` | `LOCM-002` | Wood 2 | `1 / 546` | `25.62 / 18.98` | `41-0-0` (`100.0%`) | `19-0` / `22-0` |
| `42161339` | `LOCM-002` | Wood 1 | `1 / 145` | `24.57 / 14.16` | `60-0-0` (`100.0%`) | `33-0` / `27-0` |
| `42161339` | `LOCM-002` | Bronze | `1 / 1626` | `30.93 / 24.16` | `134-0-6` (`95.71%`) | `65-5` / `69-1` |
| `42161339` | `LOCM-002` | Silver | `1 / 435` | `25.09 / 21.79` | `152-0-28` (`84.44%`) | `83-7` / `69-21` |
| `42161339` | `LOCM-002` | Gold | `2 / 309` | `23.79 / 24.02` | `136-0-84` (`61.82%`) | `69-41` / `67-43` |
| `42162209` | `LOCM-003` | Gold | `1 / 309` | `27.17 / 24.53` | `174-0-46` (`79.09%`) | `95-15` / `79-31` |
| `42162209` | `LOCM-003` | Legend | `36 / 253` | `24.51 / —` | `153-0-107` (`58.85%`) | `90-40` / `63-67` |

See generated [attribution.json](history/attribution.json) and [arena.json](history/arena.json).

## Protocol and baseline

The first two lines contain five integers per player. Read the opponent hand size and action count, consume exactly that many action lines, then read the card count and eleven fields per card. Zero mana identifies draft. A player gets 1000 ms on the first draft and first battle decision, then 100 ms. The synthetic checks use 100 ms for every subsequent decision, including the first battle.

The Python reference and C++17 port retain the tutorial greedy policy, skipping items and declining attacks into Guard. Run `make PRODUCT=legends_of_code_magic phase2` for tests, parity, strategy and four mutations across the expanded protocol.

## Outcome

`LOCM-003` (`42162209`, source `f7425da3…`) passed sealed `qualification-03` (`+29.74 pp`), the 12-pair Gold live screen (`10-0-2` vs `7-0-5`, `+0.250`), Kimi 3.1 Pro `APPROVE_RELEASE`, settled Gold `#1 / 309` (`27.17` vs boss `24.53`, `174-0-46`, `79.09%`), and promoted to Legend — reaching **`GOAL_REACHED` at settled Legend `#36 / 253` (global `#36 / 3,517`, score `24.51`, `153-0-107`, `58.85%`)**.

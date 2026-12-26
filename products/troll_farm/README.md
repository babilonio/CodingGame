# Troll Farm · Spring Challenge 2026

[Game](https://www.codingame.com/multiplayer/bot-programming/spring-challenge-2026-troll-farm) · [C++ bot](bot.cpp) · [Python reference](../../legacy/troll_farm.py) · [Shared factory](../../factory/README.md)

**[Ranked C++ submission 42117105](releases/42117105.cpp)** uses [TF-004](experiments/TF-004.md) (swept `8W–0L` vs. `2W–6L`, **`+0.750`**, `2–0` vs. Boss 4 in both seats, `0` blocked, `0` faults). Prior submission [42115749](releases/42115749.cpp) ([TF-003](experiments/TF-003.md), subsuming `TF-002`) settled in Silver at **#1 / 724** (Global #798 / 2,323, rating `20.92` vs. Boss 4 `21.88`, `79W–41L` — `4W–15L` vs. Boss 4, `75W–26L` vs. non-Boss, `0.0` blocked across 120 archived battles). Earlier submission [42045743](releases/42045743.cpp) ([TF-001](experiments/TF-001.md)) settled in Silver at **#288 / 724** (Global #1,085 / 2,323, rating `12.16` vs. Boss 4 `19.79`, `68W–56L` across 124 archived battles in [attribution.json](history/attribution.json) and [arena.json](history/arena.json)). The default `bot.cpp` stays frozen for port parity checks. [Earlier ranked games](history/42044367.csv) and [referee comparisons](history/referee.json) are kept separately.

## Where to start

The bot reads a fixed grid followed by two inventories, trees and trolls each turn. The C++ bot precomputes shortest paths, reserves planting targets across turns, chooses one action per worker, then considers training with the remaining stock. It writes one flushed line of commands. The first turn permits 1,000 ms and later turns 50 ms.

| File | What to look for |
| --- | --- |
| [bot.cpp](bot.cpp) | `Orchard` handles terrain. `Bot::decide` chooses worker actions. `Bot::train` prices workers. `Bot::orders` combines the decisions |
| [scenarios.py](scenarios.py) | Twelve named examples, a four-turn planting scenario and deterministic sessions of at most 300 turns |
| [contracts.py](contracts.py) | Independent checks for ownership, one action per actor, positions, cargo, mining, seeds and training costs |
| [adapter.py](adapter.py) | League timing, replay scoring and four disposable source changes |
| [history.json](history.json) | Six real Silver replay targets from both seats, including wins and losses |
| [tests/](tests/) | Protocol, strategy, holdout and replay tests |

## Reproduce the checks

Run from the repository root.

```sh
make PRODUCT=troll_farm phase2
make PRODUCT=troll_farm benchmark
make PRODUCT=troll_farm history
python3 -m products.troll_farm check --mode port --seed 995 --count 10000
python3 -m products.troll_farm check --mode strategy --seed 995 --count 10000
```

Port mode protects all twelve examples. Strategy mode allows different decisions for `route` and `no-fruit` while checking their syntax, state and repeatability. Both modes check a seed pickup, movement, planting and a subsequent harvest. The mutation checks remove flushing, ignore capacity, underprice training and forget a seed reservation.

The synthetic generator changes maps between sessions and supplies independent snapshots within each session. It cannot resolve simultaneous movement, collisions, competing harvests or the actual consequences of a strategy. Some generated combinations cannot occur in a live game.

For a private review, record the digest from `sha256sum build/troll_farm/bot` in a JSON file outside the repository. Use `{"candidate_sha256":"<digest>","cases":[{"input":"<map and one turn>","expected":["DROP 0"]}]}` with real input and the correct one-line response. Run `python3 -m products.troll_farm check --mode strategy --holdout /path/to/private.json`.

## Reference and replay evidence

[Four official test replays](referee.md) compared the Python reference with the C++ port. All 573 replies and both final scores matched.

On 19 December 2026 the IDE Python source matched submission 40728240. Its original SHA-256 was `4d67aabae565e39146834cc8800bf492c4682ba1ccdb06a93b44938293c70e9e`. The local reference adds clean shutdown on end of input. The progress endpoint reported a different submission, 40649521. Its source endpoint returned 404, so the recorded games cannot establish source parity with that earlier ranked bot.

The subsequent C++ submission 42044367 completed 120 Silver games with 63 wins, 55 losses and two draws. [TF-001](tickets.json) investigates repeated blocked moves using [two contrasting games](referee.md#ranked-follow-up).

A game can end before turn 300 with two positive scores. The replay reader checks the final ranking, seat, opponent, options and complete action pairs. Game 941940623 ended 129–278 after 273 turns. Use historical games to select test conditions. Comparing strategies requires fresh paired evidence.

Only these commands contact CodinGame. The second sends source for one test game and consumes test quota.

```sh
python3 -m products.troll_farm rules --online
python3 -m products.troll_farm replay 941940623 --version cpp --online
```

For offline evaluation use `python3 -m products.troll_farm paired plan.json` with the [shared plan format](../code_royale/docs/paired.md), a Silver rules fingerprint and Troll Farm evidence. Neither command changes the IDE or ranked submission.

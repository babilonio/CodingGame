# Wondev Woman

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/wondev-woman) ·
[Local arena](arena/README.md) · [WW-001 Gold candidate](experiments/ww001/README.md)

Gold rules: two units per player, `PUSH&BUILD`, fog of war, and a point each
time a unit moves onto height 3. Wood uses one unit and ends on the first
height-3 arrival. The bot reads `size` and `unitsPerPlayer`, then each turn the
grid, own units, enemy units (`-1 -1` when hidden) and the legal-action list.
Reply with one action line within 1000 ms on turn 0 and 50 ms afterwards.

[bot.cpp](bot.cpp) is the deterministic greedy baseline and the C++17 port of
[reference.py](reference.py). Port, baseline strategy and baseline mutations stay
on that file. [candidate.json](candidate.json) declares the current release
candidate, [WW-008](experiments/ww008/candidate.cpp). `make PRODUCT=wondev_woman candidate`
checks that file for legal orders, deadlines, the score-now essential move,
candidate flush/illegal-output mutations, self-play and latency.
[WW-001](experiments/ww001/candidate.cpp) and [WW-002](experiments/ww002/candidate.cpp)
stay frozen.

Live arena evidence is in [history/arena-log.json](history/arena-log.json).
Submission `42166538` was sent directly through the API, outside the factory job
runner and without independent review. It reached Gold rank 23/520.

```sh
make PRODUCT=wondev_woman test-product
make PRODUCT=wondev_woman candidate
python3 -m products.wondev_woman check --mode port
python3 -m products.wondev_woman check --mode strategy
python3 -m products.wondev_woman mutations
python3 -B -m factory.arena_log show wondev_woman
python3 -B -m products.wondev_woman.experiments.ww008.evaluate
python3 -B -m products.wondev_woman.experiments.ww002.latency
```

The factory-imported live source remains
`products/wondev_woman/experiments/ww002/candidate.cpp`. Submit
`products/wondev_woman/experiments/ww008/candidate.cpp` only after the owner
runs boss test games. Do not submit WW-003, WW-004, WW-005, WW-006, WW-007 or
WW-009.

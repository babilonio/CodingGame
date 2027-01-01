# Wondev Woman

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/wondev-woman) ·
[Local arena](arena/README.md) · [WW-001 Gold candidate](experiments/ww001/README.md)

Gold rules: two units per player, `PUSH&BUILD`, fog of war, and a point each
time a unit moves onto height 3. Wood uses one unit and ends on the first
height-3 arrival. The bot reads `size` and `unitsPerPlayer`, then each turn the
grid, own units, enemy units (`-1 -1` when hidden) and the legal-action list.
Reply with one action line within 1000 ms on turn 0 and 50 ms afterwards.

[bot.cpp](bot.cpp) is the deterministic greedy baseline and the C++17 port of
[reference.py](reference.py). [WW-001](experiments/ww001/candidate.cpp) is the
first search candidate. The factory import of the live Bronze submission is
[WW-002](experiments/ww002/candidate.cpp).

```sh
make PRODUCT=wondev_woman test-product
python3 -m products.wondev_woman check --mode port
python3 -m products.wondev_woman check --mode strategy
python3 -m products.wondev_woman mutations
python3 -B -m products.wondev_woman.experiments.ww002.evaluate
python3 -B -m products.wondev_woman.experiments.ww002.latency
```

The factory-imported live source is
`products/wondev_woman/experiments/ww002/candidate.cpp`. Do not submit WW-003.

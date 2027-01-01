# Wondev Woman

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/wondev-woman) ·
[Local arena](arena/README.md) · [WW-001 Gold candidate](experiments/ww001/README.md)

Gold rules: two units per player, `PUSH&BUILD`, fog of war, and a point each
time a unit moves onto height 3. Wood uses one unit and ends on the first
height-3 arrival. The bot reads `size` and `unitsPerPlayer`, then each turn the
grid, own units, enemy units (`-1 -1` when hidden) and the legal-action list.
Reply with one action line within 1000 ms on turn 0 and 50 ms afterwards.

[bot.cpp](bot.cpp) is the deterministic greedy baseline and the C++17 port of
[reference.py](reference.py). The Gold search bot is the standalone
[candidate.cpp](experiments/ww001/candidate.cpp).

```sh
make PRODUCT=wondev_woman phase2
python3 -B -m unittest discover -s products/wondev_woman/tests -v
g++ -std=c++17 -O2 products/wondev_woman/experiments/ww001/candidate.cpp -o build/wondev_woman/candidate
```

Paste `products/wondev_woman/experiments/ww001/candidate.cpp` into the CodinGame
IDE to submit the Gold bot.

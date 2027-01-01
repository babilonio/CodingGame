# WW-001 Gold candidate

Single-file submission: [candidate.cpp](candidate.cpp)

The bot tracks hidden enemy position pairs from fog observations, places the
pair that looks worst for the evaluation, then runs iterative-deepening
alpha-beta. The evaluation combines score, Voronoi reach, unit height,
mobility and nearby height-3 cells. Root moves are restricted to the referee's
legal-action list. Time budgets are 800 ms on the first turn and 32 ms later.

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic products/wondev_woman/experiments/ww001/candidate.cpp -o build/wondev_woman/candidate
python3 -B -m unittest products.wondev_woman.tests.test_selfplay -v
```

Paste `candidate.cpp` into the CodinGame IDE. Live arena results were not
collected in this environment.

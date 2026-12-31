# Code of Kutulu

[Wood 3 puzzle](https://www.codingame.com/multiplayer/bot-programming/code-of-kutulu) · campaign `cok-gold-01` · ticket `COK-001` · [COK-001 review packet](experiments/cok001/README.md)

Wood 3 is a strictly 4-player survival puzzle. Each explorer starts at sanity
250 and loses `sanityLossLonely` (3) per turn, or `sanityLossGroup` (1) when
another explorer is within Manhattan distance 2 ignoring walls. Wanderers spawn
from `w` cells, chase explorers and spook for 20 sanity before disappearing.
The protocol reads `width`, `height`, the grid, four header parameters
(`sanityLossLonely`, `sanityLossGroup`, `wandererSpawnTime`, `wandererLifeTime`)
and per-turn entities; it emits exactly one `WAIT` or `MOVE x y` line within
`FIRST_MS = 1000` and `TURN_MS = 50`.

The frozen deterministic baseline is [reference.py](reference.py) with its exact
C++17 port [bot.cpp](bot.cpp). Unknown map characters (for example `U`) are
walkable, unknown entity types are ignored, and only Wood 3 legal actions are
emitted. The [local 4-player referee](arena/README.md) and calibrated sparring
panel stay under `arena/`; COK-001 candidate and offline evidence live under
[experiments/cok001](experiments/cok001/README.md).

Run `make PRODUCT=code_of_kutulu phase2` and
`python3 -B -m unittest discover -s products/code_of_kutulu/tests -v`.
Zero live games, diagnostic launches, sealed qualification spends, submissions
or self-approvals have occurred. Release authority remains off.

# Code of Kutulu

[Wood 3 puzzle](https://www.codingame.com/multiplayer/bot-programming/code-of-kutulu) · campaign `cok-gold-01` · ticket `COK-001` · [COK-001 review packet](experiments/cok001/README.md)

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

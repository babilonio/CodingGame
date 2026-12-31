# Legends of Code & Magic

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/legends-of-code-magic) · [Local referee](arena/README.md) · [LOCM-001 evidence](experiments/locm001/README.md)

**Wood 3, pending independent final release review.** Campaign `locm-legend-01` targets Legend with settlement at 100%, no ranking in progress and a positive battle count. There is no live incumbent submission in Wood 3. Frozen `LOCM-001` cleared `live-parity` (`2/2` traced probe wins), sealed `qualification-01` (`1106/1152` vs baseline `443/1152`, gain `+0.575521`, 95% CI `+0.548611` to `+0.601563`, zero warnings/faults), and zero-incumbent Wood 3 `live-bootstrap` (`8/8` candidate wins across all 6 top Wood 3 opponents including Boss `2064944`, zero candidate faults). The candidate covers Wood 3 only.

The live statement fingerprint is `Wood 3:25d6b6ee50b1f868f2adbb9381265aa71f7b43193fa312bde51683f6bf377f45`. The progression is Wood 3 → Wood 2 → Wood 1 → Bronze → Silver → Gold → Legend. Refresh the statement, protocol, panel and referee at each promotion. Pause before reusing a Wood 3 result under any other rules fingerprint.

## Protocol and baseline

The first two lines contain five integers per player. Read the opponent hand size and action count, consume exactly that many action lines, then read the card count and eleven fields per card. Zero mana identifies draft. A player gets 1000 ms on the first draft and first battle decision, then 100 ms. The synthetic checks use 100 ms for every subsequent decision, including the first battle.

The Python reference and standalone C++17 port rank offers by stats less mana cost, take kills that leave the attacker alive and spend mana on the most expensive available cards first. The port check compares identical outputs. Strategy checks use protected decisions and repeatability. Contracts enforce one canonical, message-free line and simulate the sequence in order. The referee separately accepts viewer text and Java's draft alias. Items and all keywords are absent from this pool.

From the repository root, `make PRODUCT=legends_of_code_magic phase2` builds the baseline and exercises the tests, parity, strategy and four mutations.

## Kimi 3.1 Pro final release review

The private factory stores are scoped to this product to isolate concurrent work. Use the explicit database path. Superseded attempt-1 job `job-1798704121547176286-65cd8d79` was cleanly reconciled and stopped with zero pending operations after the Wood 3 paired screen ceiling-saturated (baseline `5-0`, candidate `6-0` including opponent `6128327` DQ on `PICK 7`). Tracked follow-up `LOCM-002` will add opponent-DQ handling to `arena/replay_parity.py` and `adapter.py` before Wood 2.

Active bootstrap release job: `job-1798706309997978170-2e86b58a` (`games=0`, `submits=1`, all 7 required gates bound and passing, `release_ready=false` awaiting Kimi 3.1 Pro's independent review).

```sh
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798706309997978170-2e86b58a
python3 -B -c 'from products.legends_of_code_magic.arena import panel; panel.audit("development-01"); panel.audit("qualification-01")'
python3 -B -m products.legends_of_code_magic.arena.replay_parity runs/legends_of_code_magic/diagnostic_probe/probe_boss.json runs/legends_of_code_magic/diagnostic_probe/probe_top_wood3.json
sha256sum products/legends_of_code_magic/experiments/locm001/candidate.cpp build/legends_of_code_magic/candidate
```

**Next barrier** — Kimi 3.1 Pro must audit [LOCM-001 bootstrap evidence](experiments/locm001/README.md) and record independent approval on `job-1798706309997978170-2e86b58a` before any submission. Neither campaign authority flag is enabled.

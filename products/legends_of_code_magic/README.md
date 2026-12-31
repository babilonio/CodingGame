# Legends of Code & Magic

[Puzzle](https://www.codingame.com/multiplayer/bot-programming/legends-of-code-magic) · [Local referee](arena/README.md) · [LOCM-001 evidence](experiments/locm001/README.md)

**Wood 3, pending independent review.** Campaign `locm-legend-01` targets Legend with settlement at 100%, no ranking in progress and a positive battle count. The initial read-only snapshot had no submissions or historical battles. No live parity evidence exists yet. The candidate covers Wood 3 only.

The live statement fingerprint is `Wood 3:25d6b6ee50b1f868f2adbb9381265aa71f7b43193fa312bde51683f6bf377f45`. The progression is Wood 3 → Wood 2 → Wood 1 → Bronze → Silver → Gold → Legend. Refresh the statement, protocol, panel and referee at each promotion. Pause before reusing a Wood 3 result under any other rules fingerprint.

## Protocol and baseline

The first two lines contain five integers per player. Read the opponent hand size and action count, consume exactly that many action lines, then read the card count and eleven fields per card. Zero mana identifies draft. A player gets 1000 ms on the first draft and first battle decision, then 100 ms. The synthetic checks use 100 ms for every subsequent decision, including the first battle.

The Python reference and standalone C++17 port rank offers by stats less mana cost, take kills that leave the attacker alive and spend mana on the most expensive available cards first. The port check compares identical outputs. Strategy checks use protected decisions and repeatability. Contracts enforce one canonical, message-free line and simulate the sequence in order. The referee separately accepts viewer text and Java's draft alias. Items and all keywords are absent from this pool.

From the repository root, `make PRODUCT=legends_of_code_magic phase2` builds the baseline and exercises the tests, parity, strategy and four mutations. It writes local evidence. Use the following read-only checks for the handoff instead.

## Kimi 3.1 Pro review

The private factory stores are scoped to this product to isolate concurrent work. Use the explicit database path. The second command checks the campaign, job, build inputs, split ledger, live plan, development matrices, measured latency and aggregate export.

```sh
python3 -B -m factory.audit --db runs/legends_of_code_magic/tickets.sqlite3 job-1798704121547176286-65cd8d79
python3 -B -m products.legends_of_code_magic.audit
sha256sum products/legends_of_code_magic/experiments/locm001/candidate.cpp build/legends_of_code_magic/candidate
```

**Next barrier** — Kimi must review the frozen work before authorizing a separate two-game Wood 3 trace diagnostic. Check both raw reports and exact options before authorizing qualification. The sealed split remains unspent. Paired screening, release review and explicit release authority are subsequent steps. Neither campaign authority flag is enabled.

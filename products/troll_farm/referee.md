# Silver referee comparison

On 19 December 2026 we tested the [C++17 port](bot.cpp) and [Python reference](../../legacy/troll_farm.py) at revision `f7fe612`. Each pair used the same Silver rules, original opponent, seat and map options. We ran C++ first on the loss and Python first on the win. Scores below put our bot first.

| Original game | Seat | Fresh C++ test | Fresh Python test | Score | Turns | Different replies | Blocked moves per bot |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| 941940623 | 0 | 947598619 | 947598710 | 129–278 | 273 | 0 | 32 |
| 933840321 | 1 | 947598856 | 947598796 | 192–120 | 300 | 0 | 2 |

The referee accepted all four games. Every command and both final scores matched across the two implementations. The two examples show parity on those inputs. They do not measure a gain in playing strength or establish that blocked movement caused the loss. These were test games. The subsequent ranked submission had its own set of opponents and maps.

## Ranked follow-up

After approval, C++ submission **42044367** finished 120 Silver battles with 63 wins, 55 losses and two draws. The median number of blocked moves per game was 35 in losses and 3 in wins. A single troll was blocked for 20 or more consecutive turns in 13 of 55 losses and 4 of 63 wins.

[TF-001](tickets.json) pairs the [159–161 loss](https://www.codingame.com/replay/947602935) with a [149–99 win](https://www.codingame.com/replay/947604085). The longest streaks were 287 and 271 turns respectively. Compare deliveries as well as movement. A strategy that frees a worker can still lose points elsewhere.

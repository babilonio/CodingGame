# Silver referee comparison

On 19 December 2026 we tested the [C++17 port](bot.cpp) and [Python reference](../../legacy/troll_farm.py) at revision `f7fe612`. Each pair used the same Silver rules, original opponent, seat and map options. We ran C++ first on the loss and Python first on the win. Scores below put our bot first.

| Original game | Seat | Fresh C++ test | Fresh Python test | Score | Turns | Different replies | Blocked moves per bot |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| 941940623 | 0 | 947598619 | 947598710 | 129–278 | 273 | 0 | 32 |
| 933840321 | 1 | 947598856 | 947598796 | 192–120 | 300 | 0 | 2 |

The referee accepted all four games. Every command and both final scores matched across the two implementations. The two examples show parity on those inputs. They do not measure a gain in playing strength or establish that blocked movement caused the loss. We did not submit the C++ port for ranking.

# Local Wondev Woman arena

`referee.py` implements the public contest rules used by Gold:

- Sequential turns, one action per turn.
- Height 0–4 cells, `.` holes, Chebyshev movement, climb at most +1.
- `MOVE&BUILD` and, from the two-unit leagues, `PUSH&BUILD`.
- Fog of war hides enemy units farther than distance 1.
- Gold scoring awards a point whenever a unit moves onto height 3.
- Wood uses one unit, no push, no fog, and ends on the first height-3 arrival.

Map generation is seed-deterministic and contest-inspired. It is not claimed to
match the live CodinGame generator. `session.py` runs strict subprocess matches
against the greedy baseline.

```sh
python3 -B -m unittest discover -s products/wondev_woman/tests -v
```

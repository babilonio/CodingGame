# Mad Pod Racing

[Gold puzzle](https://www.codingame.com/multiplayer/bot-programming/mad-pod-racing) · campaign `mpr-legend-01` · [MPR-001 independent review](experiments/mpr001/README.md)

The goal is a 100% settled Legend submission. The account entered Gold on 7 December 2026. Python submission `8428179` (1,500 bytes, SHA-256 prefix `1824bf2118a4`) settled at Gold 25,578 of 50,660, score 1.69 against a promotion boss at 32.73. Its Silver parser expects six integers on the first line and crashes when Gold sends a single lap count. Two hundred sampled Gold logs ended after one action pair.

## Gold v1

The [authenticated statement](https://www.codingame.com/api/v1/puzzles/mad-pod-racing) and [stub](https://www.codingame.com/api/v1/puzzles/mad-pod-racing/stub-generator) specify a maximum numeric thrust of **100**. The statement specifies one shared BOOST. The [older CSB description](https://files.magusgeek.com/csb/csb_en.html) uses 200. The referee accepts that variant with `max_thrust=200` for component tests. All Gold bots, contract checks and race evidence use 100. Confirm these choices against multi-turn Gold telemetry before relying on exact live parity.

Initialization sends laps, checkpoint count (2–8) and coordinates. Every turn sends two own pods and two rivals, each with position, velocity, angle and next checkpoint. Flush two lines of target coordinates and power, BOOST or SHIELD within 1,000 ms on turn zero and 75 ms subsequently.

[bot.cpp](bot.cpp) is the standalone C++17 port of [reference.py](reference.py) and the baseline for Phase 2, qualification and live screening. Both compensate for three turns of drift, cut thrust on large heading errors and share one straight-line boost. The [arena](arena/README.md) runs separate processes with strict framing.

```sh
make PRODUCT=mad_pod_racing phase2
python3 -B -m unittest discover -s products/mad_pod_racing/tests -v
```

The account, private split registry, live plan, raw observations and compiled artifacts stay outside Git. Only the campaign coordinator may advance past the independent review barrier with the necessary authorization.

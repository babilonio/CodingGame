"""Interactive wall times, congested and malformed inputs, deterministic multi-map fuzz."""
import math
from pathlib import Path
import subprocess
import sys
import time

from products.troll_farm import contracts
from products.troll_farm.scenarios import MAP, batches, troll, turn


def run(program):
    for bad in ["0 0\n", "16 8\n.\n", MAP+"0 0 0 0 0 0\n"*2+"-1\n",
                MAP+turn(troll(skills=(0, 0, 0, 0))), MAP+turn(troll(25, 2)),
                MAP+turn(troll(), trees=[("BAD", 0, 0, 1, 1, 0, 0)]),
                MAP+"0 0 0 0 0 0\n"*2+"0\n0\n"]:
        out = subprocess.check_output([program], input=bad, text=True, timeout=3)
        assert out == "WAIT\n", out
    packed = [troll(x, y, uid=i*2, skills=(1, 3, 1, 1), load=(0, 0, 0, 0, 0, i % 4))
              for i, (x, y) in enumerate((x, y) for x in range(7) for y in range(5)
                                         if MAP.splitlines()[y+1][x] == ".")][:32]
    busy = turn(*packed, trees=[("APPLE", 6, 1, 4, 17, 1, 1)], stock=(40,)*6)
    times = [[], []]
    for geometry, frames in [(MAP, [busy]*300), *batches(11000, 20261226)]:
        start = time.perf_counter_ns()
        with subprocess.Popen([program], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as bot:
            bot.stdin.write(geometry)
            for i, frame in enumerate(frames):
                if i:
                    start = time.perf_counter_ns()
                bot.stdin.write(frame)
                bot.stdin.flush()
                line = bot.stdout.readline().strip()
                times[int(bool(i))].append((time.perf_counter_ns()-start)/1e6)
                contracts.check_action([line], frame, geometry)
            bot.stdin.close()
            assert bot.wait(timeout=3) == 0
    for series, limit in zip(times, [1000, 50]):
        series.sort()
        print(len(series), *(round(series[math.ceil(q*len(series))-1], 4) for q in (.5, .95, .99, 1)))
        assert series[-1] <= limit


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())

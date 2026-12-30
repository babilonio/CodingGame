"""Measure launch-to-reply and full interactive turn latencies on race transcripts."""
import json
from factory import arena
from factory.runner import digest
from ...arena.referee import Race, track
from ...arena.calibrate import programs
from ...contracts import responses
from .qualify import BUILD, CAL, CANDIDATE


def sessions():
    from contextlib import ExitStack
    seeds = json.loads((CAL/"seeds.json").read_bytes())
    bots = programs()
    for i,seed in enumerate(seeds[::3]):
        race = Race(track(seed))
        seat = i%2
        requests = []
        with ExitStack() as stack:
            players = [stack.enter_context(arena.strict_bot_session(
                cmd, expected_lines=2, turn_ms=75, validator=lambda lines,_:responses(lines,1)))
                for cmd in ([[BUILD/"candidate"], bots["ram" if i%3 else "rollout"]][::1-2*seat])]
            while race.scores is None:
                requests.append(race.request(seat))
                race.step(sum([decide(race.turn,race.request(j))
                               for j,(decide,_) in enumerate(players)],[]))
        if any(m.counters(race.turn)!=(0,0) for _,m in players):
            raise ValueError("Dirty latency recording")
        yield requests
    # Deliberately pack all pods just outside contact with converging velocities.
    for seed in seeds[::6]:
        race = Race(track(seed))
        requests = []
        for t in range(160):
            for i,p in enumerate(race.pods):
                p.pos = complex(7000+805*(i%2),4000+805*(i//2))
                p.v = (7400+4400j-p.pos)*(1+t%3*.1)
            race.turn=t
            requests.append(race.request(0))
        yield requests


def check():
    binary = arena.build_strict(CANDIDATE,BUILD/"candidate")
    inputs = list(sessions())
    result = arena.measure_protocol_latency(binary,inputs,lines=2,turn_ms=75,
                                             validate=lambda lines,_: responses(lines,1))
    ok = result["turn0_max_ms"] < 500 and result["turn_max_ms"] < 55 and result["turn_p99_ms"] < 40
    return dict(result,verdict="PASS" if ok else "HOLD",binary=digest(binary.read_bytes()),
                races=len(inputs)-4,dense=4,turns=sum(map(len,inputs)))


if __name__=="__main__":
    result=check()
    print(json.dumps(result,indent=2))
    raise SystemExit(int(result["verdict"]!="PASS"))

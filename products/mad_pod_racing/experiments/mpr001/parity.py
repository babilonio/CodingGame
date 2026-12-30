"""Cross-check full unbroken trajectories against the candidate's C++ kernel."""
import json
import random
import subprocess
from math import isclose

from factory import arena
from factory.runner import digest
from ...arena.referee import Race, coordinates, track, nearest
from .qualify import BUILD, CAL, CANDIDATE, DIR


def trajectories():
    rng = random.Random(421)
    for seed in json.loads((CAL/"seeds.json").read_bytes()):
        for dense in (False, True):
            race = Race(track(seed))
            if dense:
                for i,p in enumerate(race.pods):
                    p.pos = complex(7000+810*(i%2),4000+810*(i//2))
                    p.v = nearest((7400+4400j-p.pos)*.75)
            header = [coordinates(v) for v in race.points] + [
                coordinates(p.pos)+" "+coordinates(p.v) for p in race.pods]
            inputs, states = [], []
            while race.scores is None:
                moves = []
                for p in race.pods:
                    target = race.points[(p.passed+1)%len(race.points)] - 3*p.v
                    if dense and rng.random()<.30:
                        target = rng.choice(race.pods).pos
                    power = rng.choice([100]*30 + [0,50,"SHIELD","BOOST"])
                    moves.append(f"{coordinates(target)} {power}")
                race.step(moves)
                row = [0 if not race.scores else 2 if race.scores[0]==race.scores[1]
                       else race.scores[0]-race.scores[1], *race.timeout,*race.boost]
                for p in race.pods:
                    row.extend([p.pos.real,p.pos.imag,p.v.real,p.v.imag,p.angle,
                                (p.passed+1)%len(race.points),p.passed,p.shield])
                states.append(row)
                inputs.extend(line.replace("BOOST","-1").replace("SHIELD","-2") for line in moves)
            yield [f"{len(race.points)} 3 {race.turn}",*header,*inputs], states,race.collisions


def check():
    binary = arena.build_strict(DIR/"physics.cpp",BUILD/"physics")
    requests, expected, collisions = [], [], 0
    for lines, states, hits in trajectories():
        requests.extend(lines)
        expected.extend(states)
        collisions += hits
    out = subprocess.check_output([binary],input="\n".join(requests)+"\n",text=True,timeout=30)
    for t,(actual,row) in enumerate(zip(out.splitlines(),expected,strict=True)):
        for i,(a,b) in enumerate(zip(map(float,actual.split()),row,strict=True)):
            if not (isclose(a,b,abs_tol=1e-10,rel_tol=0) if i in (9,17,25,33) else a==b):
                raise ValueError(f"Mismatch frame {t} field {i}: {a} vs {b}")
    if collisions<100 or len(expected)<4000:
        raise ValueError("Insufficient physics coverage")
    return dict(verdict="PASS",transitions=len(expected),collisions=collisions,
                source=digest(CANDIDATE.read_bytes()),live_gold="pending")


if __name__=="__main__":
    print(json.dumps(check(),indent=2))

"""Independent, public one-pod replay cross-check. See README for its provenance."""
import json
from pathlib import Path
from factory.runner import digest
from ...arena.referee import Race

FIXTURE = Path("runs/mpr/ref/validate/fixture_870433349.txt")
SHA = "1ceb9119dc50788b1d7aa1b6abebf3757454893c5cf9162840f2d1e315fb0966"


def check():
    data = FIXTURE.read_bytes()
    if digest(data) != SHA:
        raise ValueError("Wrong public fixture")
    lines = iter(data.decode().splitlines())
    r = Race([complex(*map(int,next(lines).split())) for _ in range(int(next(lines)))])
    # Put one racer on each team at the inner starts. Park the two unused pods.
    r.pods[1], r.pods[2] = r.pods[2], r.pods[1]
    r.pods[1].pos, r.pods[3].pos = 1e6+1e6j, -1e6-1e6j
    for i in range(int(next(lines))):
        fields = list(map(float,next(lines).split()))
        cmd = []
        for j in range(2):
            x,y,t = map(int,fields[1+j*3:4+j*3])
            cmd.extend([f"{x} {y} "+{-1:"BOOST",-2:"SHIELD"}.get(t,str(t)), "0 0 0"])
        r.step(cmd)
        for j,p in enumerate(r.pods[::2]):
            row = fields[17+5*j:22+5*j]
            if p.pos!=complex(*row[:2]) or p.v!=complex(*row[2:4]) or abs(p.angle-row[4])>1e-8:
                raise ValueError(f"Silver divergence at turn {i} pod {j}")
    return dict(transitions=r.turn, collisions=r.collisions, fixture_sha256=SHA)


if __name__=="__main__":
    print(json.dumps(check()))

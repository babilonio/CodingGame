"""Read private Gold test-game reports locally. Require independently observed inputs."""
import argparse
import json
from pathlib import Path
from ...arena.referee import Race


def check(data):
    raw = data.get("response",data)
    log = raw.get("log",raw)
    opts = dict(line.split("=",1) for line in log["game_options"].splitlines())
    if opts["pod_per_player"]!="2" or opts["pod_timeout"]!="100":
        raise ValueError("Wrong Gold options")
    xy = list(map(int,opts["map"].split()))
    race = Race([complex(x,y) for x,y in zip(xy[::2],xy[1::2],strict=True)])
    frames = log["frames"][1:]
    if len(frames)<4 or len(frames)%2:
        raise ValueError("Need complete multi-turn Gold pairs")
    for t in range(0,len(frames),2):
        actions = []
        observed = False
        for seat,frame in enumerate(frames[t:t+2]):
            if frame.get("agent")!=seat or "error" in frame:
                raise ValueError(f"Bad frame at turn {t//2}")
            state = [line[4:].split() for line in frame.get("stderr","").splitlines()
                     if line.startswith("POD ")]
            if state:
                expected = race.request(seat).splitlines()[-4:]
                for i,(got,want) in enumerate(zip(state,expected,strict=True)):
                    if list(map(int,got))!=list(map(int,want.split())):
                        raise ValueError(f"State diverged at turn {t//2}, pod {i}")
                observed = True
            moves = frame["stdout"].splitlines()
            if len(moves)!=2:
                raise ValueError("Missing action")
            actions.extend(moves)
        if not observed:
            raise ValueError("Missing independently recorded state. Use TRACE_INPUT on a reviewed probe.")
        race.step(actions)
    if not race.scores:
        raise ValueError("Replay ended before simulated finish")
    a,b=log["scores"]
    if (a>b)-(a<b) != race.scores[0]-race.scores[1]:
        raise ValueError("Outcome mismatch")
    return dict(turns=race.turn, transitions=race.turn-1, collisions=race.collisions,verdict="PASS")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports",type=Path,nargs="+")
    for report in parser.parse_args().reports:
        print(json.dumps(check(json.loads(report.read_bytes()))))

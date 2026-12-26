"""Read staged local evidence only. Never feed an observed state back to the model."""
import json
from pathlib import Path
import re
import subprocess
import sys
from collections import Counter

HERE = Path(__file__).resolve().parent
OUT = HERE / ".work"
FIELDS = "gold income touch x y hp mines towers lo hi bars knights archers giants nearest reserve".split()
EVENTS = "travel build site repair attempted bought spawned paid demolished exhausted denied hits K A G cap".split()


def read(path):
    data = json.loads(path.read_text())
    data = data.get("response", data)
    return data.get("log", data)


def expected(line):
    state = {}
    def take(pattern, keys):
        match = re.search(pattern, line)
        if match:
            state.update(zip(keys.split(), map(int, match.groups())))
    take(r'g=(\d+) ', "gold")
    take(r'ts=(-?\d+) q=(\d+),(\d+),(\d+) eq=(\d+),(\d+),(\d+)', "touch x y hp ex ey ehp")
    take(r' s=(\d+)/(\d+)/(\d+)/(\d+)', "mines income towers bars")
    take(r' u=(\d+):(\d+),(\d+),(\d+) kd=(-?\d+)', "knights eknights earchers egiants enearest")
    take(r' inc=(\d+) mg=(\d+)', "income reserve")
    take(r' my=(\d+)/(\d+)\((\d+)-(\d+)\)', "mines towers lo hi")
    take(r' k=(\d+)\(min=(-?\d+)', "eknights enearest")
    take(r' (?:es|en)=(\d+)/(\d+)/(\d+)', "emines etowers ebars")
    assert "hp" in state and "eknights" in state
    return state


def replay(path, profile, seat=None):
    data = read(path)
    frames = data["frames"][1:]
    assert all(f["agent"] == i % 2 for i, f in enumerate(frames))
    seed = int(data["game_options"].split("=")[1])
    if seat is None:
        seat = next(i for i in range(2) if "GEO" in frames[i].get("stderr", ""))
    commands = [f["stdout"] for f in frames]
    assert all(len(c.splitlines()) == 2 for c in commands)
    args = [OUT / "replay"] + ([] if profile == "live-Gold" else [profile])
    result = subprocess.check_output(args, text=True, input=f"{seed} {seat}\n"+"\n".join(commands)+"\n")
    geo, *rows, final = result.splitlines()
    actual = [len(frames)//2, *map(int, data["scores"])]
    warnings = [(i//2+1, w) for i, f in enumerate(frames)
                for w in f.get("summary", "").splitlines() if "[WARNING]" in w]
    predicted, states = [], []
    names = [prefix+k for fields in [FIELDS, EVENTS] for prefix in ["", "e"] for k in fields]
    for i, row in enumerate(rows):
        numbers, *messages = row.split("|")
        predicted += [(i+1, w) for w in messages]
        states.append(dict(zip(names, map(int, numbers.split()), strict=True)))
    print(path.stem, profile, seed, seat, "actual", *actual, "pred", final, "warnings",
          len(warnings), len(predicted), "different", sum((Counter(warnings) - Counter(predicted)).values()) + sum((Counter(predicted) - Counter(warnings)).values()))
    first, errors = {}, Counter()
    if "GEO" in frames[seat].get("stderr", ""):
        geometry = frames[seat]["stderr"].splitlines()[0].split()[1:]
        assert geo.split() == geometry and expected(frames[seat]["stderr"])["hp"] == states[0]["hp"]
        errors = Counter()
        first = {}
        damage = 0
        for t, (f, sim) in enumerate(zip(frames[seat::2], states)):
            obs = expected(f["stderr"])
            if t < 12 or not first:
                print(seed,t+1, "q",sim["x"],sim["y"],"enemy",sim["ex"],sim["ey"],"K",sim["knights"],sim["eknights"],"dist",sim["enearest"], "diff", {k:(v,sim[k]) for k,v in obs.items() if sim[k]!=v})
            if t:
                for k in ("hp", "ehp"):
                    damage += obs[k] < prev[k]
                    if obs[k]-prev[k] != sim[k]-states[t-1][k]:
                        errors["damage"] += 1
            prev = obs
            for k, v in obs.items():
                if sim[k] != v:
                    errors[k] += 1
                    first.setdefault(k, (t+1, v, sim[k]))
        print("  states",len(states),"damage",damage,dict(errors),first)
    return actual, list(map(int, final.split())), (Counter(warnings) != Counter(predicted)), states, first, errors


if __name__ == "__main__":
    root = Path(sys.argv[1])
    raw = root / "cr006_raw"
    for profile in sys.argv[2:] or ["before", "live-Gold", "pinned"]:
        for path in sorted([*(root/"cr002/diag").glob("diag_*.json"), *(root/"cr003/diag").glob("trace_*.json")]):
            replay(path, profile)
        entries = json.loads((raw/"manifest.json").read_text())["replays"]
        assert len(entries) == 10
        for row in entries:
            replay(raw/f"{row['game_id']}.json", profile, row["seat"])

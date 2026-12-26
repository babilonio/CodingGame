"""Action and outcome accounting for the disclosed development examples."""
from validate import read, replay
from pathlib import Path
import json
import sys

raw = Path(sys.argv[1]) / "cr006_raw"
for entry in json.loads((raw/"manifest.json").read_text())["replays"]:
    path, seat = raw/f"{entry['game_id']}.json", entry["seat"]
    rows = replay(path, "live-Gold", seat)
    frames = read(path)["frames"][1:]
    for p, prefix in [(seat, ""), (1-seat, "e")]:
        side = frames[p::2]
        actions = [f["stdout"].splitlines()[0] for f in side]
        attempts = [i+1 for i, f in enumerate(side) if f["stdout"].splitlines()[1].strip() != "TRAIN"]
        purchases = [i+1 for i, r in enumerate(rows) if r[prefix+"bought"]]
        def gaps(ts, n):
            return sorted((b-a-1 for a,b in zip([0]+ts,ts+[n+1])), reverse=True)[:3]
        def total(k):
            return sum(r[prefix+k] for r in rows)
        print("seat",p,"wait",actions.count("WAIT"),"build orders",sum(a.startswith("BUILD") for a in actions),
              "attempt turns",len(attempts),gaps(attempts,len(side)),"modeled",gaps(purchases,len(rows)))
        print(" ",{k:total(k) for k in "travel repair attempted bought spawned paid demolished exhausted denied hits K A G".split()},
              "new towers",sum(r[prefix+"build"]==1 for r in rows)-total("repair"))
        print("  income peak",max(r[prefix+"income"] for r in rows),"mines",
              [(i+1,r[prefix+"site"],r[prefix+"cap"]) for i,r in enumerate(rows) if r[prefix+"build"]==0 and r[prefix+"touch"]!=rows[max(i-1,0)][prefix+"touch"]])
        if prefix == "":
            print("  first 30",[(i+1,r["build"],r["site"],r["hp"]) for i,r in enumerate(rows[:30]) if r["build"]>=0])
            print("  last orders",actions[-4:],"sim",[(r["build"],r["income"],r["hp"]) for r in rows[-4:]])

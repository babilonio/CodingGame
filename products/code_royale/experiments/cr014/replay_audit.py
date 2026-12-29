"""Audit local physics on the four archived CR-014 live games, offline."""
import json
from pathlib import Path
import subprocess
from bench import BUILD, HERE, ROOT, digest, verify_identity
from factory.arena import ensure_verified_binary
from products.code_royale import adapter


def run():
    archive = ROOT/"runs/cr014/live"
    binary = ensure_verified_binary(HERE/"replay_audit.cpp",BUILD/"replay_audit")
    live = json.loads((HERE/"live.json").read_text())
    sha = digest(HERE/"candidate.cpp")
    if sha!=live["candidate_sha256"]:
        raise ValueError("unexpected source")
    results = []
    for i, record in enumerate(live["games"]):
        slot = json.loads((archive/f"result{i}.json").read_text())
        r = json.loads(Path(slot["report_path"]).read_text())
        g = r["response"]["log"]
        target = r["original"]
        verify_identity(g,target)
        if (r["sha256"]!=sha or g["game_id"]!=record["replay_id"]
                or adapter.summarize(g,target)!=r["summary"]):
            raise ValueError("replay mismatch")
        data = f"{int(target['options'][5:])} {target['seat']} {record['turns']}\n"
        for frame in g["frames"][1:]:
            a,b = frame["stdout"].splitlines()[:2]
            data += f"{a}\n{b}\n"
        rows = subprocess.check_output([binary],input=data,text=True).splitlines()
        result = dict(pair=record["pair"],profiles={})
        for name, row in zip(("gold","converged","drift_a","drift_b"),rows,strict=True):
            turns, matches, first, warnings, own, enemy, done = map(int,row.split())
            same = bool(done and (turns,own,enemy)==(record["turns"],record["own_hp"],record["enemy_hp"]))
            result["profiles"][name] = dict(turns=turns,matched=matches,first_difference=first or None,
                                             warnings=warnings,own_hp=own,enemy_hp=enemy,exact_end=same)
        results.append(result)
        print(record["pair"], result["profiles"]["gold"],flush=True)
    (HERE/"replay_audit.json").write_text(json.dumps(results,indent=2)+"\n")


if __name__=="__main__":
    run()

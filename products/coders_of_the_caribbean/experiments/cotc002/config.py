"""Reconstruct the frozen Silver gates and outcomes-balanced diagnostic screen."""
import json

from factory import paired
from factory.runner import digest
from .matches import BASE, CANDIDATE, DIRECTORY
from .parity import LIVE


def read(path):
    return json.loads(path.read_bytes())


def live_plan():
    logs = [read(LIVE / (gid + ".json")) for gid in sorted(read(LIVE / "battles.json"), reverse=True)]
    pairs = []
    seen = set()
    for size, seat, win in ((3, 0, False), (3, 1, False), (2, 1, False), (1, 0, False),
                            (1, 1, True), (2, 0, True), (3, 0, True), (3, 1, True)):
        for log in logs:
            opp, = [a for a in log["agents"] if not a.get("me")]
            if opp["index"] == seat or opp["agent_id"] in seen:
                continue
            if f"shipsPerPlayer={size}" not in log["game_options"].splitlines():
                continue
            if any(f.get("referee") or f.get("error") for f in log["frames"]):
                continue
            a, b = log["scores"][seat], log["scores"][1-seat]
            if a == b or (a > b) != win:
                continue
            pairs.append(dict(game_id=log["game_id"], seat=seat, opponent=opp["agent_id"],
                              options=log["game_options"], scores=log["scores"]))
            seen.add(opp["agent_id"])
            break
        else:
            raise ValueError("Incomplete panel")
    plan = dict(rules=read(LIVE / "Silver.json")["env_fingerprint"],
                baseline_sha256=digest(BASE.read_bytes()), candidate_sha256=digest(CANDIDATE.read_bytes()),
                min_pairs=8, min_gain=.125, pairs=pairs)
    paired._check_plan(plan)
    return plan


def gates(plan):
    result = []
    for key, kind, files in (
        ("strategy", "verify", []), ("sanitizer", "sanitizer", []),
        ("parity", "custom", ["physics.cpp", "parity.py", "../../arena/Bridge.java",
                               "../../arena/referee.py"]),
        ("latency", "latency", ["latency.py", "../../scenarios.py", "../../contracts.py"]),
        ("matrix", "offline_matrix", ["arena_spec.json", "panel.cpp", "matches.py", "qualify.py",
                                      "test_protocol.py", "../../contracts.py", "../../arena/referee.py",
                                      "../../arena/Bridge.java", "../../arena/matches.py",
                                      "../cotc001/candidate.cpp"]),
        ("paired", "live_paired", []),
    ):
        module = "qualify" if key == "matrix" else key
        item = dict(gate_id=key, kind=kind, required=True,
                    runner=f"{__package__}.{module}" if files else "factory.job")
        if files:
            parts = {name: digest((DIRECTORY / name).read_bytes()) for name in files}
            item["config_sha256"] = digest(json.dumps(parts, sort_keys=True).encode())
        elif key == "paired":
            item["config_sha256"] = digest(json.dumps(plan, sort_keys=True).encode())
        result.append(item)
    return dict(manifest_version=1, env_fingerprint=plan["rules"], gates=result)

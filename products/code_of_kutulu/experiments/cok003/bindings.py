"""Deterministically reconstruct the pre-play plan and offline gate configuration."""

import json
from collections import Counter

from factory.runner import digest

from . import panel, splits
from .fixtures import HERE, RUNS, logs

JOB = "job-1798752875133375833-b9c60dc1"
BASE_COMMIT = "42223230139304153e1584320bb744fce2d2dc9d"
RULES = "Bronze:3afc7c32bb34967000dd2c330404fed1cd6790380ff50fb34d0eeae8dc2845c2"
PLAN = RUNS / "COK-003.plan.json"
GATES = HERE / "gates.json"
BOSS = 1957340


def plan():
    counts = Counter(
        a["agent_id"]
        for _, league, _, log in logs()
        if league == "Bronze"
        for a in log["agents"]
        if not a.get("me") and a["agent_id"] != BOSS
    )
    rivals = [i for i, n in counts.most_common(6)]
    pairs = []
    for i, seed in enumerate(splits.verify()[0]["live-03"]):
        round_id = i // 2
        # Six boss trios and six peer trios, rotating opponent positions.
        ids = [rivals[round_id], rivals[(round_id + 1) % 6]]
        if i % 2:
            ids.append(rivals[(round_id + 3) % 6])
        else:
            ids.insert(round_id % 3, BOSS)
        pairs.append(
            {
                "game_id": 903000001 + i,
                "mode": "match",
                "options": f"seed={seed}",
                "seat": 0,
                "opponents": ids,
                "scores": [0.0] * 4,
            }
        )
    # Keep both role orders equally represented in the boss and peer strata.
    for i in (2, 6, 10):
        pairs[i], pairs[i + 1] = pairs[i + 1], pairs[i]
    return {
        "rules": RULES,
        "baseline_sha256": digest(panel.BASE.read_bytes()),
        "candidate_sha256": digest(panel.CAND.read_bytes()),
        "min_pairs": 12,
        "min_gain": 0.125,
        "pairs": pairs,
    }


def binding(*files):
    return digest(json.dumps([digest(p.read_bytes()) for p in files]).encode())


def gates():
    items = []

    def add(name, kind, runner, sha=None):
        entry = {"gate_id": name, "kind": kind, "runner": runner, "required": True}
        if sha:
            entry["config_sha256"] = sha
        items.append(entry)

    module = "products.code_of_kutulu.experiments.cok003."
    shared = [
        panel.CAND,
        HERE / "fixtures.py",
        HERE / "referee.cpp",
        HERE / "rivals.hpp",
        HERE / "panel.py",
        HERE.parents[1] / "adapter.py",
        HERE / "splits.py",
        splits.SPLITS,
    ]
    add("strategy", "verify", "factory.job verify --count 5000")
    add(
        "sanitizer",
        "sanitizer",
        "factory.job verify --count 5000 --sanitize --sanitize-count 1000",
    )
    add(
        "latency",
        "latency",
        module + "latency",
        binding(*shared, HERE / "latency.py", HERE / "oracle.py"),
    )
    add(
        "bronze-parity",
        "custom",
        module + "parity",
        binding(
            *shared,
            HERE / "parity.py",
            HERE / "oracle.py",
            HERE / "Oracle.java",
            panel.BASE,
        ),
    )
    add(
        "development-03",
        "offline_matrix",
        module + "panel development-03",
        binding(*shared, panel.BASE),
    )
    add(
        "qualification",
        "offline_matrix",
        module + "qualify --review <independent approval>",
        binding(*shared, HERE / "qualify.py", panel.BASE),
    )
    add(
        "live-paired",
        "live_paired",
        "factory.job run-plan --work-plan <copy> (12 Bronze pairs)",
        digest(PLAN.read_bytes()),
    )
    return {"manifest_version": 1, "env_fingerprint": RULES, "gates": items}

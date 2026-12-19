"""Measure delivery outcomes in verified, paired Silver replays. No online calls."""

import argparse
import json
from pathlib import Path
import re

from factory.paired import evaluate
from factory.runner import digest
from .. import adapter


def traffic(log, seat):
    """Count referee-confirmed transfers and per-worker consecutive blocked turns."""
    counts = dict(
        blocked=0, longest=0, drops=0, items=0, harvested=0, planted=0, trained=0, other_failures=0
    )
    prefix = f"${seat}: "
    streaks = {}
    frames = log["frames"]
    for i in range(1, len(frames), 2):
        blocked = set()
        for frame in frames[i : i + 2]:
            for line in frame.get("summary", "").splitlines():
                if not line.startswith(prefix):
                    continue
                event = line[len(prefix) :]
                if event.startswith("[failed]"):
                    if "target blocked" in event:
                        worker = re.search(r"troll (\d+)\b", event)
                        if not worker or worker[1] in blocked:
                            raise ValueError("Invalid blocked move in log")
                        blocked.add(worker[1])
                    else:
                        counts["other_failures"] += 1
                elif " dropped " in event:
                    drop = re.fullmatch(r"troll \d+ dropped (\d+) items? to the shack", event)
                    if not drop:
                        raise ValueError("Unknown DROP summary")
                    counts["drops"] += 1
                    counts["items"] += int(drop[1])
                elif " harvested " in event:
                    counts["harvested"] += 1
                elif " planted " in event:
                    counts["planted"] += 1
                elif event == "trained a troll":
                    counts["trained"] += 1
        counts["blocked"] += len(blocked)
        streaks = {uid: streaks.get(uid, 0) + 1 for uid in blocked}
        counts["longest"] = max([counts["longest"], *streaks.values()])
    return counts


def report(plan):
    result = evaluate(adapter, plan)
    if result.get("complete") != len(plan["pairs"]) or result["verdict"] == "INCONCLUSIVE":
        raise ValueError("Incomplete paired evidence")
    for row, pair in zip(result["pairs"], plan["pairs"], strict=True):
        commands = []
        for role in ("baseline", "candidate"):
            raw = Path(pair[role]).read_bytes()
            if digest(raw) != row[role]["report_sha256"]:
                raise ValueError("Replay changed after validation")
            log = json.loads(raw)["response"]["log"]
            row[role]["traffic"] = traffic(log, row["seat"])
            commands.append(
                [frame["stdout"] for frame in log["frames"] if frame.get("agent") == row["seat"]]
            )
        row["first_changed_order"] = next(
            (i for i, (before, after) in enumerate(zip(*commands), 1) if before != after), None
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    print(json.dumps(report(json.loads(parser.parse_args().manifest.read_bytes())), indent=2))

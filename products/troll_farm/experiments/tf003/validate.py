"""Offline, exact command replay. Supply the staged sharpen_raw directory."""
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def load(raw):
    for line in Path(__file__).with_name("evidence.sha256").read_text().splitlines():
        digest, name = line.split()
        data = (raw / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        if name != "manifest.json":
            yield json.loads(data)


def commands(game):
    frames = game["frames"][1:]
    assert all(f["agent"] == i % 2 for i, f in enumerate(frames))
    return game["game_options"][5:] + "\n" + "".join(f["stdout"] + "\n" for f in frames)


def check(game, binary):
    frames = game["frames"][1:]
    result = subprocess.check_output(binary, text=True, input=commands(game))
    turns = result.split(".\n")[:-1]
    seat, = [a["index"] for a in game["agents"] if a.get("me")]
    runs = {}
    longest = {}
    first = None
    events = moves = blocks = fails = transfers = 0
    prev = []
    details = []
    for t, turn in enumerate(turns, 1):
        header, *actual = turn.splitlines()
        scores = header.split()
        expected = [line for f in frames[2*t-2:2*t] for line in f.get("summary", "").splitlines()]
        if sorted(actual) != sorted(expected):
            print(game["game_id"], "mismatch", t, header, collections.Counter(actual)-collections.Counter(expected),
                  collections.Counter(expected)-collections.Counter(actual))
            return False
        events += len(actual)
        now = [tuple(map(int, x.split(","))) for x in scores[5:]]
        stationary = set(range(len(prev)))
        blocked = set()
        for event in actual:
            fails += "[failed]" in event
            transfers += any(v in event for v in (" dropped ", " picked ", " harvested ", " collected ", " planted "))
            match = re.search(r"troll (\d+) moved to \((\d+), (\d+)\)", event)
            if match:
                uid, x, y = map(int, match.groups())
                assert now[uid][:2] == (x, y)
                stationary.discard(uid)
                moves += 1
            if "target blocked" in event:
                blocks += 1
                if event.startswith(f"${seat}:"):
                    uid = int(event.split()[3])
                    blocked.add(uid)
                    if uid not in runs:
                        runs[uid] = t
                    record = (t-runs[uid]+1, runs[uid], t, now[uid])
                    longest[uid] = max(longest.get(uid, (0,)), record)
            if event.startswith(f"${seat}:") and " dropped " in event and not first:
                first = t
        assert all(now[i][:2] == prev[i][:2] for i in stationary)
        runs = {i: runs[i] for i in blocked}
        prev = now
        if game["game_id"] == 947680330 and (t in (137, 138) or t >= 150):
            details.append((t, *map(int, scores[:5])))
    assert len(turns)*2 == len(frames) and scores[2] == "1"
    assert list(map(int, scores[:2])) == game["scores"]
    print(game["game_id"], len(turns), events, moves, blocks, fails, transfers, scores[:2], first, longest)
    if game["game_id"] == 947679002:
        assert longest[4][:3] == (204, 24, 227) and longest[4][3][2] == 0
        assert longest[3][:3] == (192, 26, 217) and longest[3][3][2] == 2
    if game["game_id"] == 947679932:
        assert longest[5][:3] == (98, 37, 134)
        assert sum("troll 5 can't move to (10, 2)" in frames[2*t-1]["summary"]
                   for t in range(37, 135)) == 55
        assert sum("troll 5 can't move to (9, 3)" in frames[2*t-1]["summary"]
                   for t in range(37, 135)) == 43
    if game["game_id"] == 948895745:
        assert longest[2][:3] == (87, 2, 88) and first == 93
    if details:
        print(details)
        assert details[:2] == [(137, 78, 85, 0, 2, 0), (138, 78, 62, 0, 2, 0)]
        assert details[3:5] == [(151, 82, 66, 0, 1, 17), (152, 82, 66, 0, 0, 16)]
        edited = commands(game).splitlines()
        assert edited[276].endswith(";TRAIN 1 2 3 0")
        edited[276] = edited[276].removesuffix(";TRAIN 1 2 3 0")
        alt = subprocess.check_output(binary, text=True, input="\n".join(edited)+"\n")
        assert alt.split(".\n")[-2].split()[:3] == ["82", "91", "1"]
    return True


if __name__ == "__main__":
    assert sum(check(g, sys.argv[2:]) for g in load(Path(sys.argv[1]))) == 10

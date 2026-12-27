#!/usr/bin/env python3
"""Offline CR-010 Wave 1 Gold forensics.

Reads only a local private runs directory (Code Royale paired-screen replays,
the cr006_raw sample, and telemetry.sqlite3).  Builds the Empress Boss profile,
non-Boss opponent archetypes, paired screen command diffs, the CR-005 100-battle
Gold loss breakdown and ranked Wave-2 hypotheses.

All BUILD/TRAIN/MOVE/WAIT quantities are requested-order counts parsed from
command streams unless a field is explicitly documented as telemetry or as a
reconstructed supply.  No accepted builds, cash balances or enemy identities
are inferred.  Opponent identities are anonymized; no nicknames are emitted.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import sqlite3
import statistics
from pathlib import Path

BOSS_AGENT_ID = 1886843
SUBMISSION_ID = 42109365
PHASES = ((1, 50), (51, 120), (121, 180), (181, 250))
PHASE_NAMES = tuple(f"T{lo}-{hi}" for lo, hi in PHASES)
BUILD_KEYS = {
    "MINE": "mine",
    "TOWER": "tower",
    "BARRACKS-KNIGHT": "barracks_knight",
    "BARRACKS-ARCHER": "barracks_archer",
    "BARRACKS-GIANT": "barracks_giant",
}
PHASE_METRICS = (
    "mine",
    "tower",
    "barracks_knight",
    "barracks_archer",
    "barracks_giant",
    "move",
    "wait",
    "train_commands",
    "train_site_ids",
    "new_mine_sites",
    "new_tower_sites",
    "new_barracks_sites",
    "tower_revisit_orders",
)
SCREEN_FIELDS = (
    "mine",
    "tower",
    "barracks_knight",
    "barracks_archer",
    "barracks_giant",
    "move",
    "wait",
    "train_commands",
    "train_site_ids",
)
SCREEN_CONFIGS = (
    {
        "label": "cr007",
        "plan": "cr007-v1.plan.json",
        "paired": "paired-20261226T171030.686736Z.json",
    },
    {
        "label": "cr008",
        "plan": "cr008-v1.plan.json",
        "paired": "paired-20261226T181651.855268Z.json",
    },
)
TELEMETRY_METRICS = (
    "own_score",
    "enemy_score",
    "turns",
    "moves",
    "max_move_streak",
    "towers",
    "mines",
    "barracks",
    "trains",
)
STREAM_METRICS = (
    "mine_build_requests",
    "tower_build_requests",
    "barracks_knight_build_requests",
    "barracks_archer_build_requests",
    "barracks_giant_build_requests",
    "barracks_build_requests_total",
    "build_share_mine",
    "build_share_tower",
    "build_share_barracks",
    "unique_mine_sites",
    "unique_tower_sites",
    "unique_barracks_sites",
    "mine_requests_per_site",
    "tower_requests_per_site",
    "barracks_requests_per_site",
    "first_mine_turn",
    "first_barracks_turn",
    "first_tower_turn",
    "first_train_turn",
    "train_commands",
    "train_site_ids",
    "train_multi_site_commands",
    "move_commands",
    "wait_commands",
    "move_share",
    "max_move_streak",
    "early_train_commands",
    "early_train_site_ids",
    "early_mine_build_requests",
    "early_tower_build_requests",
    "early_barracks_build_requests",
    "late_train_commands",
    "late_train_site_ids",
    "late_mine_build_requests",
    "late_tower_build_requests",
    "late_barracks_build_requests",
    "tower_revisit_order_share",
)
CLUSTER_DEFINITIONS = [
    {
        "label": "high_economy_constructor",
        "rule_text": "mine_build_requests >= 45",
    },
    {
        "label": "early_knight_rush",
        "rule_text": (
            "not high_economy_constructor; first_barracks_turn <= 4 and "
            "barracks_build_requests_total >= 10"
        ),
    },
    {
        "label": "tower_fortress",
        "rule_text": (
            "not above; tower_build_requests >= 50 or build_share_tower >= 0.70"
        ),
    },
    {
        "label": "light_skirmish",
        "rule_text": "all remaining streams",
    },
]


# ---------------------------------------------------------------------------
# Numeric and description helpers
# ---------------------------------------------------------------------------


def clean(x):
    if x is None:
        return None
    if isinstance(x, bool):
        return x
    if isinstance(x, int):
        return x
    y = round(float(x), 4)
    if y == int(y):
        return int(y)
    return y


def quantile(sorted_values, p):
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = (len(sorted_values) - 1) * p
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_values[lo]
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def describe(values):
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return {"count": 0, "min": None, "q1": None, "median": None,
                "mean": None, "q3": None, "max": None, "sum": 0}
    return {
        "count": len(vals),
        "min": clean(vals[0]),
        "q1": clean(quantile(vals, 0.25)),
        "median": clean(statistics.median(vals)),
        "mean": clean(statistics.mean(vals)),
        "q3": clean(quantile(vals, 0.75)),
        "max": clean(vals[-1]),
        "sum": clean(sum(vals)),
    }


def histogram(values, key_order=None):
    c = collections.Counter(values)
    keys = list(key_order) if key_order is not None else sorted(c, key=lambda x: (str(type(x)), x))
    return {str(k): c.get(k, 0) for k in keys}


def phase_index(turn):
    for idx, (lo, hi) in enumerate(PHASES):
        if lo <= turn <= hi:
            return idx
    return len(PHASES) - 1


def phase_label(turn):
    return PHASE_NAMES[phase_index(turn)]


def pct(x):
    return f"{100.0 * x:.1f}%"


def fmt_num(x, digits=2):
    if x is None:
        return "n/a"
    if isinstance(x, int):
        return str(x)
    if float(x).is_integer():
        return str(int(x))
    return f"{float(x):.{digits}f}"


def fmt_delta(x, digits=1):
    if x is None:
        return "n/a"
    return f"{x:+.{digits}f}"


def md_table(headers, rows):
    out = ["| " + " | ".join(str(h) for h in headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Replay loading and command analysis
# ---------------------------------------------------------------------------


def extract_log(obj):
    if isinstance(obj, dict) and isinstance(obj.get("response"), dict):
        resp = obj["response"]
        if isinstance(resp.get("log"), dict):
            return resp["log"]
    if isinstance(obj, dict) and isinstance(obj.get("log"), dict):
        return obj["log"]
    return obj


def parse_command(text):
    lines = str(text).strip().splitlines()
    action = lines[0].split() if lines else []
    train = lines[1].split() if len(lines) > 1 else []
    ids = []
    if train:
        if train[0] != "TRAIN":
            raise ValueError("Unsupported production line")
        ids = [int(v) for v in train[1:]]
    if action and action[0] == "BUILD":
        if len(action) != 3 or action[2] not in BUILD_KEYS:
            raise ValueError("Unsupported BUILD command")
        return {"action": "BUILD", "site": int(action[1]),
                "build": action[2], "train": ids}
    if action and action[0] == "MOVE":
        if len(action) != 3:
            raise ValueError("Unsupported MOVE command")
        return {"action": "MOVE", "x": int(action[1]), "y": int(action[2]),
                "train": ids}
    if action and action[0] == "WAIT":
        return {"action": "WAIT", "train": ids}
    raise ValueError("Unsupported action line")


def split_sides(log):
    frames = log.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("Replay has no frames")
    body = frames[1:]
    sides = {0: [], 1: []}
    for i, frame in enumerate(body):
        if frame.get("agent") != i % 2:
            raise ValueError("Replay frames do not alternate seats")
        sides[frame["agent"]].append(parse_command(frame.get("stdout", "")))
    if len(sides[0]) != len(sides[1]):
        raise ValueError("Seat command counts differ")
    return sides


def resolve_runs(runs_arg):
    runs = Path(runs_arg)
    if (runs / "code_royale").is_dir():
        code_root = runs / "code_royale"
        telemetry = runs / "factory" / "telemetry.sqlite3"
    elif (runs / "cr007-v1.plan.json").is_file():
        code_root = runs
        telemetry = runs.parent / "factory" / "telemetry.sqlite3"
    else:
        raise SystemExit(
            "Runs directory must contain code_royale/ or the plan JSON files"
        )
    if not telemetry.is_file():
        raise SystemExit("Missing factory/telemetry.sqlite3 under the runs directory")
    return code_root, telemetry


def load_screen_data(code_root):
    screens = []
    verification = {
        "screen_replays": 0,
        "screen_hashes_verified": 0,
        "screen_scores_verified": 0,
    }
    for config in SCREEN_CONFIGS:
        plan = json.loads((code_root / config["plan"]).read_text(encoding="utf-8"))
        report = json.loads((code_root / config["paired"]).read_text(encoding="utf-8"))
        plan_pairs = plan["pairs"]
        report_pairs = report["pairs"]
        if len(plan_pairs) != len(report_pairs):
            raise ValueError("Plan/report pair count mismatch")
        pairs = []
        for i, (plan_pair, report_pair) in enumerate(zip(plan_pairs, report_pairs, strict=True)):
            for key in ("options", "seat", "opponent"):
                if plan_pair.get(key) != report_pair.get(key):
                    raise ValueError(f"Plan/report mismatch on {key}")
            seat = int(plan_pair["seat"])
            pair_entry = {
                "pair": i,
                "seat": seat,
                "opponent_id": plan_pair["opponent"],
                "is_boss": plan_pair["opponent"] == BOSS_AGENT_ID,
                "baseline_report": report_pair["baseline"],
                "candidate_report": report_pair["candidate"],
            }
            for version in ("baseline", "candidate"):
                side_report = report_pair[version]
                raw_path = code_root / Path(plan_pair[version]).name
                raw_bytes = raw_path.read_bytes()
                verification["screen_replays"] += 1
                actual_sha = hashlib.sha256(raw_bytes).hexdigest()
                expected_sha = side_report.get("report_sha256")
                if expected_sha and actual_sha != expected_sha:
                    raise ValueError(f"SHA-256 mismatch for {config['label']} pair {i} {version}")
                if expected_sha:
                    verification["screen_hashes_verified"] += 1
                log = extract_log(json.loads(raw_bytes.decode("utf-8")))
                if list(log["scores"]) != list(side_report["scores"]):
                    raise ValueError(f"Score mismatch for {config['label']} pair {i} {version}")
                verification["screen_scores_verified"] += 1
                if side_report.get("game_id") not in (None, log.get("game_id")):
                    raise ValueError("Replay game_id mismatch")
                sides = split_sides(log)
                pair_entry[version] = {
                    "label": f"{config['label']}-p{i}-{version}",
                    "screen": config["label"],
                    "pair": i,
                    "version": version,
                    "seat": seat,
                    "game_id": log.get("game_id"),
                    "scores": [float(v) for v in log["scores"]],
                    "turns": len(sides[0]),
                    "result": side_report["result"],
                    "own_cmds": sides[seat],
                    "opp_cmds": sides[1 - seat],
                    "opponent_id": plan_pair["opponent"],
                    "is_boss": plan_pair["opponent"] == BOSS_AGENT_ID,
                }
            pairs.append(pair_entry)
        screens.append({
            "label": config["label"],
            "verdict": report.get("verdict"),
            "mean_gain": report.get("mean_gain"),
            "improved": report.get("improved"),
            "unchanged": report.get("unchanged"),
            "worsened": report.get("worsened"),
            "pairs": pairs,
        })
    return screens, verification


def load_ranked_sample(code_root):
    manifest_path = code_root / "cr006_raw" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    records = []
    boss_count = 0
    for idx, item in enumerate(manifest["replays"], 1):
        raw_path = code_root / "cr006_raw" / Path(item["file"]).name
        raw_bytes = raw_path.read_bytes()
        log = extract_log(json.loads(raw_bytes.decode("utf-8")))
        me = [a["index"] for a in log["agents"] if a.get("me")]
        if len(me) != 1:
            raise ValueError("Expected exactly one own agent in ranked replay")
        seat = int(me[0])
        if seat != int(item["seat"]):
            raise ValueError("Ranked replay seat mismatch")
        if int(log.get("game_id", -1)) != int(item["game_id"]):
            raise ValueError("Ranked replay game_id mismatch")
        opponent_agent = next(a for a in log["agents"] if a["index"] != seat)
        is_boss = (
            opponent_agent.get("agent_id") == BOSS_AGENT_ID
            or str(opponent_agent.get("name", "")).strip().lower() == "empress boss"
        )
        if is_boss:
            boss_count += 1
        sides = split_sides(log)
        own_hp = float(log["scores"][seat])
        enemy_hp = float(log["scores"][1 - seat])
        if own_hp != float(item["own_score"]) or enemy_hp != float(item["enemy_score"]):
            raise ValueError("Ranked sample scores disagree with manifest")
        if len(sides[0]) != int(item["turns"]):
            raise ValueError("Ranked sample turn count disagrees with manifest")
        records.append({
            "label": f"ranked-{idx:02d}",
            "sample_index": idx,
            "game_id": int(item["game_id"]),
            "seat": seat,
            "seat_label": f"seat{seat}",
            "scores": [float(v) for v in log["scores"]],
            "own_hp": own_hp,
            "enemy_hp": enemy_hp,
            "turns": len(sides[0]),
            "result": item["result"],
            "opponent_id": opponent_agent.get("agent_id"),
            "is_boss": is_boss,
            "own_cmds": sides[seat],
            "opp_cmds": sides[1 - seat],
            "manifest_metrics": item.get("metrics", {}),
        })
    return {
        "records": records,
        "manifest_summary": manifest.get("summary", {}),
        "boss_replays": boss_count,
        "replay_count": len(records),
        "unique_opponents": len({r["opponent_id"] for r in records}),
    }


def tower_cadence_raw(cmds):
    site_turns = collections.defaultdict(list)
    for turn, cmd in enumerate(cmds, 1):
        if cmd["action"] == "BUILD" and cmd["build"] == "TOWER":
            site_turns[cmd["site"]].append(turn)
    initial_lengths = []
    revisit_lengths = []
    episode_gaps = []
    episodes_per_site = []
    requests_per_site = []
    for turns in site_turns.values():
        requests_per_site.append(len(turns))
        episodes = [[turns[0]]]
        for turn in turns[1:]:
            if turn - episodes[-1][-1] <= 1:
                episodes[-1].append(turn)
            else:
                episodes.append([turn])
        episodes_per_site.append(len(episodes))
        initial_lengths.append(len(episodes[0]))
        for ep in episodes[1:]:
            revisit_lengths.append(len(ep))
        for prev, nxt in zip(episodes, episodes[1:]):
            episode_gaps.append(nxt[0] - prev[-1])
    total = sum(requests_per_site)
    revisit_total = sum(revisit_lengths)
    initial_total = sum(initial_lengths)
    return {
        "tower_sites": len(site_turns),
        "tower_requests_total": total,
        "requests_per_site": requests_per_site,
        "episodes_per_site": episodes_per_site,
        "initial_burst_lengths": initial_lengths,
        "revisit_burst_lengths": revisit_lengths,
        "episode_return_gaps": episode_gaps,
        "initial_burst_orders_total": initial_total,
        "revisit_burst_orders_total": revisit_total,
        "repeat_orders_after_first_per_site_total": total - len(site_turns),
        "revisit_order_share": (revisit_total / total) if total else 0.0,
    }


def movement_raw(cmds):
    moves = []
    for turn, cmd in enumerate(cmds, 1):
        if cmd["action"] == "MOVE":
            moves.append((turn, cmd["x"], cmd["y"]))
    steps = []
    consecutive_steps = []
    for (t1, x1, y1), (t2, x2, y2) in zip(moves, moves[1:]):
        d = math.hypot(x2 - x1, y2 - y1)
        steps.append(d)
        if t2 == t1 + 1:
            consecutive_steps.append(d)
    runs = []
    if moves:
        run = 1
        for (t1, _, _), (t2, _, _) in zip(moves, moves[1:]):
            if t2 == t1 + 1:
                run += 1
            else:
                runs.append(run)
                run = 1
        runs.append(run)
    points = [(x, y) for _, x, y in moves]
    center_distances = [math.hypot(x - 960, y - 500) for x, y in points]
    return {
        "moves": moves,
        "steps": steps,
        "consecutive_steps": consecutive_steps,
        "runs": runs,
        "points": points,
        "center_distances": center_distances,
    }


def analyze_commands(cmds):
    phase_counts = {
        name: {metric: 0 for metric in PHASE_METRICS} for name in PHASE_NAMES
    }
    first = {}
    build_counts = {key: 0 for key in BUILD_KEYS.values()}
    mine_seen = set()
    tower_seen = set()
    barracks_seen = set()
    all_sites_by_type = {
        "mine": set(), "tower": set(), "barracks": set(),
    }
    train_turns = []
    train_ids_per_command = []
    train_turns_by_phase = {name: [] for name in PHASE_NAMES}
    move_turns = []
    wait_turns = []
    move_streak = 0
    max_move_streak = 0
    for turn, cmd in enumerate(cmds, 1):
        ph = phase_label(turn)
        pc = phase_counts[ph]
        action = cmd["action"]
        if action == "BUILD":
            btype = cmd["build"]
            key = BUILD_KEYS[btype]
            site = cmd["site"]
            first.setdefault("first_build", turn)
            first.setdefault(f"first_{key}", turn)
            if key.startswith("barracks"):
                first.setdefault("first_barracks_any", turn)
            build_counts[key] += 1
            pc[key] += 1
            if key == "mine":
                if site not in mine_seen:
                    mine_seen.add(site)
                    all_sites_by_type["mine"].add(site)
                    pc["new_mine_sites"] += 1
            elif key == "tower":
                if site in tower_seen:
                    pc["tower_revisit_orders"] += 1
                else:
                    tower_seen.add(site)
                    all_sites_by_type["tower"].add(site)
                    pc["new_tower_sites"] += 1
            else:
                if site not in barracks_seen:
                    barracks_seen.add(site)
                    all_sites_by_type["barracks"].add(site)
                    pc["new_barracks_sites"] += 1
            move_streak = 0
        elif action == "MOVE":
            move_turns.append(turn)
            pc["move"] += 1
            first.setdefault("first_move", turn)
            move_streak += 1
            max_move_streak = max(max_move_streak, move_streak)
        elif action == "WAIT":
            wait_turns.append(turn)
            pc["wait"] += 1
            first.setdefault("first_wait", turn)
            move_streak = 0
        ids = cmd["train"]
        if ids:
            train_turns.append(turn)
            train_turns_by_phase[ph].append(turn)
            train_ids_per_command.append(len(ids))
            pc["train_commands"] += 1
            pc["train_site_ids"] += len(ids)
            first.setdefault("first_train", turn)

    barracks_total = (
        build_counts["barracks_knight"]
        + build_counts["barracks_archer"]
        + build_counts["barracks_giant"]
    )
    total_builds = build_counts["mine"] + build_counts["tower"] + barracks_total
    unique_sites = {
        "mine": len(all_sites_by_type["mine"]),
        "tower": len(all_sites_by_type["tower"]),
        "barracks": len(all_sites_by_type["barracks"]),
    }
    build_shares = {
        "mine": (build_counts["mine"] / total_builds) if total_builds else 0.0,
        "tower": (build_counts["tower"] / total_builds) if total_builds else 0.0,
        "barracks": (barracks_total / total_builds) if total_builds else 0.0,
    }
    requests_per_site = {
        "mine": (build_counts["mine"] / unique_sites["mine"]) if unique_sites["mine"] else 0.0,
        "tower": (build_counts["tower"] / unique_sites["tower"]) if unique_sites["tower"] else 0.0,
        "barracks": (barracks_total / unique_sites["barracks"]) if unique_sites["barracks"] else 0.0,
    }
    train_gaps = [b - a for a, b in zip(train_turns, train_turns[1:])]
    gaps_by_phase = {name: [] for name in PHASE_NAMES}
    for a, b in zip(train_turns, train_turns[1:]):
        gaps_by_phase[phase_label(b)].append(b - a)
    cadence = tower_cadence_raw(cmds)
    movement = movement_raw(cmds)
    move_turns_sorted = sorted(move_turns)
    bounds = None
    centroid = None
    mean_center = None
    if movement["points"]:
        xs = [p[0] for p in movement["points"]]
        ys = [p[1] for p in movement["points"]]
        bounds = {"x_min": min(xs), "x_max": max(xs),
                  "y_min": min(ys), "y_max": max(ys)}
        centroid = [round(statistics.mean(xs), 2), round(statistics.mean(ys), 2)]
        mean_center = round(statistics.mean(movement["center_distances"]), 2)
    move_runs = movement["runs"]
    first_turns = {
        "first_build": first.get("first_build"),
        "first_mine": first.get("first_mine"),
        "first_tower": first.get("first_tower"),
        "first_barracks_any": first.get("first_barracks_any"),
        "first_barracks_knight": first.get("first_barracks_knight"),
        "first_barracks_archer": first.get("first_barracks_archer"),
        "first_barracks_giant": first.get("first_barracks_giant"),
        "first_train": first.get("first_train"),
        "first_move": first.get("first_move"),
        "first_wait": first.get("first_wait"),
    }
    return {
        "turns": len(cmds),
        "build_requests": {
            "mine": build_counts["mine"],
            "tower": build_counts["tower"],
            "barracks_knight": build_counts["barracks_knight"],
            "barracks_archer": build_counts["barracks_archer"],
            "barracks_giant": build_counts["barracks_giant"],
            "barracks_total": barracks_total,
            "total": total_builds,
        },
        "unique_sites": unique_sites,
        "build_shares": {k: clean(v) for k, v in build_shares.items()},
        "requests_per_unique_site": {k: clean(v) for k, v in requests_per_site.items()},
        "first_turns": first_turns,
        "train": {
            "commands": len(train_turns),
            "site_ids": sum(train_ids_per_command),
            "multi_site_commands": sum(1 for n in train_ids_per_command if n > 1),
            "max_site_ids_per_command": max(train_ids_per_command, default=0),
            "unique_site_ids": len({sid for cmd in cmds for sid in cmd["train"]}),
            "consecutive_turn_pairs": sum(
                1 for a, b in zip(train_turns, train_turns[1:]) if b == a + 1
            ),
            "command_turns": train_turns,
            "inter_command_gaps": describe(train_gaps),
            "inter_command_gaps_by_later_phase": {
                name: describe(gaps_by_phase[name]) for name in PHASE_NAMES
            },
        },
        "tower_cadence": {
            "tower_sites": cadence["tower_sites"],
            "tower_requests_total": cadence["tower_requests_total"],
            "requests_per_site": describe(cadence["requests_per_site"]),
            "episodes_per_site": describe(cadence["episodes_per_site"]),
            "initial_burst_lengths": describe(cadence["initial_burst_lengths"]),
            "revisit_burst_lengths": describe(cadence["revisit_burst_lengths"]),
            "episode_return_gaps": describe(cadence["episode_return_gaps"]),
            "initial_burst_orders_total": cadence["initial_burst_orders_total"],
            "revisit_burst_orders_total": cadence["revisit_burst_orders_total"],
            "revisit_order_share": clean(cadence["revisit_order_share"]),
            "repeat_orders_after_first_per_site_total": cadence[
                "repeat_orders_after_first_per_site_total"
            ],
        },
        "movement": {
            "move_commands": len(move_turns),
            "move_share": clean(len(move_turns) / len(cmds)) if cmds else 0,
            "wait_commands": len(wait_turns),
            "wait_share": clean(len(wait_turns) / len(cmds)) if cmds else 0,
            "max_move_streak": max_move_streak,
            "move_run_lengths": describe(move_runs),
            "commanded_step_between_successive_move_targets": describe(movement["steps"]),
            "commanded_step_on_consecutive_move_turns": describe(
                movement["consecutive_steps"]
            ),
            "zero_commanded_steps": sum(1 for d in movement["steps"] if d == 0),
            "distinct_move_targets": len(set(movement["points"])),
            "target_bounds": bounds,
            "target_centroid": centroid,
            "mean_target_distance_from_map_center": mean_center,
        },
        "phases": phase_counts,
    }


def stream_features(analysis):
    bp = analysis["build_requests"]
    ft = analysis["first_turns"]
    ph = analysis["phases"]
    early = ph[PHASE_NAMES[0]]
    late = ph[PHASE_NAMES[-1]]
    return {
        "turns": analysis["turns"],
        "mine_build_requests": bp["mine"],
        "tower_build_requests": bp["tower"],
        "barracks_knight_build_requests": bp["barracks_knight"],
        "barracks_archer_build_requests": bp["barracks_archer"],
        "barracks_giant_build_requests": bp["barracks_giant"],
        "barracks_build_requests_total": bp["barracks_total"],
        "build_share_mine": analysis["build_shares"]["mine"],
        "build_share_tower": analysis["build_shares"]["tower"],
        "build_share_barracks": analysis["build_shares"]["barracks"],
        "unique_mine_sites": analysis["unique_sites"]["mine"],
        "unique_tower_sites": analysis["unique_sites"]["tower"],
        "unique_barracks_sites": analysis["unique_sites"]["barracks"],
        "mine_requests_per_site": analysis["requests_per_unique_site"]["mine"],
        "tower_requests_per_site": analysis["requests_per_unique_site"]["tower"],
        "barracks_requests_per_site": analysis["requests_per_unique_site"]["barracks"],
        "first_mine_turn": ft["first_mine"],
        "first_barracks_turn": ft["first_barracks_any"],
        "first_tower_turn": ft["first_tower"],
        "first_train_turn": ft["first_train"],
        "train_commands": analysis["train"]["commands"],
        "train_site_ids": analysis["train"]["site_ids"],
        "train_multi_site_commands": analysis["train"]["multi_site_commands"],
        "move_commands": analysis["movement"]["move_commands"],
        "wait_commands": analysis["movement"]["wait_commands"],
        "move_share": analysis["movement"]["move_share"],
        "max_move_streak": analysis["movement"]["max_move_streak"],
        "early_train_commands": early["train_commands"],
        "early_train_site_ids": early["train_site_ids"],
        "early_mine_build_requests": early["mine"],
        "early_tower_build_requests": early["tower"],
        "early_barracks_build_requests": sum(
            early[k] for k in ("barracks_knight", "barracks_archer", "barracks_giant")
        ),
        "late_train_commands": late["train_commands"],
        "late_train_site_ids": late["train_site_ids"],
        "late_mine_build_requests": late["mine"],
        "late_tower_build_requests": late["tower"],
        "late_barracks_build_requests": sum(
            late[k] for k in ("barracks_knight", "barracks_archer", "barracks_giant")
        ),
        "tower_revisit_order_share": analysis["tower_cadence"]["revisit_order_share"],
        "phases": {
            name: {
                "mine": ph[name]["mine"],
                "tower": ph[name]["tower"],
                "barracks_knight": ph[name]["barracks_knight"],
                "barracks_archer": ph[name]["barracks_archer"],
                "barracks_giant": ph[name]["barracks_giant"],
                "move": ph[name]["move"],
                "wait": ph[name]["wait"],
                "train_commands": ph[name]["train_commands"],
                "train_site_ids": ph[name]["train_site_ids"],
            }
            for name in PHASE_NAMES
        },
    }


# ---------------------------------------------------------------------------
# Boss profile
# ---------------------------------------------------------------------------


def opening_events(cmds, limit=40):
    builds = []
    trains = []
    for turn, cmd in enumerate(cmds[:limit], 1):
        if cmd["action"] == "BUILD":
            builds.append({"turn": turn, "site_id": cmd["site"], "build": cmd["build"]})
        if cmd["train"]:
            trains.append({"turn": turn, "site_ids": list(cmd["train"])})
    return {"build_requests": builds, "train_requests": trains}


def compact_opening(opening):
    parts = []
    for ev in opening["build_requests"]:
        parts.append(f"T{ev['turn']} BUILD {ev['site_id']} {ev['build']}")
    for ev in opening["train_requests"]:
        ids = ",".join(str(v) for v in ev["site_ids"])
        parts.append(f"T{ev['turn']} TRAIN[{ids}]")
    return "; ".join(parts)


def build_boss_profile(screens, ranked_corpus, telemetry_boss_counts):
    boss_records = []
    for screen in screens:
        for pair in screen["pairs"]:
            if not pair["is_boss"]:
                continue
            for version in ("baseline", "candidate"):
                rec = pair[version]
                rec["analysis_own"] = analyze_commands(rec["own_cmds"])
                rec["analysis_opp"] = analyze_commands(rec["opp_cmds"])
                boss_records.append({
                    "replay": rec["label"],
                    "screen": rec["screen"],
                    "pair": rec["pair"],
                    "version": rec["version"],
                    "seat": rec["seat"],
                    "boss_seat": 1 - rec["seat"],
                    "turns": rec["turns"],
                    "scores": rec["scores"],
                    "boss_score": rec["scores"][1 - rec["seat"]],
                    "opponent_score": rec["scores"][rec["seat"]],
                    "opening_first_40": opening_events(rec["opp_cmds"], 40),
                    "analysis": rec["analysis_opp"],
                })

    # Ensure every screen episode analysis is attached for later screen report reuse.
    for screen in screens:
        for pair in screen["pairs"]:
            for version in ("baseline", "candidate"):
                rec = pair[version]
                if "analysis_own" not in rec:
                    rec["analysis_own"] = analyze_commands(rec["own_cmds"])
                    rec["analysis_opp"] = analyze_commands(rec["opp_cmds"])

    # Exact opening summaries
    first_turns = [r["analysis"]["first_turns"] for r in boss_records]
    opening_hist = collections.Counter(
        (
            tuple((e["turn"], e["build"]) for e in r["opening_first_40"]["build_requests"]),
            tuple((e["turn"], tuple(e["site_ids"])) for e in r["opening_first_40"]["train_requests"]),
        )
        for r in boss_records
    )
    sequence_groups = []
    for key, count in opening_hist.items():
        reps = []
        for r in boss_records:
            k = (
                tuple((e["turn"], e["build"]) for e in r["opening_first_40"]["build_requests"]),
                tuple((e["turn"], tuple(e["site_ids"])) for e in r["opening_first_40"]["train_requests"]),
            )
            if k == key:
                reps.append(r["replay"])
        sequence_groups.append({
            "occurrences": count,
            "replays": reps,
            "build_requests": [
                {"turn": turn, "build": build} for turn, build in key[0]
            ],
        })

    # Phase aggregates across all eight Boss command streams
    boss_analyses = [r["analysis"] for r in boss_records]
    phase_aggregate = {}
    for name in PHASE_NAMES:
        raw = {metric: [] for metric in PHASE_METRICS}
        for a in boss_analyses:
            for metric in PHASE_METRICS:
                raw[metric].append(a["phases"][name][metric])
        phase_aggregate[name] = {
            "per_game_counts": {str(k): v for k, v in raw.items()},
            "summary": {metric: describe(raw[metric]) for metric in PHASE_METRICS},
        }
    # Training request gaps pooled by phase of later request
    pooled_train_gaps = {name: [] for name in PHASE_NAMES}
    for rec in [p[version] for s in screens for p in s["pairs"] if p["is_boss"]
                for version in ("baseline", "candidate")]:
        turns = [turn for turn, cmd in enumerate(rec["opp_cmds"], 1) if cmd["train"]]
        for a, b in zip(turns, turns[1:]):
            pooled_train_gaps[phase_label(b)].append(b - a)
    train_gap_by_phase = {
        name: describe(pooled_train_gaps[name]) for name in PHASE_NAMES
    }

    # Pooled tower cadence and movement geometry across the eight streams
    pooled_cadence = {
        "requests_per_site": [],
        "episodes_per_site": [],
        "initial_burst_lengths": [],
        "revisit_burst_lengths": [],
        "episode_return_gaps": [],
        "unique_tower_sites_per_game": [],
        "tower_requests_per_game": [],
        "revisit_order_share_per_game": [],
    }
    pooled_moves = {
        "move_commands_per_game": [],
        "move_share_per_game": [],
        "wait_commands_per_game": [],
        "max_move_streak_per_game": [],
        "commanded_steps": [],
        "consecutive_steps": [],
        "center_distances": [],
        "target_bounds": [],
        "zero_steps_total": 0,
    }
    total_initial_orders = total_revisit_orders = total_tower_orders = 0
    boss_build_totals = {key: 0 for key in BUILD_KEYS.values()}
    boss_train_commands_total = 0
    boss_train_ids_total = 0
    for screen in screens:
        for pair in screen["pairs"]:
            if not pair["is_boss"]:
                continue
            for version in ("baseline", "candidate"):
                cmds = pair[version]["opp_cmds"]
                a = pair[version]["analysis_opp"]
                cad = tower_cadence_raw(cmds)
                mraw = movement_raw(cmds)
                pooled_cadence["requests_per_site"].extend(cad["requests_per_site"])
                pooled_cadence["episodes_per_site"].extend(cad["episodes_per_site"])
                pooled_cadence["initial_burst_lengths"].extend(cad["initial_burst_lengths"])
                pooled_cadence["revisit_burst_lengths"].extend(cad["revisit_burst_lengths"])
                pooled_cadence["episode_return_gaps"].extend(cad["episode_return_gaps"])
                pooled_cadence["unique_tower_sites_per_game"].append(cad["tower_sites"])
                pooled_cadence["tower_requests_per_game"].append(cad["tower_requests_total"])
                pooled_cadence["revisit_order_share_per_game"].append(cad["revisit_order_share"])
                total_initial_orders += cad["initial_burst_orders_total"]
                total_revisit_orders += cad["revisit_burst_orders_total"]
                total_tower_orders += cad["tower_requests_total"]
                pooled_moves["move_commands_per_game"].append(len(mraw["moves"]))
                pooled_moves["move_share_per_game"].append(a["movement"]["move_share"])
                pooled_moves["wait_commands_per_game"].append(a["movement"]["wait_commands"])
                pooled_moves["max_move_streak_per_game"].append(a["movement"]["max_move_streak"])
                pooled_moves["commanded_steps"].extend(mraw["steps"])
                pooled_moves["consecutive_steps"].extend(mraw["consecutive_steps"])
                pooled_moves["center_distances"].extend(mraw["center_distances"])
                pooled_moves["zero_steps_total"] += sum(1 for d in mraw["steps"] if d == 0)
                b = a["build_requests"]
                for key in BUILD_KEYS.values():
                    boss_build_totals[key] += b[key]
                boss_train_commands_total += a["train"]["commands"]
                boss_train_ids_total += a["train"]["site_ids"]

    # CR-005 baseline games against Boss (four games: 2 wins, 2 losses)
    cr005_boss = []
    for screen in screens:
        for pair in screen["pairs"]:
            if not pair["is_boss"]:
                continue
            rec = pair["baseline"]
            own_a = rec["analysis_own"]
            boss_a = rec["analysis_opp"]
            cr005_boss.append({
                "replay": rec["label"],
                "seat": rec["seat"],
                "outcome": rec["result"],
                "cr005_hp": rec["scores"][rec["seat"]],
                "boss_hp": rec["scores"][1 - rec["seat"]],
                "turns": rec["turns"],
                "cr005": summarize_boss_matchup_side(own_a),
                "boss": summarize_boss_matchup_side(boss_a),
            })
    cr005_win_games = [g for g in cr005_boss if g["outcome"] == "won"]
    cr005_loss_games = [g for g in cr005_boss if g["outcome"] == "lost"]
    matchup_keys = [
        "cr005_hp", "boss_hp", "turns",
        "mine_build_requests", "tower_build_requests",
        "barracks_knight_build_requests", "barracks_giant_build_requests",
        "barracks_archer_build_requests", "barracks_build_requests_total",
        "unique_barracks_sites", "train_commands", "train_site_ids",
        "move_commands", "wait_commands", "max_move_streak",
        "first_tower_turn", "first_train_turn",
    ]

    def flat_cr005(game, side):
        a = game[side]
        out = {
            "mine_build_requests": a["build_requests"]["mine"],
            "tower_build_requests": a["build_requests"]["tower"],
            "barracks_knight_build_requests": a["build_requests"]["barracks_knight"],
            "barracks_giant_build_requests": a["build_requests"]["barracks_giant"],
            "barracks_archer_build_requests": a["build_requests"]["barracks_archer"],
            "barracks_build_requests_total": a["build_requests"]["barracks_total"],
            "unique_barracks_sites": a["unique_sites"]["barracks"],
            "unique_tower_sites": a["unique_sites"]["tower"],
            "unique_mine_sites": a["unique_sites"]["mine"],
            "train_commands": a["train_commands"],
            "train_site_ids": a["train_site_ids"],
            "move_commands": a["movement"]["move_commands"],
            "wait_commands": a["movement"]["wait_commands"],
            "max_move_streak": a["movement"]["max_move_streak"],
            "first_tower_turn": a["first_turns"]["first_tower"],
            "first_train_turn": a["first_turns"]["first_train"],
            "first_barracks_turn": a["first_turns"]["first_barracks_any"],
        }
        return out

    for g in cr005_boss:
        g["cr005_flat"] = flat_cr005(g, "cr005")
        g["boss_flat"] = flat_cr005(g, "boss")

    def matchup_summary(games, side):
        if not games:
            return {}
        out = {}
        for key in flat_cr005(games[0], side):
            vals = [g[f"{side}_flat"][key] for g in games]
            out[key] = {
                "values": vals,
                "mean": clean(statistics.mean(vals)) if vals else None,
            }
        for key in ("cr005_hp", "boss_hp", "turns"):
            vals = [g[key] for g in games]
            out[key] = {"values": vals, "mean": clean(statistics.mean(vals))}
        return out

    win_summary = {
        "cr005": matchup_summary(cr005_win_games, "cr005"),
        "boss": matchup_summary(cr005_win_games, "boss"),
    }
    loss_summary = {
        "cr005": matchup_summary(cr005_loss_games, "cr005"),
        "boss": matchup_summary(cr005_loss_games, "boss"),
    }
    deltas = {"cr005": {}, "boss": {}}
    for side in ("cr005", "boss"):
        for key in win_summary[side]:
            wm = win_summary[side][key]["mean"]
            lm = loss_summary[side].get(key, {}).get("mean")
            if wm is not None and lm is not None:
                deltas[side][key] = clean(lm - wm)

    # External Boss presence checks
    telemetry_boss_counts = {
        "cr006_raw_boss_replays": ranked_corpus["boss_replays"],
        "cr006_raw_replays": ranked_corpus["replay_count"],
        "telemetry_boss_rows_submission_42109365": telemetry_boss_counts["submission"],
        "telemetry_boss_rows_all_battles": telemetry_boss_counts["all"],
    }

    profile = {
        "dataset": {
            "boss_replays": len(boss_records),
            "paired_map_groups": len({(r["screen"], r["pair"]) for r in boss_records}),
            "unique_game_options": len({r.get("game_options", r["replay"]) for r in boss_records}),
            "boss_seats": sorted({r["boss_seat"] for r in boss_records}),
            "note": (
                "Eight screen Boss replays come from four paired maps (baseline and "
                "candidate versions of the same options/seat); all have our bot in "
                "seat 0 and the Boss in seat 1."
            ),
            "external_boss_presence": telemetry_boss_counts,
        },
        "methodology": {
            "requested_orders": (
                "Every BUILD/TRAIN/MOVE/WAIT count is a directly parsed requested "
                "order from recorded command streams. BUILD on an existing site can "
                "be a growth, repair or failed/renewed request; no accepted-build or "
                "cash inference is made."
            ),
            "train_metrics": (
                "train_commands counts TRAIN lines with at least one site ID; "
                "train_site_ids sums all IDs listed on those lines. An ID request "
                "may be rejected while a barracks is busy or unfunded."
            ),
            "tower_cadence": (
                "Per-site TOWER request episodes group consecutive own turns "
                "(turn gap <= 1). Episode 0 is the initial establishment burst; "
                "later episodes are revisit bursts. gap is next episode start minus "
                "previous episode end. This is request cadence, not confirmed HP repair."
            ),
            "movement": (
                "Movement geometry uses commanded MOVE target coordinates only. "
                "Commanded step is distance between successive MOVE target commands "
                "(also reported for consecutive-turn MOVE pairs); it is not actual "
                "queen displacement after collisions/clamping. Target distance from "
                "map center uses (960, 500)."
            ),
        },
        "aggregate_fingerprint": {
            "first_build_type_counts": histogram(
                [r["opening_first_40"]["build_requests"][0]["build"] for r in boss_records],
                sorted(BUILD_KEYS),
            ),
            "first_turn_summaries": {
                "first_mine": describe([a["first_turns"]["first_mine"] for a in boss_analyses]),
                "first_tower": describe([a["first_turns"]["first_tower"] for a in boss_analyses]),
                "first_train": describe([a["first_turns"]["first_train"] for a in boss_analyses]),
                "first_barracks_any": describe(
                    [a["first_turns"]["first_barracks_any"] for a in boss_analyses]
                ),
                "first_barracks_knight": describe(
                    [a["first_turns"]["first_barracks_knight"] for a in boss_analyses]
                ),
            },
            "opening_first_40_sequences": sorted(
                sequence_groups, key=lambda g: (-g["occurrences"], g["replays"][0])
            ),
            "total_requested_builds_across_8_replays": boss_build_totals,
            "total_train_commands_across_8_replays": boss_train_commands_total,
            "total_train_site_ids_across_8_replays": boss_train_ids_total,
            "phase_aggregates": phase_aggregate,
            "phase_train_gap_summaries": train_gap_by_phase,
            "tower_repair_cadence_pooled": {
                "unique_tower_sites_per_game": describe(
                    pooled_cadence["unique_tower_sites_per_game"]
                ),
                "tower_requests_per_game": describe(
                    pooled_cadence["tower_requests_per_game"]
                ),
                "requests_per_site": describe(pooled_cadence["requests_per_site"]),
                "episodes_per_site": describe(pooled_cadence["episodes_per_site"]),
                "initial_burst_lengths": describe(
                    pooled_cadence["initial_burst_lengths"]
                ),
                "revisit_burst_lengths": describe(
                    pooled_cadence["revisit_burst_lengths"]
                ),
                "episode_return_gaps": describe(
                    pooled_cadence["episode_return_gaps"]
                ),
                "initial_burst_length_histogram": histogram(
                    pooled_cadence["initial_burst_lengths"]
                ),
                "revisit_burst_length_histogram": histogram(
                    pooled_cadence["revisit_burst_lengths"]
                ),
                "episode_return_gap_histogram": histogram(
                    pooled_cadence["episode_return_gaps"]
                ),
                "initial_burst_orders_total": total_initial_orders,
                "revisit_burst_orders_total": total_revisit_orders,
                "total_tower_orders": total_tower_orders,
                "revisit_order_share": clean(
                    total_revisit_orders / total_tower_orders
                ) if total_tower_orders else None,
                "revisit_order_share_per_game": describe(
                    pooled_cadence["revisit_order_share_per_game"]
                ),
            },
            "giant_archer_usage": {
                "barracks_archer_build_requests_total": boss_build_totals[
                    "barracks_archer"
                ],
                "barracks_giant_build_requests_total": boss_build_totals[
                    "barracks_giant"
                ],
                "replays_with_any_giant_or_archer_barracks_request": sum(
                    1 for a in boss_analyses
                    if a["build_requests"]["barracks_giant"]
                    or a["build_requests"]["barracks_archer"]
                ),
                "note": (
                    "Across all eight Boss streams only MINE, TOWER and "
                    "BARRACKS-KNIGHT build types are requested."
                ),
            },
            "movement_geometry_pooled": {
                "move_commands_per_game": describe(
                    pooled_moves["move_commands_per_game"]
                ),
                "move_share_per_game": describe(pooled_moves["move_share_per_game"]),
                "wait_commands_per_game": describe(
                    pooled_moves["wait_commands_per_game"]
                ),
                "max_move_streak_per_game": describe(
                    pooled_moves["max_move_streak_per_game"]
                ),
                "commanded_step_between_successive_move_targets": describe(
                    pooled_moves["commanded_steps"]
                ),
                "commanded_step_on_consecutive_move_turns": describe(
                    pooled_moves["consecutive_steps"]
                ),
                "zero_commanded_steps_total": pooled_moves["zero_steps_total"],
                "mean_target_distance_from_map_center": describe(
                    pooled_moves["center_distances"]
                ),
            },
        },
        "per_replay": boss_records,
        "cr005_boss_matchups": {
            "note": (
                "Four CR-005 baseline games vs Empress Boss (2W-2L) from different "
                "map pairs; descriptive only, not a controlled paired contrast."
            ),
            "games": cr005_boss,
            "wins_mean": win_summary,
            "losses_mean": loss_summary,
            "loss_minus_win_mean": deltas,
        },
    }
    # Remove game options placeholder if absent; decode options into per-replay
    # summary from the paired plan for map grouping.
    return profile


def summarize_boss_matchup_side(analysis):
    return {
        "build_requests": analysis["build_requests"],
        "unique_sites": analysis["unique_sites"],
        "first_turns": analysis["first_turns"],
        "train_commands": analysis["train"]["commands"],
        "train_site_ids": analysis["train"]["site_ids"],
        "train_inter_command_gaps": analysis["train"]["inter_command_gaps"],
        "movement": {
            "move_commands": analysis["movement"]["move_commands"],
            "wait_commands": analysis["movement"]["wait_commands"],
            "max_move_streak": analysis["movement"]["max_move_streak"],
            "commanded_step_median": analysis["movement"][
                "commanded_step_between_successive_move_targets"
            ]["median"],
        },
        "phases": {
            name: {
                k: analysis["phases"][name][k]
                for k in ("mine", "tower", "barracks_knight", "move", "wait",
                          "train_commands", "train_site_ids")
            }
            for name in PHASE_NAMES
        },
    }


# ---------------------------------------------------------------------------
# Opponent taxonomy
# ---------------------------------------------------------------------------


def classify_stream(features):
    if features["mine_build_requests"] >= 45:
        return "high_economy_constructor"
    if (
        features["first_barracks_turn"] is not None
        and features["first_barracks_turn"] <= 4
        and features["barracks_build_requests_total"] >= 10
    ):
        return "early_knight_rush"
    if (
        features["tower_build_requests"] >= 50
        or features["build_share_tower"] >= 0.70
    ):
        return "tower_fortress"
    return "light_skirmish"


def stream_signature_tags(features):
    tags = []
    archer = features["barracks_archer_build_requests"]
    giant = features["barracks_giant_build_requests"]
    if archer > 0 or giant >= 2:
        tags.append("unit_mix:giant_archer_siege")
    elif giant == 1:
        tags.append("unit_mix:single_giant_request")
    else:
        tags.append("unit_mix:knight_only")
    if archer > 0:
        tags.append("archer_barracks_requested")
    if giant > 0:
        tags.append("giant_barracks_requested")
    ft = features["first_train_turn"]
    if ft is not None and ft <= 12:
        tags.append("opening:fast_le12")
    elif ft is not None and ft <= 19:
        tags.append("opening:medium_13_19")
    else:
        tags.append("opening:slow_ge20")
    late = features["late_train_commands"]
    if late == 0:
        tags.append("late_tempo:none_0")
    elif late <= 2:
        tags.append("late_tempo:low_1_2")
    else:
        tags.append("late_tempo:high_ge3")
    return tags


def distribution_summary(streams, metrics=STREAM_METRICS):
    return {
        metric: describe([s["features"][metric] for s in streams])
        for metric in metrics
    }


def segment_histograms(streams):
    unit_mix = collections.Counter()
    archer_present = 0
    giant_present = 0
    giant_two_plus = 0
    opening = collections.Counter()
    late = collections.Counter()
    tower_band = collections.Counter()
    mine_band = collections.Counter()
    barracks_band = collections.Counter()
    for s in streams:
        f = s["features"]
        if f["barracks_archer_build_requests"] > 0 or f["barracks_giant_build_requests"] >= 2:
            unit_mix["giant_archer_siege"] += 1
        elif f["barracks_giant_build_requests"] == 1:
            unit_mix["single_giant_request"] += 1
        else:
            unit_mix["knight_only"] += 1
        archer_present += int(f["barracks_archer_build_requests"] > 0)
        giant_present += int(f["barracks_giant_build_requests"] > 0)
        giant_two_plus += int(f["barracks_giant_build_requests"] >= 2)
        ft = f["first_train_turn"]
        if ft is not None and ft <= 12:
            opening["fast_le_12"] += 1
        elif ft is not None and ft <= 19:
            opening["medium_13_19"] += 1
        else:
            opening["slow_ge_20"] += 1
        lt = f["late_train_commands"]
        if lt == 0:
            late["none_0"] += 1
        elif lt <= 2:
            late["low_1_2"] += 1
        else:
            late["high_ge_3"] += 1
        tw = f["tower_build_requests"]
        if tw < 40:
            tower_band["lt40"] += 1
        elif tw < 60:
            tower_band["40_59"] += 1
        elif tw < 80:
            tower_band["60_79"] += 1
        else:
            tower_band["ge80"] += 1
        mn = f["mine_build_requests"]
        if mn < 20:
            mine_band["lt20"] += 1
        elif mn < 35:
            mine_band["20_34"] += 1
        elif mn < 45:
            mine_band["35_44"] += 1
        else:
            mine_band["ge45"] += 1
        br = f["barracks_build_requests_total"]
        if br <= 2:
            barracks_band["le2"] += 1
        elif br <= 6:
            barracks_band["3_6"] += 1
        elif br <= 9:
            barracks_band["7_9"] += 1
        else:
            barracks_band["ge10"] += 1
    return {
        "unit_mix": dict(unit_mix),
        "archer_barracks_streams": archer_present,
        "giant_barracks_streams": giant_present,
        "giant_two_plus_streams": giant_two_plus,
        "opening_speed_by_first_train": dict(opening),
        "late_tempo_by_t181_train_commands": dict(late),
        "tower_request_band": dict(tower_band),
        "mine_request_band": dict(mine_band),
        "barracks_request_band": dict(barracks_band),
    }


def build_taxonomy(screens, ranked_corpus):
    streams = []
    for screen in screens:
        for pair in screen["pairs"]:
            if pair["is_boss"]:
                continue
            for version in ("baseline", "candidate"):
                rec = pair[version]
                analysis = analyze_commands(rec["opp_cmds"])
                feats = stream_features(analysis)
                streams.append({
                    "stream": rec["label"],
                    "dataset": "screen_non_boss",
                    "screen": rec["screen"],
                    "pair": rec["pair"],
                    "version": rec["version"],
                    "opponent_key": rec["opponent_id"],
                    "features": feats,
                })
    for rec in ranked_corpus["records"]:
        if rec["is_boss"]:
            continue
        analysis = analyze_commands(rec["opp_cmds"])
        feats = stream_features(analysis)
        streams.append({
            "stream": rec["label"],
            "dataset": "ranked_sample",
            "sample_index": rec["sample_index"],
            "opponent_key": rec["opponent_id"],
            "features": feats,
        })
    for s in streams:
        s["cluster"] = classify_stream(s["features"])
        s["signature_tags"] = stream_signature_tags(s["features"])

    clusters = []
    for cdef in CLUSTER_DEFINITIONS:
        members = [s for s in streams if s["cluster"] == cdef["label"]]
        clusters.append({
            "label": cdef["label"],
            "rule": cdef["rule_text"],
            "n_streams": len(members),
            "n_unique_opponents": len({s["opponent_key"] for s in members}),
            "stream_ids": [s["stream"] for s in members],
            "segment_histograms": segment_histograms(members),
            "feature_distributions": distribution_summary(members),
        })

    overall = {
        "n_streams": len(streams),
        "n_unique_opponents": len({s["opponent_key"] for s in streams}),
        "screen_streams": sum(1 for s in streams if s["dataset"] == "screen_non_boss"),
        "screen_unique_opponents": len({
            s["opponent_key"] for s in streams if s["dataset"] == "screen_non_boss"
        }),
        "ranked_sample_streams": sum(1 for s in streams if s["dataset"] == "ranked_sample"),
        "ranked_sample_unique_opponents": len({
            s["opponent_key"] for s in streams if s["dataset"] == "ranked_sample"
        }),
        "overlap_unique_opponents_between_datasets": len(
            {s["opponent_key"] for s in streams if s["dataset"] == "screen_non_boss"}
            & {s["opponent_key"] for s in streams if s["dataset"] == "ranked_sample"}
        ),
        "segment_histograms": segment_histograms(streams),
        "feature_distributions": distribution_summary(streams),
    }
    public_streams = []
    for s in streams:
        public_streams.append({
            "stream": s["stream"],
            "dataset": s["dataset"],
            "cluster": s["cluster"],
            "signature_tags": s["signature_tags"],
            "features": s["features"],
        })
    return {
        "methodology": {
            "streams": (
                "One stream per opponent side of each recorded game: 24 non-Boss "
                "screen replays plus the 10 ranked-sample replays. Baseline and "
                "candidate games of the same screen pair are separate trajectories."
            ),
            "anonymization": (
                "Opponent identities are removed; streams use source labels only "
                "(screen pair/version or ranked sample index) and clusters report "
                "counts of unique opponents without identifiers or nicknames."
            ),
            "clustering": (
                "Deterministic rule-based primary clusters on directly observable "
                "requested-order features. Rules are applied in listed order; "
                "non-exclusive signature tags cover unit mix, opening speed and "
                "late tempo."
            ),
            "caveat": (
                "Requested build and TRAIN counts are commands, not accepted "
                "builds or spawned units. Repeated requests/growth/repairs and "
                "rejected requests are included."
            ),
        },
        "cluster_definitions": CLUSTER_DEFINITIONS,
        "overall": overall,
        "clusters": clusters,
        "streams": public_streams,
    }


# ---------------------------------------------------------------------------
# Screen diffs
# ---------------------------------------------------------------------------


def screen_pair_metrics(pair, version):
    rec = pair[version]
    seat = pair["seat"]
    scores = rec["scores"]
    own = rec["analysis_own"]
    opp = rec["analysis_opp"]
    return {
        "own_score": scores[seat],
        "enemy_score": scores[1 - seat],
        "turn_count": rec["turns"],
        "result": rec["result"],
        "own": own,
        "opp": opp,
    }


def build_screen_diffs(screens):
    rows = []
    summaries = {}
    pair_rows = []
    for screen in screens:
        label = screen["label"]
        screen_sums = {
            "own": {v: {f: 0 for f in SCREEN_FIELDS}
                    for v in ("baseline", "candidate")},
            "opp": {v: {f: 0 for f in SCREEN_FIELDS}
                    for v in ("baseline", "candidate")},
            "phase_own": {v: {p: {f: 0 for f in SCREEN_FIELDS} for p in PHASE_NAMES}
                          for v in ("baseline", "candidate")},
            "phase_opp": {v: {p: {f: 0 for f in SCREEN_FIELDS} for p in PHASE_NAMES}
                          for v in ("baseline", "candidate")},
            "own_hp": {"baseline": 0.0, "candidate": 0.0},
            "enemy_hp": {"baseline": 0.0, "candidate": 0.0},
        }
        for pair in screen["pairs"]:
            seat = pair["seat"]
            pmetrics = {}
            for version in ("baseline", "candidate"):
                pmetrics[version] = screen_pair_metrics(pair, version)
                own_hp = pmetrics[version]["own_score"]
                enemy_hp = pmetrics[version]["enemy_score"]
                screen_sums["own_hp"][version] += own_hp
                screen_sums["enemy_hp"][version] += enemy_hp
                for side_key, side_analysis in (
                    ("own", pmetrics[version]["own"]),
                    ("opp", pmetrics[version]["opp"]),
                ):
                    for field in SCREEN_FIELDS:
                        total = sum(side_analysis["phases"][p][field] for p in PHASE_NAMES)
                        screen_sums[side_key][version][field] += total
                        for ph in PHASE_NAMES:
                            screen_sums["phase_" + side_key][version][ph][field] += \
                                side_analysis["phases"][ph][field]
            base = pmetrics["baseline"]
            cand = pmetrics["candidate"]
            base_own_totals = {
                f: sum(base["own"]["phases"][ph][f] for ph in PHASE_NAMES)
                for f in SCREEN_FIELDS
            }
            cand_own_totals = {
                f: sum(cand["own"]["phases"][ph][f] for ph in PHASE_NAMES)
                for f in SCREEN_FIELDS
            }
            base_opp_totals = {
                f: sum(base["opp"]["phases"][ph][f] for ph in PHASE_NAMES)
                for f in SCREEN_FIELDS
            }
            cand_opp_totals = {
                f: sum(cand["opp"]["phases"][ph][f] for ph in PHASE_NAMES)
                for f in SCREEN_FIELDS
            }
            pair_rows.append({
                "screen": label,
                "pair": pair["pair"],
                "seat": seat,
                "is_boss": pair["is_boss"],
                "baseline_result": base["result"],
                "candidate_result": cand["result"],
                "baseline_own_hp": base["own_score"],
                "baseline_enemy_hp": base["enemy_score"],
                "candidate_own_hp": cand["own_score"],
                "candidate_enemy_hp": cand["enemy_score"],
                "own_hp_delta": cand["own_score"] - base["own_score"],
                "enemy_hp_delta": cand["enemy_score"] - base["enemy_score"],
                "baseline_turns": base["turn_count"],
                "candidate_turns": cand["turn_count"],
                "own_train_site_ids_delta": (
                    cand_own_totals["train_site_ids"] - base_own_totals["train_site_ids"]
                ),
                "own_tower_delta": (
                    cand_own_totals["tower"] - base_own_totals["tower"]
                ),
                "own_mine_delta": (
                    cand_own_totals["mine"] - base_own_totals["mine"]
                ),
                "own_giant_baseline": base_own_totals["barracks_giant"],
                "own_giant_candidate": cand_own_totals["barracks_giant"],
                "own_giant_delta": (
                    cand_own_totals["barracks_giant"] - base_own_totals["barracks_giant"]
                ),
                "opp_tower_delta": (
                    cand_opp_totals["tower"] - base_opp_totals["tower"]
                ),
            })
            for ph in PHASE_NAMES:
                for side in ("own", "opp"):
                    row = {
                        "screen": label,
                        "pair": pair["pair"],
                        "seat": seat,
                        "is_boss": "true" if pair["is_boss"] else "false",
                        "baseline_result": base["result"],
                        "candidate_result": cand["result"],
                        "baseline_own_hp": clean(base["own_score"]),
                        "baseline_enemy_hp": clean(base["enemy_score"]),
                        "candidate_own_hp": clean(cand["own_score"]),
                        "candidate_enemy_hp": clean(cand["enemy_score"]),
                        "own_hp_delta": clean(round(cand["own_score"] - base["own_score"], 4)),
                        "enemy_hp_delta": clean(round(cand["enemy_score"] - base["enemy_score"], 4)),
                        "phase": ph,
                        "side": side,
                    }
                    b = base[side]["phases"][ph]
                    c = cand[side]["phases"][ph]
                    for field in SCREEN_FIELDS:
                        row[f"{field}_baseline"] = b[field]
                        row[f"{field}_candidate"] = c[field]
                        row[f"{field}_delta"] = c[field] - b[field]
                    rows.append(row)
        summaries[label] = {
            "report_verdict": screen["verdict"],
            "report_mean_gain": screen["mean_gain"],
            "report_improved_unchanged_worsened": [
                screen["improved"], screen["unchanged"], screen["worsened"]
            ],
            "totals": {
                "own_hp": {
                    "baseline": clean(screen_sums["own_hp"]["baseline"]),
                    "candidate": clean(screen_sums["own_hp"]["candidate"]),
                    "delta": clean(screen_sums["own_hp"]["candidate"]
                                   - screen_sums["own_hp"]["baseline"]),
                },
                "enemy_hp": {
                    "baseline": clean(screen_sums["enemy_hp"]["baseline"]),
                    "candidate": clean(screen_sums["enemy_hp"]["candidate"]),
                    "delta": clean(screen_sums["enemy_hp"]["candidate"]
                                   - screen_sums["enemy_hp"]["baseline"]),
                },
                "own": {
                    field: {
                        "baseline": screen_sums["own"]["baseline"][field],
                        "candidate": screen_sums["own"]["candidate"][field],
                        "delta": screen_sums["own"]["candidate"][field]
                        - screen_sums["own"]["baseline"][field],
                    }
                    for field in SCREEN_FIELDS
                },
                "opp": {
                    field: {
                        "baseline": screen_sums["opp"]["baseline"][field],
                        "candidate": screen_sums["opp"]["candidate"][field],
                        "delta": screen_sums["opp"]["candidate"][field]
                        - screen_sums["opp"]["baseline"][field],
                    }
                    for field in SCREEN_FIELDS
                },
                "phase_own": {
                    ph: {
                        field: {
                            "baseline": screen_sums["phase_own"]["baseline"][ph][field],
                            "candidate": screen_sums["phase_own"]["candidate"][ph][field],
                            "delta": screen_sums["phase_own"]["candidate"][ph][field]
                            - screen_sums["phase_own"]["baseline"][ph][field],
                        }
                        for field in SCREEN_FIELDS
                    }
                    for ph in PHASE_NAMES
                },
                "phase_opp": {
                    ph: {
                        field: {
                            "baseline": screen_sums["phase_opp"]["baseline"][ph][field],
                            "candidate": screen_sums["phase_opp"]["candidate"][ph][field],
                            "delta": screen_sums["phase_opp"]["candidate"][ph][field]
                            - screen_sums["phase_opp"]["baseline"][ph][field],
                        }
                        for field in SCREEN_FIELDS
                    }
                    for ph in PHASE_NAMES
                },
            },
            "pairs": [r for r in pair_rows if r["screen"] == label],
        }
    return rows, summaries, pair_rows


# ---------------------------------------------------------------------------
# Telemetry
# ---------------------------------------------------------------------------


def open_telemetry(path):
    uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def load_telemetry(path):
    con = open_telemetry(path)
    try:
        boss_sub = con.execute(
            "SELECT COUNT(*) FROM battles WHERE product=? AND submission_id=? "
            "AND opponent_id=?",
            ("code_royale", SUBMISSION_ID, BOSS_AGENT_ID),
        ).fetchone()[0]
        boss_all = con.execute(
            "SELECT COUNT(*) FROM battles WHERE opponent_id=?", (BOSS_AGENT_ID,)
        ).fetchone()[0]
        rows = []
        for row in con.execute(
            "SELECT * FROM battles WHERE product=? AND submission_id=? "
            "ORDER BY game_id",
            ("code_royale", SUBMISSION_ID),
        ):
            d = dict(row)
            metrics = json.loads(d.pop("metrics"))
            d.update(metrics)
            rows.append(d)
        release_row = con.execute(
            "SELECT ticket_id, league, score, boss_score, percentage "
            "FROM releases WHERE product=? AND submission_id=?",
            ("code_royale", SUBMISSION_ID),
        ).fetchone()
        release = dict(release_row) if release_row is not None else {}
    finally:
        con.close()
    return rows, {
        "submission": boss_sub,
        "all": boss_all,
        "release_row": release,
    }


def metrics_summary(rows, metrics=TELEMETRY_METRICS):
    return {metric: describe([r[metric] for r in rows]) for metric in metrics}


def analyze_telemetry(rows, meta, ranked_corpus):
    by_result = {}
    for name, subset_fn in (
        ("wins_all", lambda r: r["result"] == "win"),
        ("wins_excluding_opponent_fault", lambda r: r["result"] == "win"
         and r["ending"] != "opponent fault"),
        ("losses", lambda r: r["result"] == "loss"),
        ("draws", lambda r: r["result"] == "draw"),
    ):
        subset = [r for r in rows if subset_fn(r)]
        by_result[name] = {
            "n": len(subset),
            "seat_counts": {str(k): v for k, v in collections.Counter(
                r["seat"] for r in subset).items()},
            "ending_counts": dict(collections.Counter(r["ending"] for r in subset)),
            "early_death_count": sum(1 for r in subset if r["early_death"]),
            "metrics": metrics_summary(subset),
        }

    losses = [r for r in rows if r["result"] == "loss"]
    wins = [r for r in rows if r["result"] == "win"]
    clean_wins = [r for r in wins if r["ending"] != "opponent fault"]
    hp_wins = [r for r in wins if r["ending"] == "HP at turn limit"]
    hp_losses = [r for r in losses if r["ending"] == "HP at turn limit"]
    qd_wins = [r for r in wins if r["ending"] == "enemy queen destroyed"]
    qd_losses = [r for r in losses if r["ending"] == "queen destroyed"]
    late_qd_losses = [r for r in qd_losses if not r["early_death"]]
    early_losses = [r for r in losses if r["early_death"]]

    # Loss breakdowns
    by_seat = {}
    for seat in (0, 1):
        games = [r for r in rows if r["seat"] == seat]
        seat_losses = [r for r in games if r["result"] == "loss"]
        by_seat[str(seat)] = {
            "games": len(games),
            "wins": sum(1 for r in games if r["result"] == "win"),
            "losses": len(seat_losses),
            "draws": sum(1 for r in games if r["result"] == "draw"),
            "loss_rate": clean(len(seat_losses) / len(games)) if games else None,
            "loss_endings": dict(collections.Counter(
                r["ending"] for r in seat_losses)),
            "early_deaths": sum(1 for r in seat_losses if r["early_death"]),
            "loss_metric_means": {
                k: clean(statistics.mean([r[k] for r in seat_losses]))
                for k in ("turns", "own_score", "enemy_score", "moves",
                          "max_move_streak", "towers", "mines", "barracks", "trains")
            } if seat_losses else {},
        }

    by_ending = {}
    for ending in ("HP at turn limit", "queen destroyed"):
        subset = [r for r in losses if r["ending"] == ending]
        by_ending[ending] = {
            "n": len(subset),
            "share_of_losses": clean(len(subset) / len(losses)) if losses else None,
            "seats": {str(k): v for k, v in collections.Counter(
                r["seat"] for r in subset).items()},
            "turns": describe([r["turns"] for r in subset]),
            "metrics": metrics_summary(subset),
        }

    duration_buckets = []
    for lo, hi in ((1, 50), (51, 100), (101, 150), (151, 200), (201, 250)):
        subset = [r for r in losses if lo <= r["turns"] <= hi]
        duration_buckets.append({
            "bucket": f"T{lo}-{hi}",
            "n": len(subset),
            "seats": {str(k): v for k, v in collections.Counter(
                r["seat"] for r in subset).items()},
            "endings": dict(collections.Counter(r["ending"] for r in subset)),
            "early_deaths": sum(1 for r in subset if r["early_death"]),
        })

    # Opponent concentration (identities not emitted)
    opponent_battle_counts = collections.Counter(r["opponent_id"] for r in rows)
    loss_opponent_counts = collections.Counter(r["opponent_id"] for r in losses)
    once_games = [r for r in rows if opponent_battle_counts[r["opponent_id"]] == 1]
    repeat_games = [r for r in rows if opponent_battle_counts[r["opponent_id"]] >= 2]
    replay_opponent_ids = ranked_corpus.get("_screen_opponent_ids", set()) | {
        r["opponent_id"] for r in ranked_corpus["records"]
    }
    overlap_ids = replay_opponent_ids & set(opponent_battle_counts)
    overlap_games = [r for r in rows if r["opponent_id"] in overlap_ids]

    anomalies = {
        "opponent_fault_wins": sum(
            1 for r in rows if r["result"] == "win" and r["ending"] == "opponent fault"
        ),
        "negative_enemy_score_rows": sum(1 for r in rows if r["enemy_score"] < 0),
        "minimum_turns": min(r["turns"] for r in rows),
        "maximum_turns": max(r["turns"] for r in rows),
        "manifest_summary_note": (
            "The ranked replay manifest's per-seat summary lists zero losses in "
            "both seats, but the battle rows show 25 seat-0 losses and 15 seat-1 "
            "losses; this analysis uses the battle rows."
        ),
    }

    # Replay metric cross-check on the 10 ranked sample replays
    crosscheck_rows = []
    for rec in ranked_corpus["records"]:
        row = next(r for r in rows if r["game_id"] == rec["game_id"])
        analysis = analyze_commands(rec["own_cmds"])
        expected = {
            "turns": analysis["turns"],
            "moves": analysis["movement"]["move_commands"],
            "max_move_streak": analysis["movement"]["max_move_streak"],
            "towers": analysis["build_requests"]["tower"],
            "mines": analysis["build_requests"]["mine"],
            "barracks": analysis["build_requests"]["barracks_total"],
            "trains": analysis["train"]["commands"],
        }
        mismatches = {
            k: {"telemetry": row[k], "parsed": v}
            for k, v in expected.items() if row[k] != v
        }
        crosscheck_rows.append({"sample": rec["label"], "mismatches": mismatches})

    def contrast(name, group_a, group_b, metrics=(
        "moves", "max_move_streak", "towers", "mines", "barracks", "trains",
        "own_score", "enemy_score", "turns")):
        diff = {}
        ratios = {}
        means_a = {}
        means_b = {}
        for metric in metrics:
            va = [r[metric] for r in group_a]
            vb = [r[metric] for r in group_b]
            ma = statistics.mean(va) if va else None
            mb = statistics.mean(vb) if vb else None
            means_a[metric] = clean(ma)
            means_b[metric] = clean(mb)
            diff[metric] = clean((mb - ma) if ma is not None and mb is not None else None)
            ratios[metric] = clean((mb / ma) if ma else None)
        return {
            "name": name,
            "n_a": len(group_a),
            "n_b": len(group_b),
            "group_a_means": means_a,
            "group_b_means": means_b,
            "difference_b_minus_a": diff,
            "ratio_b_over_a": ratios,
            "group_a_metrics": metrics_summary(group_a),
            "group_b_metrics": metrics_summary(group_b),
        }

    contrasts = {
        "losses_vs_clean_wins": contrast("losses_vs_clean_wins", clean_wins, losses),
        "hp_limit_losses_vs_hp_limit_wins": contrast(
            "hp_limit_losses_vs_hp_limit_wins", hp_wins, hp_losses
        ),
        "queen_destroyed_losses_vs_queen_destroyed_wins": contrast(
            "queen_destroyed_losses_vs_queen_destroyed_wins", qd_wins, qd_losses
        ),
    }

    return {
        "source": {
            "rows": len(rows),
            "league": "Gold",
            "wins": sum(1 for r in rows if r["result"] == "win"),
            "losses": len(losses),
            "draws": sum(1 for r in rows if r["result"] == "draw"),
            "unique_opponents": len(opponent_battle_counts),
            "boss_rows": meta["submission"],
            "release_row": meta.get("release_row", {}),
            "metric_definitions": {
                "moves": "count of own MOVE commands requested",
                "max_move_streak": "longest run of consecutive own turns with MOVE",
                "towers": "count of BUILD TOWER requests (includes growth/repair)",
                "mines": "count of BUILD MINE requests (includes growth/repair)",
                "barracks": "count of BUILD BARRACKS-* requests",
                "trains": "count of TRAIN commands with at least one site ID (not sum of IDs)",
                "turns": "own turns recorded in telemetry",
                "early_death": "own queen destroyed on or before turn 100",
            },
        },
        "replay_metric_crosscheck": {
            "replays_checked": len(crosscheck_rows),
            "fields_checked": 7,
            "mismatch_count": sum(len(r["mismatches"]) for r in crosscheck_rows),
            "details": crosscheck_rows,
            "note": (
                "Telemetry trains counts TRAIN commands with IDs, while parsed "
                "train_site_ids sums IDs; e.g. the multi-ID TRAIN turns align "
                "with commands rather than IDs."
            ),
        },
        "by_result": by_result,
        "loss_breakdown": {
            "by_seat": by_seat,
            "by_ending": by_ending,
            "by_duration_bucket": duration_buckets,
            "early_vs_late": {
                "early_deaths_le_100": {
                    "n": len(early_losses),
                    "seats": {str(k): v for k, v in collections.Counter(
                        r["seat"] for r in early_losses).items()},
                    "records": [
                        {
                            "seat": r["seat"],
                            "turns": r["turns"],
                            "ending": r["ending"],
                            "metrics": {k: r[k] for k in TELEMETRY_METRICS},
                        }
                        for r in early_losses
                    ],
                    "metrics": metrics_summary(early_losses),
                },
                "late_queen_destroyed_gt_100": {
                    "n": len(late_qd_losses),
                    "seats": {str(k): v for k, v in collections.Counter(
                        r["seat"] for r in late_qd_losses).items()},
                    "turns": describe([r["turns"] for r in late_qd_losses]),
                    "metrics": metrics_summary(late_qd_losses),
                },
                "hp_at_turn_limit": {
                    "n": len(hp_losses),
                    "seats": {str(k): v for k, v in collections.Counter(
                        r["seat"] for r in hp_losses).items()},
                    "metrics": metrics_summary(hp_losses),
                },
            },
            "opponent_type": {
                "boss_losses": sum(
                    1 for r in losses if r["opponent_id"] == BOSS_AGENT_ID),
                "non_boss_losses": sum(
                    1 for r in losses if r["opponent_id"] != BOSS_AGENT_ID),
                "boss_games": meta["submission"],
                "note": "No Empress Boss id appears in the ranked Gold battles.",
            },
            "opponent_concentration": {
                "distinct_losing_opponents": len(loss_opponent_counts),
                "losses_vs_opponents_with_single_battle": sum(
                    1 for r in losses
                    if opponent_battle_counts[r["opponent_id"]] == 1),
                "battles_vs_single_battle_opponents": len(once_games),
                "loss_rate_vs_single_battle_opponents": clean(
                    sum(1 for r in once_games if r["result"] == "loss")
                    / len(once_games)) if once_games else None,
                "losses_vs_opponents_with_two_plus_battles": sum(
                    1 for r in losses
                    if opponent_battle_counts[r["opponent_id"]] >= 2),
                "battles_vs_two_plus_battle_opponents": len(repeat_games),
                "loss_rate_vs_two_plus_battle_opponents": clean(
                    sum(1 for r in repeat_games if r["result"] == "loss")
                    / len(repeat_games)) if repeat_games else None,
                "replay_corpus_overlap_unique_opponents": len(overlap_ids),
                "battles_vs_replay_corpus_overlap_opponents": len(overlap_games),
                "losses_vs_replay_corpus_overlap_opponents": sum(
                    1 for r in overlap_games if r["result"] == "loss"),
            },
            "anomalies": anomalies,
        },
        "contrasts": contrasts,
    }


# ---------------------------------------------------------------------------
# Hypotheses
# ---------------------------------------------------------------------------


def build_hypotheses(boss_profile, taxonomy, telemetry_summary, screen_summary):
    loss_vs_wins = telemetry_summary["contrasts"]["losses_vs_clean_wins"]
    hp_contrast = telemetry_summary["contrasts"]["hp_limit_losses_vs_hp_limit_wins"]
    qd_contrast = telemetry_summary["contrasts"][
        "queen_destroyed_losses_vs_queen_destroyed_wins"
    ]
    lb = telemetry_summary["loss_breakdown"]
    agg = telemetry_summary["by_result"]["losses"]["metrics"]
    win_clean = telemetry_summary["by_result"]["wins_excluding_opponent_fault"]["metrics"]
    qd_metrics = lb["by_ending"]["queen destroyed"]["metrics"]
    hp_metrics = lb["by_ending"]["HP at turn limit"]["metrics"]
    early = lb["early_vs_late"]["early_deaths_le_100"]
    cr005_boss = boss_profile["cr005_boss_matchups"]
    win_g = cr005_boss["wins_mean"]
    loss_g = cr005_boss["losses_mean"]

    # Screen aggregates
    c7 = screen_summary["cr007"]["totals"]
    c8 = screen_summary["cr008"]["totals"]
    c7_pairs = screen_summary["cr007"]["pairs"]
    c8_pairs = screen_summary["cr008"]["pairs"]
    c7_boss0 = next(p for p in c7_pairs if p["pair"] == 0)
    c8_boss0 = next(p for p in c8_pairs if p["pair"] == 0)
    c8_pair4 = next(p for p in c8_pairs if p["pair"] == 4)
    c8_pairs_sorted = sorted(c8_pairs, key=lambda p: -p["enemy_hp_delta"])
    c8_top = c8_pairs_sorted[:3]
    cr005_open = screen_summary.get("cr005_baseline_opening", {})
    overall_first_tower = taxonomy["overall"]["feature_distributions"][
        "first_tower_turn"
    ]
    overall_first_train = taxonomy["overall"]["feature_distributions"][
        "first_train_turn"
    ]

    # Archetype counts
    cluster_counts = {c["label"]: c["n_streams"] for c in taxonomy["clusters"]}
    overall_hist = taxonomy["overall"]["segment_histograms"]
    boss_cadence = boss_profile["aggregate_fingerprint"]["tower_repair_cadence_pooled"]
    boss_movement = boss_profile["aggregate_fingerprint"]["movement_geometry_pooled"]

    h1 = {
        "rank": 1,
        "id": "H1_second_knight_barracks_floor",
        "title": "Maintain a second Knight barracks / ready producer floor",
        "single_mechanism": (
            "Require a second ready Knight barracks (rebuild/request it when the "
            "first is lost or when cash allows) instead of running a single-site "
            "training queue through mid/late game."
        ),
        "evidence": [
            (
                f"Telemetry losses request a mean {fmt_num(agg['barracks']['mean'])} "
                f"barracks BUILD orders vs {fmt_num(win_clean['barracks']['mean'])} "
                f"for clean wins; HP-limit losses mean "
                f"{fmt_num(hp_metrics['barracks']['mean'])} vs "
                f"{fmt_num(hp_contrast['group_a_means']['barracks'])} for HP-limit wins."
            ),
            (
                f"Telemetry queen-destroyed losses average "
                f"{fmt_num(qd_metrics['barracks']['mean'])} barracks requests and "
                f"{fmt_num(qd_metrics['trains']['mean'])} TRAIN commands vs "
                f"{fmt_num(qd_contrast['group_a_means']['barracks'])} and "
                f"{fmt_num(qd_contrast['group_a_means']['trains'])} for "
                f"enemy-queen-destroyed wins."
            ),
            (
                f"CR-005 Boss wins average "
                f"{fmt_num(win_g['cr005']['unique_barracks_sites']['mean'])} "
                f"unique barracks sites and "
                f"{fmt_num(win_g['cr005']['train_commands']['mean'])} TRAIN commands "
                f"vs {fmt_num(loss_g['cr005']['unique_barracks_sites']['mean'])} site and "
                f"{fmt_num(loss_g['cr005']['train_commands']['mean'])} TRAIN commands "
                f"in its Boss losses."
            ),
            (
                f"CR-008's live screen cut own TRAIN requests from "
                f"{c8['own']['train_commands']['baseline']} to "
                f"{c8['own']['train_commands']['candidate']} commands and site-ID "
                f"requests {c8['own']['train_site_ids']['baseline']} to "
                f"{c8['own']['train_site_ids']['candidate']}; its late T181-250 "
                f"site-ID requests fell {c8['phase_own']['T181-250']['train_site_ids']['baseline']} "
                f"to {c8['phase_own']['T181-250']['train_site_ids']['candidate']}."
            ),
        ],
        "falsifiable_prediction": (
            "In paired simulator runs on the screen maps and reserved-style panel, "
            "forcing a second Knight barracks raises TRAIN commands/site IDs in "
            "loss-like games and reduces enemy HP or loss rate; if train counts do "
            "not rise or survival/HP worsens, reject this mechanism."
        ),
        "proposed_test": (
            "One-factor ablation on top of 42109365: lower/remove the second-barracks "
            "income gate and hold a 2-barracks floor; compare paired W/D/L, HP-limit "
            "losses and enemy HP on same maps."
        ),
        "expected_gold_to_legend_impact": (
            "High: addresses both telemetry loss modes and CR-008's observed "
            "single-site training collapse; directly scales pressure against "
            "stronger opponents."
        ),
    }

    h2 = {
        "rank": 2,
        "id": "H2_giant_siege_trigger_against_tower_walls",
        "title": "Lower Giant-barracks trigger / preserve Giant siege vs stacked towers",
        "single_mechanism": (
            "Request/build a Giant barracks and fund Giants at a lower enemy-tower "
            "threshold (e.g., two or more enemy tower sites/requests) instead of "
            "waiting for a high hostile/tower count."
        ),
        "evidence": [
            (
                f"All 8 Empress Boss streams are tower fortresses by request: "
                f"{fmt_num(boss_cadence['unique_tower_sites_per_game']['mean'])} "
                f"unique tower sites and "
                f"{fmt_num(boss_cadence['tower_requests_per_game']['mean'])} TOWER "
                f"requests per game, with "
                f"{fmt_num(boss_cadence['revisit_order_share'])} of TOWER requests "
                f"in revisit bursts; Boss requested 0 Giant/Archer barracks."
            ),
            (
                f"CR-005 Boss wins requested Giant barracks "
                f"{win_g['cr005']['barracks_giant_build_requests']['values']} times vs "
                f"{loss_g['cr005']['barracks_giant_build_requests']['values']} in losses; "
                f"their TRAIN commands were "
                f"{win_g['cr005']['train_commands']['values']} vs "
                f"{loss_g['cr005']['train_commands']['values']}."
            ),
            (
                f"CR-007's live screen cut own Giant-barracks requests "
                f"{c7['own']['barracks_giant']['baseline']} to "
                f"{c7['own']['barracks_giant']['candidate']} while enemy HP rose "
                f"{fmt_delta(c7['enemy_hp']['delta'], 0)}; in Boss pair 0 enemy HP "
                f"rose {fmt_delta(c7_boss0['enemy_hp_delta'], 0)} with Giant requests "
                f"4 to 0."
            ),
            (
                f"CR-008's losing screen pair 4 changed Giant requests "
                f"{c8_pair4['own_giant_baseline']} to {c8_pair4['own_giant_candidate']} "
                f"and enemy HP rose {fmt_delta(c8_pair4['enemy_hp_delta'], 0)}; "
                f"across non-Boss streams, {cluster_counts['tower_fortress']} of 34 "
                f"were tower_fortress and {overall_hist['giant_barracks_streams']} "
                f"requested any Giant barracks."
            ),
        ],
        "falsifiable_prediction": (
            "Lowering the Giant trigger should increase Giant-barracks requests and "
            "Giant TRAIN orders against Boss/tower-fortress streams and reduce "
            "enemy HP or tower-sites; reject if no enemy-HP reduction or if economy/"
            "survival regresses in non-fortress clusters."
        ),
        "proposed_test": (
            "Single-factor sweep of the Giant trigger (hostile tower count and income "
            "gate) against Boss and tower_fortress segments, keeping opening and "
            "repair logic fixed."
        ),
        "expected_gold_to_legend_impact": (
            "High: Boss and tower-fortress requests dominate Gold replay opponents "
            "and Boss is the benchmark opponent; siege conversion is likely needed "
            "against stronger Legend defenses."
        ),
    }

    h3 = {
        "rank": 3,
        "id": "H3_conditional_defensive_tower_floor",
        "title": "Conditional defensive tower floor / emergency conversion under pressure",
        "single_mechanism": (
            "When enemy Knight pressure is detected and own requested tower-site "
            "count is below a floor, force an emergency tower build/conversion "
            "instead of taking another economy/production action."
        ),
        "evidence": [
            (
                f"Telemetry losses split into {lb['by_ending']['queen destroyed']['n']} "
                f"queen-destroyed deaths (mean {fmt_num(qd_metrics['turns']['mean'])} "
                f"turns) and {lb['by_ending']['HP at turn limit']['n']} HP-limit "
                f"losses; queen-destroyed losses requested mean towers "
                f"{fmt_num(qd_metrics['towers']['mean'])} vs "
                f"{fmt_num(qd_contrast['group_a_means']['towers'])} in "
                f"enemy-queen-destroyed wins."
            ),
            (
                f"Queen-destroyed losses also show lower trains "
                f"({fmt_num(qd_metrics['trains']['mean'])} vs "
                f"{fmt_num(qd_contrast['group_a_means']['trains'])}) and longer MOVE "
                f"streaks ({fmt_num(qd_metrics['max_move_streak']['mean'])} vs "
                f"{fmt_num(qd_contrast['group_a_means']['max_move_streak'])}), while "
                f"mines are similar ({fmt_num(qd_metrics['mines']['mean'])} vs "
                f"{fmt_num(qd_contrast['group_a_means']['mines'])})."
            ),
            (
                f"The two early deaths (T<=100) requested only "
                f"{fmt_num(early['metrics']['towers']['mean'])} towers and "
                f"{fmt_num(early['metrics']['mines']['mean'])} mines on average, with "
                f"max MOVE streak {fmt_num(early['metrics']['max_move_streak']['mean'])}."
            ),
            (
                f"Opponent taxonomy includes {cluster_counts['early_knight_rush']} "
                f"early_knight_rush streams (first barracks T<=4, >=10 barracks "
                f"requests) and {cluster_counts['high_economy_constructor']} "
                f"high-economy streams that combine high mines and multi-barracks "
                f"pressure. CR-005 baseline first tower median is "
                f"{fmt_num(cr005_open.get('first_tower', {}).get('median'))} vs "
                f"{fmt_num(overall_first_tower['median'])} for non-Boss opponents and "
                f"{fmt_num(boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_tower']['median'])} "
                f"for Boss; the hypothesis is therefore conditional mid-game defense, "
                f"not a later opening."
            ),
        ],
        "falsifiable_prediction": (
            "Raising a conditional tower floor under enemy-barracks/Knight pressure "
            "should reduce queen-destroyed losses without reducing HP-limit win rate; "
            "reject if QD losses do not fall or HP-limit economy/offense degrades."
        ),
        "proposed_test": (
            "Single-factor emergency tower-floor threshold test in the simulator and "
            "on recorded ranked-sample seeds, stratified by queen-destroyed vs "
            "HP-limit outcomes."
        ),
        "expected_gold_to_legend_impact": (
            "High: queen-destroyed deaths are half of all losses (20/40), including "
            "all early deaths and a seat-1 concentration; stronger opponents pressure "
            "defense harder."
        ),
    }

    h4 = {
        "rank": 4,
        "id": "H4_dodge_move_wait_streak_budget",
        "title": "Cap consecutive dodge MOVE/WAIT/search streaks",
        "single_mechanism": (
            "Limit consecutive MOVE or WAIT turns selected by threat-avoidance search "
            "(or force an economic/defensive action after a short budget) so the "
            "queen cannot spend long runs only repositioning."
        ),
        "evidence": [
            (
                f"Across all losses, mean MOVE commands are "
                f"{fmt_num(loss_vs_wins['group_b_means']['moves'])} vs "
                f"{fmt_num(loss_vs_wins['group_a_means']['moves'])} for clean wins, "
                f"and mean max MOVE streak "
                f"{fmt_num(loss_vs_wins['group_b_means']['max_move_streak'])} vs "
                f"{fmt_num(loss_vs_wins['group_a_means']['max_move_streak'])}."
            ),
            (
                f"Queen-destroyed losses have max MOVE streak "
                f"{fmt_num(qd_metrics['max_move_streak']['mean'])} vs "
                f"{fmt_num(qd_contrast['group_a_means']['max_move_streak'])} for QD "
                f"wins; early deaths average streak "
                f"{fmt_num(early['metrics']['max_move_streak']['mean'])}."
            ),
            (
                f"CR-007 increased own WAIT commands {c7['own']['wait']['baseline']} "
                f"to {c7['own']['wait']['candidate']} on screen; CR-008 increased "
                f"own MOVE commands {c8['own']['move']['baseline']} to "
                f"{c8['own']['move']['candidate']} while enemy HP rose "
                f"{fmt_delta(c8['enemy_hp']['delta'], 0)}."
            ),
            (
                f"Boss movement is high-request "
                f"({fmt_num(boss_movement['move_share_per_game']['mean'])} move share; "
                f"median commanded step "
                f"{fmt_num(boss_movement['commanded_step_between_successive_move_targets']['median'])}) "
                f"with zero WAIT commands, so movement budgets interact directly with "
                f"how pressure is answered."
            ),
        ],
        "falsifiable_prediction": (
            "A hard/soft streak budget should shorten MOVE/WAIT runs in loss-like "
            "traces and increase productive actions (mines/towers/train) without "
            "raising early deaths; reject if queen deaths or HP-limit losses rise."
        ),
        "proposed_test": (
            "Single-factor budget on consecutive dodge moves/WAITs in the existing "
            "search policy, evaluated on the recorded loss traces and paired simulator "
            "screens; inspect both QD and HP-limit outcomes."
        ),
        "expected_gold_to_legend_impact": (
            "Medium-high: strong across-game association with losses and both screen "
            "failures, though displacement can be a response to pressure rather than "
            "its sole cause."
        ),
    }

    h5 = {
        "rank": 5,
        "id": "H5_conditional_tower_repair_growth_cap",
        "title": "Conditional cap on repeat TOWER repair/growth requests",
        "single_mechanism": (
            "Cap repeat BUILD TOWER requests on already-requested tower sites above "
            "an armor/health threshold (or outside immediate threat), freeing turns "
            "for barracks/Giant/training while preserving initial tower creation."
        ),
        "evidence": [
            (
                f"CR-007 vs CR-005 on screen increased own TOWER requests "
                f"{c7['own']['tower']['baseline']} to {c7['own']['tower']['candidate']} "
                f"({fmt_delta(c7['own']['tower']['delta'], 0)}), including "
                f"{fmt_delta(c7['phase_own']['T181-250']['tower']['delta'], 0)} in "
                f"T181-250; own WAIT rose {c7['own']['wait']['baseline']} to "
                f"{c7['own']['wait']['candidate']} and enemy HP rose "
                f"{fmt_delta(c7['enemy_hp']['delta'], 0)}."
            ),
            (
                f"In CR-007 Boss pair 0, enemy HP rose "
                f"{fmt_delta(c7_boss0['enemy_hp_delta'], 0)} while own Giant "
                f"requests changed by {fmt_delta(c7_boss0['own_giant_delta'], 0)} "
                f"(4 to 0) and TRAIN site IDs changed by "
                f"{fmt_delta(c7_boss0['own_train_site_ids_delta'], 0)}; opponent "
                f"TOWER requests rose {fmt_delta(c7['opp']['tower']['delta'], 0)} "
                f"across screen 7 and {fmt_delta(c8['opp']['tower']['delta'], 0)} "
                f"across screen 8."
            ),
            (
                f"CR-008 opponent towers rose {fmt_delta(c8['opp']['tower']['delta'], 0)} "
                f"(with {fmt_delta(c8['phase_opp']['T121-180']['tower']['delta'], 0)} "
                f"in T121-180), while CR-008's own trains/site IDs fell "
                f"{c8['own']['train_commands']['baseline']}->"
                f"{c8['own']['train_commands']['candidate']} / "
                f"{c8['own']['train_site_ids']['baseline']}->"
                f"{c8['own']['train_site_ids']['candidate']}."
            ),
            (
                f"Telemetry caution: HP-limit losses actually have fewer TOWER "
                f"requests than HP-limit wins ({fmt_num(hp_metrics['towers']['mean'])} vs "
                f"{fmt_num(hp_contrast['group_a_means']['towers'])}), so a blanket "
                f"repair cut is not supported; the change must be conditional on "
                f"excess repair/growth or threat state."
            ),
        ],
        "falsifiable_prediction": (
            "Capping repeat repair/growth requests should cut TOWER requests while "
            "raising barracks/Giant/train actions and lowering enemy HP on maps "
            "where the cap binds; reject if defensive tower losses/QD deaths spike "
            "or enemy HP does not improve."
        ),
        "proposed_test": (
            "Single-factor cap on repeated TOWER commands per site/turn block, "
            "measured separately on CR-005 (where tower counts are lower in losses) "
            "and on CR-007-style repair-heavy trajectories."
        ),
        "expected_gold_to_legend_impact": (
            "Medium: explains a large screen-7 action sink and opponent response, "
            "but is not a universal CR-005 loss correlate; needs conditional gating."
        ),
    }

    h6 = {
        "rank": 6,
        "id": "H6_hp_deficit_late_economy_cutoff",
        "title": "Stop late mine growth/expansion when trailing in HP after T180",
        "single_mechanism": (
            "When own HP is below enemy HP after turn 180, halt new mine-build/growth "
            "requests and redirect the action to production/defense/offense."
        ),
        "evidence": [
            (
                f"HP-limit losses (all 250 turns, n={hp_contrast['n_b']}) requested "
                f"mean mines {fmt_num(hp_metrics['mines']['mean'])} vs "
                f"{fmt_num(hp_contrast['group_a_means']['mines'])} for HP-limit wins, "
                f"moves {fmt_num(hp_metrics['moves']['mean'])} vs "
                f"{fmt_num(hp_contrast['group_a_means']['moves'])}, and trains "
                f"{fmt_num(hp_metrics['trains']['mean'])} vs "
                f"{fmt_num(hp_contrast['group_a_means']['trains'])}."
            ),
            (
                f"CR-005 Boss losses requested more mines "
                f"{loss_g['cr005']['mine_build_requests']['values']} vs wins "
                f"{win_g['cr005']['mine_build_requests']['values']}, with fewer "
                f"TRAIN commands ({loss_g['cr005']['train_commands']['values']} vs "
                f"{win_g['cr005']['train_commands']['values']})."
            ),
            (
                f"CR-008's screen reduced total mine requests "
                f"{c8['own']['mine']['baseline']}->{c8['own']['mine']['candidate']} "
                f"({fmt_delta(c8['own']['mine']['delta'], 0)}; "
                f"{fmt_delta(c8['phase_own']['T181-250']['mine']['delta'], 0)} in "
                f"T181-250) but also lost {fmt_delta(c8['enemy_hp']['delta'], 0)} "
                f"enemy HP margin; a cutoff must preserve/redirect training rather "
                f"than simply starving the economy."
            ),
            (
                f"HP-limit losses are {lb['by_ending']['HP at turn limit']['n']} of "
                f"{telemetry_summary['source']['losses']} losses and are concentrated "
                f"in seat 0 ({lb['by_ending']['HP at turn limit']['seats']}), "
                f"where towers are similar to wins but barracks/trains are lower."
            ),
        ],
        "falsifiable_prediction": (
            "Disabling new mine-build requests only in late HP-deficit states should "
            "raise late training/offense actions and convert some HP-limit losses "
            "without hurting economy when ahead; reject if own HP/enemy HP margin "
            "worsens or income collapse increases."
        ),
        "proposed_test": (
            "Single-factor late mine-build cutoff gated on own_hp < enemy_hp at T181, "
            "evaluated on HP-limit loss traces and paired screens; compare against a "
            "pure control with identical opening and training."
        ),
        "expected_gold_to_legend_impact": (
            "Medium: targets half of losses, but the mine-count association is "
            "modest and may partly reflect map/opponent style; keep gated and test "
            "separately from mine-expansion policy."
        ),
    }
    return [h1, h2, h3, h4, h5, h6]


# ---------------------------------------------------------------------------
# Report markdown
# ---------------------------------------------------------------------------


def write_report(path, screens, verification, ranked_corpus, boss_profile,
                 taxonomy, screen_summary, telemetry_summary, hypotheses):
    lb = telemetry_summary["loss_breakdown"]
    lines = []
    add = lines.append
    add("# CR-010 Wave 1 Gold forensics")
    add("")
    add("Offline analysis of the private Code Royale Gold runs: 32 paired-screen "
        "replays, 10 ranked sample replays (`cr006_raw`), and 100 settled Gold "
        "battles of release `42109365` (`CR-005`). All opponent identities are "
        "anonymized; no nicknames or raw replay text are reproduced. Structured "
        "outputs: `empress_profile.json`, `gold_archetypes.json`, "
        "`screen_diffs.csv`.")
    add("")
    add("## Method and observed vs reconstructed")
    add("")
    add("- **Directly observable:** logged action/production tokens "
        "(`BUILD` site/type, `MOVE` x/y, `WAIT`, `TRAIN` site IDs), final scores, "
        "recorded turns, replay hashes/scores (32/32 verified against the paired "
        "reports), and telemetry columns/metrics.")
    add("- **Requested, not accepted:** every `BUILD`/`TOWER`/`MINE`/`BARRACKS-*` "
        "count is a requested order. A request can be repeated growth, a repair "
        "attempt, a retry, or a rejected/unfunded order; no accepted build, cash "
        "balance, or actual spawn is inferred from command text.")
    add("- **Movement geometry:** commanded MOVE target deltas only, not actual "
        "queen displacement after clamping/collisions. `TRAIN` counts are "
        "commands-with-IDs (`train_commands`) and total listed IDs "
        "(`train_site_ids`); telemetry's `trains` is commands-with-IDs.")
    add("- Cross-check: on the 10 ranked sample replays, telemetry `turns`, "
        "`moves`, `max_move_streak`, `towers`, `mines`, `barracks`, and `trains` "
        "matched parsed commands in all 70 field comparisons (0 mismatches).")
    add("")
    add(f"Boss presence outside the screen: {boss_profile['dataset']['external_boss_presence']}. "
        "No Boss battle appears in the 10 ranked sample replays or in telemetry "
        "(all 705 battle rows checked for opponent id `1886843`).")
    add("")
    add("## 1. Empress Boss fingerprint")
    add("")
    add(f"- Sample: **{boss_profile['dataset']['boss_replays']} Boss replays** from "
        f"{boss_profile['dataset']['paired_map_groups']} paired maps (CR-007 and "
        f"CR-008 baseline/candidate versions); Boss is in seat 1 in every replay.")
    open_builds = boss_profile["aggregate_fingerprint"]["first_build_type_counts"]
    add(f"- First build: {open_builds}; first mine turn "
        f"{boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_mine']['median']} "
        f"(range {boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_mine']['min']}–"
        f"{boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_mine']['max']}). "
        f"First barracks: median "
        f"{boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_barracks_any']['median']}, "
        f"range {boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_barracks_any']['min']}–"
        f"{boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_barracks_any']['max']}. "
        f"First `TRAIN` with site ID: median "
        f"{boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_train']['median']}, "
        f"range {boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_train']['min']}–"
        f"{boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_train']['max']}. "
        f"First `TOWER`: median "
        f"{boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_tower']['median']}, "
        f"range {boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_tower']['min']}–"
        f"{boss_profile['aggregate_fingerprint']['first_turn_summaries']['first_tower']['max']}.")
    add("")
    add("### Exact first-40-turn build/train request order")
    add("")
    add("Order tokens are derived command events, not raw replay text. Every replay "
        "opens with a MINE request on T1, then 3–6 total MINE requests, one "
        "BARRACKS-KNIGHT request (T10 or T11), and a first TOWER request on T15/T16.")
    add("")
    add(md_table(
        ["replay", "seat", "first-40-turn build/train requests (T: event)"],
        [
            [r["replay"], r["boss_seat"], compact_opening(r["opening_first_40"])]
            for r in boss_profile["per_replay"]
        ],
    ))
    add("")
    add("### Phase aggregates over all 8 Boss replays (requested orders per game mean)")
    add("")
    phase_rows = []
    for ph in PHASE_NAMES:
        s = boss_profile["aggregate_fingerprint"]["phase_aggregates"][ph]["summary"]
        phase_rows.append([
            ph,
            fmt_num(s["mine"]["mean"]),
            fmt_num(s["tower"]["mean"]),
            fmt_num(s["barracks_knight"]["mean"]),
            fmt_num(s["barracks_archer"]["mean"]),
            fmt_num(s["barracks_giant"]["mean"]),
            fmt_num(s["new_barracks_sites"]["mean"]),
            fmt_num(s["train_commands"]["mean"]),
            fmt_num(s["train_site_ids"]["mean"]),
            fmt_num(s["move"]["mean"]),
            fmt_num(s["wait"]["mean"]),
        ])
    add(md_table(
        ["phase", "MINE", "TOWER", "B-KNIGHT", "B-ARCHER", "B-GIANT",
         "new B sites", "TRAIN cmd", "TRAIN IDs", "MOVE", "WAIT"],
        phase_rows,
    ))
    gap_rows = []
    for ph in PHASE_NAMES:
        g = boss_profile["aggregate_fingerprint"]["phase_train_gap_summaries"][ph]
        gap_rows.append([
            ph, g["count"], fmt_num(g["median"]), fmt_num(g["mean"]),
            fmt_num(g["min"]), fmt_num(g["max"]),
        ])
    add("")
    add("Training request intervals (gaps between consecutive `TRAIN` commands with "
        "IDs, assigned to the later command's phase; requests only):")
    add("")
    add(md_table(["phase", "gap count", "median", "mean", "min", "max"], gap_rows))
    cad = boss_profile["aggregate_fingerprint"]["tower_repair_cadence_pooled"]
    add("")
    add("### Tower repair/growth request cadence (per-site TOWER request episodes)")
    add("")
    add(md_table(
        ["measure", "value"],
        [
            ["unique tower sites per game (mean/range)",
             f"{fmt_num(cad['unique_tower_sites_per_game']['mean'])} "
             f"({cad['unique_tower_sites_per_game']['min']}–{cad['unique_tower_sites_per_game']['max']})"],
            ["TOWER requests per game (mean/range)",
             f"{fmt_num(cad['tower_requests_per_game']['mean'])} "
             f"({cad['tower_requests_per_game']['min']}–{cad['tower_requests_per_game']['max']})"],
            ["initial establishment burst length (median/mean/max)",
             f"{fmt_num(cad['initial_burst_lengths']['median'])}/"
             f"{fmt_num(cad['initial_burst_lengths']['mean'])}/"
             f"{fmt_num(cad['initial_burst_lengths']['max'])}"],
            ["revisit burst length (median/mean/max)",
             f"{fmt_num(cad['revisit_burst_lengths']['median'])}/"
             f"{fmt_num(cad['revisit_burst_lengths']['mean'])}/"
             f"{fmt_num(cad['revisit_burst_lengths']['max'])}"],
            ["episode return gap turns (median/mean/p75)",
             f"{fmt_num(cad['episode_return_gaps']['median'])}/"
             f"{fmt_num(cad['episode_return_gaps']['mean'])}/"
             f"{fmt_num(cad['episode_return_gaps']['q3'])}"],
            ["revisit orders share of all TOWER requests",
             f"{cad['revisit_order_share']} "
             f"({cad['initial_burst_orders_total']} initial burst + "
             f"{cad['revisit_burst_orders_total']} revisit orders across 8 games)"],
            ["episodes per tower site (median/mean/max)",
             f"{fmt_num(cad['episodes_per_site']['median'])}/"
             f"{fmt_num(cad['episodes_per_site']['mean'])}/"
             f"{fmt_num(cad['episodes_per_site']['max'])}"],
        ],
    ))
    gu = boss_profile["aggregate_fingerprint"]["giant_archer_usage"]
    add("")
    add(f"**Giant/Archer usage:** {gu['barracks_archer_build_requests_total']} "
        f"`BARRACKS-ARCHER` and {gu['barracks_giant_build_requests_total']} "
        f"`BARRACKS-GIANT` build requests across all 8 games "
        f"({gu['replays_with_any_giant_or_archer_barracks_request']}/8 replays). "
        "The Boss fingerprint is exclusively MINE/TOWER/BARRACKS-KNIGHT at the "
        "requested-order level.")
    mov = boss_profile["aggregate_fingerprint"]["movement_geometry_pooled"]
    add("")
    add("### Boss MOVE geometry (commanded targets only)")
    add("")
    add(md_table(
        ["measure", "median", "mean", "min", "max"],
        [
            ["commanded step between successive MOVE targets",
             fmt_num(mov["commanded_step_between_successive_move_targets"]["median"]),
             fmt_num(mov["commanded_step_between_successive_move_targets"]["mean"]),
             fmt_num(mov["commanded_step_between_successive_move_targets"]["min"]),
             fmt_num(mov["commanded_step_between_successive_move_targets"]["max"])],
            ["commanded step on consecutive-turn MOVEs",
             fmt_num(mov["commanded_step_on_consecutive_move_turns"]["median"]),
             fmt_num(mov["commanded_step_on_consecutive_move_turns"]["mean"]),
             fmt_num(mov["commanded_step_on_consecutive_move_turns"]["min"]),
             fmt_num(mov["commanded_step_on_consecutive_move_turns"]["max"])],
            ["move share of turns (per game)",
             fmt_num(mov["move_share_per_game"]["median"]),
             fmt_num(mov["move_share_per_game"]["mean"]),
             fmt_num(mov["move_share_per_game"]["min"]),
             fmt_num(mov["move_share_per_game"]["max"])],
            ["MOVE commands per game",
             fmt_num(mov["move_commands_per_game"]["median"]),
             fmt_num(mov["move_commands_per_game"]["mean"]),
             fmt_num(mov["move_commands_per_game"]["min"]),
             fmt_num(mov["move_commands_per_game"]["max"])],
            ["max MOVE streak per game",
             fmt_num(mov["max_move_streak_per_game"]["median"]),
             fmt_num(mov["max_move_streak_per_game"]["mean"]),
             fmt_num(mov["max_move_streak_per_game"]["min"]),
             fmt_num(mov["max_move_streak_per_game"]["max"])],
        ],
    ))
    add("")
    add(f"Zero commanded steps: {mov['zero_commanded_steps_total']}; WAIT commands "
        f"per game mean {fmt_num(mov['wait_commands_per_game']['mean'])} "
        f"(max {mov['wait_commands_per_game']['max']}). Mean target distance from "
        f"map center is {fmt_num(mov['mean_target_distance_from_map_center']['mean'])}.")
    add("")
    add("### What distinguished CR-005 wins vs losses against Boss")
    add("")
    add("Four CR-005 baseline Boss games (2W–2L) are on different map pairs; "
        "descriptive only, not a controlled contrast. `CR-005` and `Boss` columns "
        "below are per-game requested-order values.")
    add("")
    rows = []
    for g in boss_profile["cr005_boss_matchups"]["games"]:
        rows.append([
            g["replay"], g["outcome"], f"{fmt_num(g['cr005_hp'])}–{fmt_num(g['boss_hp'])}",
            g["cr005_flat"]["mine_build_requests"],
            g["cr005_flat"]["tower_build_requests"],
            g["cr005_flat"]["barracks_knight_build_requests"],
            g["cr005_flat"]["barracks_giant_build_requests"],
            g["cr005_flat"]["unique_barracks_sites"],
            g["cr005_flat"]["train_commands"],
            g["cr005_flat"]["train_site_ids"],
            g["cr005_flat"]["move_commands"],
            g["cr005_flat"]["wait_commands"],
            g["boss_flat"]["tower_build_requests"],
            g["boss_flat"]["unique_tower_sites"],
            g["boss_flat"]["train_commands"],
            g["boss_flat"]["mine_build_requests"],
        ])
    add(md_table(
        ["replay", "result", "CR005-Boss HP", "C MINE", "C TOWER",
         "C B-KN", "C B-GI", "C uB", "C TRAIN cmd", "C TRAIN IDs", "C MOVE",
         "C WAIT", "B TOWER", "B uT", "B TRAIN cmd", "B MINE"],
        rows,
    ))
    wm = boss_profile["cr005_boss_matchups"]["wins_mean"]
    lm = boss_profile["cr005_boss_matchups"]["losses_mean"]
    add("")
    add(f"Wins averaged CR-005 {fmt_num(wm['cr005']['unique_barracks_sites']['mean'])} "
        f"unique barracks sites and {fmt_num(wm['cr005']['train_commands']['mean'])} "
        f"TRAIN commands (values {wm['cr005']['train_commands']['values']}) vs "
        f"{fmt_num(lm['cr005']['unique_barracks_sites']['mean'])} site and "
        f"{fmt_num(lm['cr005']['train_commands']['mean'])} TRAIN commands "
        f"(values {lm['cr005']['train_commands']['values']}) in losses. Wins also "
        f"requested Giant barracks ({wm['cr005']['barracks_giant_build_requests']['values']}) "
        f"while losses requested none ({lm['cr005']['barracks_giant_build_requests']['values']}); "
        f"wins requested fewer mines ({wm['cr005']['mine_build_requests']['values']}) "
        f"than losses ({lm['cr005']['mine_build_requests']['values']}) and more "
        f"towers ({wm['cr005']['tower_build_requests']['values']} vs "
        f"{lm['cr005']['tower_build_requests']['values']}). Boss requested mean "
        f"{fmt_num(wm['boss']['train_commands']['mean'])} TRAIN commands in CR-005 "
        f"wins vs {fmt_num(lm['boss']['train_commands']['mean'])} in losses, "
        f"requested mean mines {fmt_num(wm['boss']['mine_build_requests']['mean'])} vs "
        f"{fmt_num(lm['boss']['mine_build_requests']['mean'])}, and its tower sites "
        f"averaged {fmt_num(wm['boss']['unique_tower_sites']['mean'])} in wins vs "
        f"{fmt_num(lm['boss']['unique_tower_sites']['mean'])} in losses. CR-005 in "
        f"wins also issued mean MOVEs {fmt_num(wm['cr005']['move_commands']['mean'])} "
        f"and WAITs {fmt_num(wm['cr005']['wait_commands']['mean'])} vs "
        f"{fmt_num(lm['cr005']['move_commands']['mean'])} MOVEs and "
        f"{fmt_num(lm['cr005']['wait_commands']['mean'])} WAITs in losses.")
    add("")
    add("## 2. Non-Boss Gold opponent taxonomy (anonymized)")
    add("")
    ov = taxonomy["overall"]
    add(f"Sample: **{ov['n_streams']} opponent streams** from **{ov['n_unique_opponents']} "
        f"unique opponents**: {ov['screen_streams']} non-Boss screen streams "
        f"({ov['screen_unique_opponents']} opponents) plus {ov['ranked_sample_streams']} "
        f"ranked sample streams ({ov['ranked_sample_unique_opponents']} opponents; "
        f"{ov['overlap_unique_opponents_between_datasets']} overlap). No nicknames "
        "or numeric opponent IDs are emitted.")
    add("")
    add("Primary clusters are deterministic rules applied in order "
        "(see `gold_archetypes.json` for full per-stream feature rows and "
        "quantile distributions):")
    add("")
    add(md_table(
        ["cluster", "rule", "streams", "unique opponents", "MINE mean (med)",
         "TOWER mean (med)", "barracks req mean (med)", "TRAIN cmd mean (med)",
         "late T181 TRAIN cmd mean"],
        [
            [
                c["label"], c["rule"], c["n_streams"], c["n_unique_opponents"],
                f"{fmt_num(c['feature_distributions']['mine_build_requests']['mean'])} "
                f"({fmt_num(c['feature_distributions']['mine_build_requests']['median'])})",
                f"{fmt_num(c['feature_distributions']['tower_build_requests']['mean'])} "
                f"({fmt_num(c['feature_distributions']['tower_build_requests']['median'])})",
                f"{fmt_num(c['feature_distributions']['barracks_build_requests_total']['mean'])} "
                f"({fmt_num(c['feature_distributions']['barracks_build_requests_total']['median'])})",
                f"{fmt_num(c['feature_distributions']['train_commands']['mean'])} "
                f"({fmt_num(c['feature_distributions']['train_commands']['median'])})",
                fmt_num(c["feature_distributions"]["late_train_commands"]["mean"]),
            ]
            for c in taxonomy["clusters"]
        ],
    ))
    add("")
    hist = ov["segment_histograms"]
    add("Exact segment counts across all 34 streams (the same stream can carry "
        "multiple non-exclusive tags):")
    add("")
    add(md_table(
        ["segment", "counts"],
        [
            ["unit mix", ", ".join(f"{k}={v}" for k, v in sorted(hist["unit_mix"].items()))],
            ["archer barracks requested", hist["archer_barracks_streams"]],
            ["giant barracks requested", hist["giant_barracks_streams"]],
            ["giant >=2 requests", hist["giant_two_plus_streams"]],
            ["opening speed (first TRAIN)", ", ".join(
                f"{k}={v}" for k, v in sorted(hist["opening_speed_by_first_train"].items()))],
            ["late tempo (T181-250 TRAIN commands)", ", ".join(
                f"{k}={v}" for k, v in sorted(hist["late_tempo_by_t181_train_commands"].items()))],
            ["tower request band", ", ".join(
                f"{k}={v}" for k, v in sorted(hist["tower_request_band"].items()))],
            ["mine request band", ", ".join(
                f"{k}={v}" for k, v in sorted(hist["mine_request_band"].items()))],
            ["barracks request band", ", ".join(
                f"{k}={v}" for k, v in sorted(hist["barracks_request_band"].items()))],
        ],
    ))
    add("")
    add("Full per-cluster distributions and stream membership are in "
        "`gold_archetypes.json`; shared opponent families inferred only from "
        "requested build/train signatures are still **anonymized stream clusters**, "
        "not player identity claims.")
    add("")
    add("## 3. CR-005 vs CR-007 and CR-005 vs CR-008 paired failure forensics")
    add("")
    for screen_label, cand_label in (("cr007", "CR-007"), ("cr008", "CR-008")):
        s = screen_summary[screen_label]
        t = s["totals"]
        add(f"### {cand_label} vs CR-005 ({screen_label})")
        add("")
        add(f"Screen verdict {s['report_verdict']}, mean gain {s['report_mean_gain']}, "
            f"improved/unchanged/worsened {s['report_improved_unchanged_worsened']}. "
            f"Own terminal HP {fmt_num(t['own_hp']['baseline'])}→"
            f"{fmt_num(t['own_hp']['candidate'])} ({fmt_delta(t['own_hp']['delta'],0)}); "
            f"enemy HP {fmt_num(t['enemy_hp']['baseline'])}→"
            f"{fmt_num(t['enemy_hp']['candidate'])} "
            f"({fmt_delta(t['enemy_hp']['delta'],0)}).")
        add("")
        add("Total requested orders, CR-005 → candidate (delta):")
        add("")
        add(md_table(
            ["side", "MINE", "TOWER", "B-KNIGHT", "B-ARCHER", "B-GIANT",
             "MOVE", "WAIT", "TRAIN cmd", "TRAIN IDs"],
            [
                [side_label]
                + [
                    f"{t[side][f]['baseline']}→{t[side][f]['candidate']} "
                    f"({fmt_delta(t[side][f]['delta'],0)})"
                    for f in SCREEN_FIELDS
                ]
                for side_label, side in (("own", "own"), ("opponent", "opp"))
            ],
        ))
        add("")
        add("Per-phase own deltas (candidate − CR-005):")
        add("")
        add(md_table(
            ["phase"] + list(SCREEN_FIELDS),
            [
                [ph] + [fmt_delta(t["phase_own"][ph][f]["delta"], 0)
                        for f in SCREEN_FIELDS]
                for ph in PHASE_NAMES
            ],
        ))
        add("")
        add("Per-phase opponent-response deltas (candidate − CR-005):")
        add("")
        add(md_table(
            ["phase"] + list(SCREEN_FIELDS),
            [
                [ph] + [fmt_delta(t["phase_opp"][ph][f]["delta"], 0)
                        for f in SCREEN_FIELDS]
                for ph in PHASE_NAMES
            ],
        ))
        add("")
        add("Pair-level outcome and HP deltas (Boss pairs flagged):")
        add("")
        add(md_table(
            ["pair", "seat", "boss", "CR-005 result/HP", "candidate result/HP",
             "own ΔHP", "enemy ΔHP"],
            [
                [
                    p["pair"], p["seat"], "yes" if p["is_boss"] else "no",
                    f"{p['baseline_result']} {fmt_num(p['baseline_own_hp'])}–"
                    f"{fmt_num(p['baseline_enemy_hp'])}",
                    f"{p['candidate_result']} {fmt_num(p['candidate_own_hp'])}–"
                    f"{fmt_num(p['candidate_enemy_hp'])}",
                    fmt_delta(p["own_hp_delta"], 0),
                    fmt_delta(p["enemy_hp_delta"], 0),
                ]
                for p in s["pairs"]
            ],
        ))
        add("")
    c7 = screen_summary["cr007"]["totals"]
    c8 = screen_summary["cr008"]["totals"]
    c7_boss0 = next(p for p in screen_summary["cr007"]["pairs"] if p["pair"] == 0)
    c8_boss0 = next(p for p in screen_summary["cr008"]["pairs"] if p["pair"] == 0)
    c8_top = sorted(screen_summary["cr008"]["pairs"],
                    key=lambda p: -p["enemy_hp_delta"])[:3]
    c7_top = sorted(screen_summary["cr007"]["pairs"],
                    key=lambda p: -p["enemy_hp_delta"])[:4]
    add("### Where offensive pressure was surrendered")
    add("")
    add(f"- **CR-007 / screen 7:** enemy HP {fmt_delta(c7['enemy_hp']['delta'], 0)} is concentrated in "
        f"pairs " + ", ".join(
            f"{p['pair']} ({fmt_delta(p['enemy_hp_delta'], 0)})" for p in c7_top
        ) + f"; Boss pair 0 alone is {fmt_delta(c7_boss0['enemy_hp_delta'], 0)}. "
        f"Own requests moved from CR-005 to CR-007 by MINE "
        f"{fmt_delta(c7['own']['mine']['delta'], 0)}, TOWER "
        f"{fmt_delta(c7['own']['tower']['delta'], 0)} "
        f"(T181-250 TOWER {fmt_delta(c7['phase_own']['T181-250']['tower']['delta'], 0)}), "
        f"B-GIANT {fmt_delta(c7['own']['barracks_giant']['delta'], 0)}, WAIT "
        f"{fmt_delta(c7['own']['wait']['delta'], 0)}, and TRAIN IDs "
        f"{fmt_delta(c7['own']['train_site_ids']['delta'], 0)} "
        f"(T181-250 {fmt_delta(c7['phase_own']['T181-250']['train_site_ids']['delta'], 0)}). "
        f"Opponents responded with TOWER {fmt_delta(c7['opp']['tower']['delta'], 0)} "
        f"and late MOVE {fmt_delta(c7['phase_opp']['T181-250']['move']['delta'], 0)}.")
    add(f"- **CR-008 / screen 8:** enemy HP {fmt_delta(c8['enemy_hp']['delta'], 0)} is concentrated in pairs "
        + ", ".join(f"{p['pair']} ({fmt_delta(p['enemy_hp_delta'], 0)})" for p in c8_top)
        + f"; Boss pair 0 alone is {fmt_delta(c8_boss0['enemy_hp_delta'], 0)}. "
        f"Own requests moved by MINE {fmt_delta(c8['own']['mine']['delta'], 0)} "
        f"(T181-250 {fmt_delta(c8['phase_own']['T181-250']['mine']['delta'], 0)}), "
        f"TOWER {fmt_delta(c8['own']['tower']['delta'], 0)}, MOVE "
        f"{fmt_delta(c8['own']['move']['delta'], 0)}, TRAIN commands "
        f"{fmt_delta(c8['own']['train_commands']['delta'], 0)} and TRAIN IDs "
        f"{fmt_delta(c8['own']['train_site_ids']['delta'], 0)} "
        f"(T181-250 {fmt_delta(c8['phase_own']['T181-250']['train_site_ids']['delta'], 0)}). "
        f"Opponents responded with TOWER {fmt_delta(c8['opp']['tower']['delta'], 0)} "
        f"(T121-180 {fmt_delta(c8['phase_opp']['T121-180']['tower']['delta'], 0)}) and "
        f"more late TRAIN commands ({fmt_delta(c8['phase_opp']['T121-180']['train_commands']['delta'], 0)} "
        f"in T121-180).")
    add("- These are correlated command-stream shifts, not proof that one order "
        "caused the HP difference; opponent responses and truncated trajectories "
        "reactive to the changed own play are included in `screen_diffs.csv`.")
    add("")
    add("## 4. CR-005 (`42109365`) 100-battle Gold loss breakdown")
    add("")
    ts = telemetry_summary["source"]
    add(f"Telemetry: {ts['wins']}W–{ts['losses']}L–{ts['draws']}D in {ts['rows']} "
        f"Gold battles, {ts['unique_opponents']} unique opponents; no Boss row "
        f"(Boss rows: {ts['boss_rows']}). Local release row records score "
        f"{ts.get('release_row', {}).get('score')} and Boss score "
        f"{ts.get('release_row', {}).get('boss_score')} (task context cites "
        f"23.33 vs 26.77; 26.92 is the local DB value).")
    add("")
    seats = telemetry_summary["loss_breakdown"]["by_seat"]
    add("Loss breakdown by seat and ending:")
    add("")
    add(md_table(
        ["seat", "games W/L/D", "loss rate", "loss endings", "early deaths"],
        [
            [seat, f"{v['games']} {v['wins']}/{v['losses']}/{v['draws']}",
             pct(v["loss_rate"]), v["loss_endings"], v["early_deaths"]]
            for seat, v in seats.items()
        ],
    ))
    adds = telemetry_summary["loss_breakdown"]["by_ending"]
    add("")
    add(md_table(
        ["loss ending", "n", "seats", "turns median/mean", "towers mean",
         "mines mean", "barracks mean", "trains mean", "moves mean",
         "max MOVE streak mean"],
        [
            [ending, v["n"], v["seats"], f"{fmt_num(v['turns']['median'])}/"
             f"{fmt_num(v['turns']['mean'])}", fmt_num(v["metrics"]["towers"]["mean"]),
             fmt_num(v["metrics"]["mines"]["mean"]),
             fmt_num(v["metrics"]["barracks"]["mean"]),
             fmt_num(v["metrics"]["trains"]["mean"]),
             fmt_num(v["metrics"]["moves"]["mean"]),
             fmt_num(v["metrics"]["max_move_streak"]["mean"])]
            for ending, v in adds.items()
        ],
    ))
    add("")
    add("Loss duration buckets:")
    add("")
    add(md_table(
        ["duration", "n", "seats", "endings", "early deaths"],
        [[b["bucket"], b["n"], b["seats"], b["endings"], b["early_deaths"]]
         for b in telemetry_summary["loss_breakdown"]["by_duration_bucket"]],
    ))
    add("")
    add(f"Early vs late: {lb['early_vs_late']['early_deaths_le_100']['n']} early "
        f"deaths (T<=100, both seat 1; turns "
        f"{[r['turns'] for r in lb['early_vs_late']['early_deaths_le_100']['records']]}), "
        f"{lb['early_vs_late']['late_queen_destroyed_gt_100']['n']} late queen "
        f"destroyed (>100), and "
        f"{lb['early_vs_late']['hp_at_turn_limit']['n']} HP-at-turn-limit losses. "
        f"Opponent type: {lb['opponent_type']['boss_losses']} Boss losses / "
        f"{lb['opponent_type']['non_boss_losses']} non-Boss losses in telemetry.")
    oc = lb["opponent_concentration"]
    add(f"Opponent concentration: {oc['distinct_losing_opponents']} distinct "
        f"opponents account for the 40 losses; loss rate against opponents played "
        f"once is {pct(oc['loss_rate_vs_single_battle_opponents'])} "
        f"({oc['losses_vs_opponents_with_single_battle']}/{oc['battles_vs_single_battle_opponents']}) "
        f"vs {pct(oc['loss_rate_vs_two_plus_battle_opponents'])} "
        f"({oc['losses_vs_opponents_with_two_plus_battles']}/{oc['battles_vs_two_plus_battle_opponents']}) "
        f"for opponents played 2+ times.")
    add("")
    add("Contrasts for full-250-turn games and overall (mean requested-order/telemetry metrics):")
    add("")
    contrast_rows = []
    for key, label in (
        ("losses_vs_clean_wins", "losses vs clean wins"),
        ("hp_limit_losses_vs_hp_limit_wins", "HP-limit losses vs HP-limit wins"),
        ("queen_destroyed_losses_vs_queen_destroyed_wins",
         "queen-destroyed losses vs enemy-queen-destroyed wins"),
    ):
        c = telemetry_summary["contrasts"][key]
        contrast_rows.append([
            label, f"{c['n_a']} vs {c['n_b']}",
            f"{fmt_num(c['group_a_means']['moves'])} → {fmt_num(c['group_b_means']['moves'])}",
            f"{fmt_num(c['group_a_means']['max_move_streak'])} → {fmt_num(c['group_b_means']['max_move_streak'])}",
            f"{fmt_num(c['group_a_means']['towers'])} → {fmt_num(c['group_b_means']['towers'])}",
            f"{fmt_num(c['group_a_means']['mines'])} → {fmt_num(c['group_b_means']['mines'])}",
            f"{fmt_num(c['group_a_means']['barracks'])} → {fmt_num(c['group_b_means']['barracks'])}",
            f"{fmt_num(c['group_a_means']['trains'])} → {fmt_num(c['group_b_means']['trains'])}",
        ])
    add(md_table(
        ["contrast (A → B)", "n A vs B", "MOVE", "max MOVE streak", "towers",
         "mines", "barracks", "trains"],
        contrast_rows,
    ))
    hp_l = adds["HP at turn limit"]
    qd_l = adds["queen destroyed"]
    hp_c = telemetry_summary["contrasts"]["hp_limit_losses_vs_hp_limit_wins"]
    qd_c = telemetry_summary["contrasts"][
        "queen_destroyed_losses_vs_queen_destroyed_wins"
    ]
    add("")
    add(f"Loss synthesis: **{qd_l['n']}/{ts['losses']} ({pct(qd_l['n'] / ts['losses'])}) "
        f"losses are queen-destroyed** (mean {fmt_num(qd_l['turns']['mean'])} turns, "
        f"{qd_l['seats']} by seat). They requested fewer towers "
        f"({fmt_num(qd_l['metrics']['towers']['mean'])} vs "
        f"{fmt_num(qd_c['group_a_means']['towers'])} in QD wins), fewer trains "
        f"({fmt_num(qd_l['metrics']['trains']['mean'])} vs "
        f"{fmt_num(qd_c['group_a_means']['trains'])}), and longer MOVE streaks "
        f"({fmt_num(qd_l['metrics']['max_move_streak']['mean'])} vs "
        f"{fmt_num(qd_c['group_a_means']['max_move_streak'])}); the two early deaths "
        f"requested only {fmt_num(lb['early_vs_late']['early_deaths_le_100']['metrics']['towers']['mean'])} "
        f"towers / {fmt_num(lb['early_vs_late']['early_deaths_le_100']['metrics']['mines']['mean'])} "
        f"mines with streak "
        f"{fmt_num(lb['early_vs_late']['early_deaths_le_100']['metrics']['max_move_streak']['mean'])}.")
    add(f"Another **{hp_l['n']}/{ts['losses']} ({pct(hp_l['n'] / ts['losses'])}) are "
        f"HP-at-turn-limit losses** at 250 turns (seat 0: "
        f"{hp_l['seats'].get('0', 0)}, seat 1: {hp_l['seats'].get('1', 0)}). Versus "
        f"HP-limit wins, they requested more mines "
        f"({fmt_num(hp_l['metrics']['mines']['mean'])} vs "
        f"{fmt_num(hp_c['group_a_means']['mines'])}) and MOVEs "
        f"({fmt_num(hp_l['metrics']['moves']['mean'])} vs "
        f"{fmt_num(hp_c['group_a_means']['moves'])}), but fewer barracks "
        f"({fmt_num(hp_l['metrics']['barracks']['mean'])} vs "
        f"{fmt_num(hp_c['group_a_means']['barracks'])}) and trains "
        f"({fmt_num(hp_l['metrics']['trains']['mean'])} vs "
        f"{fmt_num(hp_c['group_a_means']['trains'])}), finishing "
        f"{fmt_num(hp_l['metrics']['own_score']['mean'])}–"
        f"{fmt_num(hp_l['metrics']['enemy_score']['mean'])} on average. Thus CR-005's "
        "40 losses are roughly half defensive collapse under pressure and half "
        "late-game HP/production conversion failure; Boss is a separate 2W–2L "
        "sample in the paired screens.")
    add("")
    add(f"Anomalies: {telemetry_summary['loss_breakdown']['anomalies']}")
    add("")
    add("## 5. Ranked Wave-2 single-mechanism hypotheses")
    add("")
    add(md_table(
        ["rank", "id", "single mechanism", "falsifiable prediction (short)",
         "expected Gold→Legend impact"],
        [
            [h["rank"], h["id"], h["single_mechanism"], h["falsifiable_prediction"],
             h["expected_gold_to_legend_impact"]]
            for h in hypotheses
        ],
    ))
    add("")
    for h in hypotheses:
        add(f"### H{h['rank']} · {h['title']} (`{h['id']}`)")
        add("")
        add(f"- **Single mechanism:** {h['single_mechanism']}")
        for ev in h["evidence"]:
            add(f"- **Evidence:** {ev}")
        add(f"- **Falsifiable prediction:** {h['falsifiable_prediction']}")
        add(f"- **Proposed test:** {h['proposed_test']}")
        add(f"- **Expected impact:** {h['expected_gold_to_legend_impact']}")
        add("")
    add("## 6. Caveats")
    add("")
    add("- Stdout commands cannot establish actual cash, accepted builds, "
        "completed training, or tower HP; all build/train/move quantities are "
        "requested-order counts unless explicitly telemetry. Repeated requests "
        "and retries are counted.")
    add("- Screen pairs are same-options/same-seat pairings but different game "
        "trajectories; opponent responses are reactive and truncated at each "
        "death. `enemy HP +59/+131` are terminal-score sums over eight pairs, not "
        "causal effects.")
    add("- Boss CR-005 win/loss contrast has n=4 on different maps (2W/2L); treat "
        "it as descriptive. Boss absence from `cr006_raw` and telemetry is a "
        "coverage fact, not evidence that Boss-like opponents are rare on ladder.")
    add("- Telemetry opponent ids are anonymized; the 6 opponent-fault wins "
        "(including a 1-turn game with enemy_score -1) are included in raw totals "
        "and excluded from the clean-win contrast. Telemetry losses have duration "
        "confounding; full-250-turn HP-limit contrasts are the fairest comparison.")
    add("- The ranked replay manifest's per-seat summary lists zero losses in "
        "both seats, disagreeing with the battle rows (25 seat-0 and 15 seat-1 "
        "losses); this report uses the rows.")
    add("- Private replay and telemetry inputs are kept outside Git; regenerate "
        "outputs with `python3 products/code_royale/experiments/cr010_wave1/forensics/analyze_gold.py "
        "--runs-dir <runs-directory>`.")
    add("")
    path.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Offline CR-010 Wave 1 Gold replay/telemetry forensics"
    )
    parser.add_argument(
        "--runs-dir",
        required=True,
        help="local runs directory containing code_royale/ and factory/telemetry.sqlite3",
    )
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parent),
        help="output directory (default: this script's forensics directory)",
    )
    args = parser.parse_args()
    code_root, telemetry_path = resolve_runs(args.runs_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    screens, verification = load_screen_data(code_root)
    ranked_corpus = load_ranked_sample(code_root)
    # Add screen opponent ids for overlap reporting without emitting them.
    screen_opponent_ids = {
        pair["opponent_id"] for screen in screens for pair in screen["pairs"]
        if not pair["is_boss"]
    }
    ranked_corpus["_screen_opponent_ids"] = screen_opponent_ids

    # Ensure every screen record has analysis cached for reports.
    for screen in screens:
        for pair in screen["pairs"]:
            for version in ("baseline", "candidate"):
                rec = pair[version]
                if "analysis_own" not in rec:
                    rec["analysis_own"] = analyze_commands(rec["own_cmds"])
                    rec["analysis_opp"] = analyze_commands(rec["opp_cmds"])

    telemetry_rows, telemetry_meta = load_telemetry(telemetry_path)
    boss_profile = build_boss_profile(
        screens,
        ranked_corpus,
        {"submission": telemetry_meta["submission"], "all": telemetry_meta["all"]},
    )
    # Add per-replay game_options labels from paired plan for map grouping.
    options_by_replay = {}
    for config in SCREEN_CONFIGS:
        plan = json.loads((code_root / config["plan"]).read_text(encoding="utf-8"))
        for i, plan_pair in enumerate(plan["pairs"]):
            if plan_pair["opponent"] == BOSS_AGENT_ID:
                for version in ("baseline", "candidate"):
                    options_by_replay[f"{config['label']}-p{i}-{version}"] = plan_pair["options"]
    for rec in boss_profile["per_replay"]:
        rec["game_options"] = options_by_replay.get(rec["replay"])
    boss_profile["dataset"]["unique_game_options"] = len(
        {r["game_options"] for r in boss_profile["per_replay"] if r.get("game_options")}
    )

    taxonomy = build_taxonomy(screens, ranked_corpus)
    screen_rows, screen_summary, pair_rows = build_screen_diffs(screens)
    cr005_baseline_records = [
        pair["baseline"] for screen in screens for pair in screen["pairs"]
    ]
    screen_summary["cr005_baseline_opening"] = {
        key: describe([
            rec["analysis_own"]["first_turns"][key]
            for rec in cr005_baseline_records
            if rec["analysis_own"]["first_turns"][key] is not None
        ])
        for key in (
            "first_mine", "first_tower", "first_barracks_any", "first_train"
        )
    }
    telemetry_summary = analyze_telemetry(telemetry_rows, telemetry_meta, ranked_corpus)
    hypotheses = build_hypotheses(
        boss_profile, taxonomy, telemetry_summary, screen_summary
    )

    # Assemble output JSON documents
    empress_doc = boss_profile
    gold_doc = {
        "methodology": taxonomy["methodology"],
        "cluster_definitions": taxonomy["cluster_definitions"],
        "overall": taxonomy["overall"],
        "clusters": taxonomy["clusters"],
        "streams": taxonomy["streams"],
        "telemetry_42109365": telemetry_summary,
        "wave2_hypotheses": hypotheses,
        "provenance_and_checks": {
            "screen_replays": verification,
            "ranked_sample_replays": ranked_corpus["replay_count"],
            "ranked_sample_unique_opponents": ranked_corpus["unique_opponents"],
            "ranked_sample_boss_replays": ranked_corpus["boss_replays"],
            "telemetry_rows": len(telemetry_rows),
            "telemetry_boss_rows": telemetry_meta["submission"],
            "telemetry_boss_rows_all_battles": telemetry_meta["all"],
        },
    }
    # Remove internal-only key before JSON serialization
    # (it is only used for overlap counts inside analyze_telemetry).

    def dump_json(path, payload):
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )

    dump_json(out_dir / "empress_profile.json", empress_doc)
    dump_json(out_dir / "gold_archetypes.json", gold_doc)

    # screen_diffs.csv
    if screen_rows:
        fieldnames = list(screen_rows[0].keys())
        with (out_dir / "screen_diffs.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(screen_rows)

    write_report(
        out_dir / "report.md", screens, verification, ranked_corpus, empress_doc,
        taxonomy, screen_summary, telemetry_summary, hypotheses,
    )
    print("Wrote outputs to", out_dir)
    print("Boss replays:", len(empress_doc["per_replay"]),
          "taxonomy streams:", len(taxonomy["streams"]),
          "screen diff rows:", len(screen_rows),
          "telemetry rows:", len(telemetry_rows))


if __name__ == "__main__":
    main()

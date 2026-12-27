#!/usr/bin/env python3
"""CR-011 Wave 0 DS-0A offline 50-game Gold replay forensics parser.

Reads only private local replay files under ``--runs-dir`` plus the tracked
``CR-007.paired.json`` and ``CR-008.paired.json`` manifests in this repository.
No network or CodinGame API access is performed, and no opponent nicknames,
private paths, or raw replay frames are written to tracked outputs.

Provenance is tracked at metric-field level using the three levels defined in
``PLAN.md`` section 1.1:
  * observed      -- directly recorded commands, warnings, scores, turns, hashes
  * reconstructed -- replayed through the frozen audited Gold simulator
  * inferred      -- behavioural interpretation (e.g. warning-filtered valid
                     purchases and unit-type attribution from command history)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import shlex
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPERIMENTS_DIR = HERE.parents[2]
REPO_ROOT = HERE.parents[5]
BUILD_DIR = REPO_ROOT / "build" / "cr011" / "w0" / "forensics"
RECONSTRUCT_COMPILER = "g++"
RECONSTRUCT_FLAGS = (
    "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
)
RECONSTRUCT_STAMP_SCHEMA = "cr011-w0-reconstruct-deps-v1"

PROVENANCE_LEVELS = ("observed", "reconstructed", "inferred")
WARNING_RE = re.compile(r"\$(\d): \[WARNING\] ([^\n]+)")
TIMEOUT_RE = re.compile(r"failed to provide \d+ lines of output in time")
DATASET_ORDER = ("cr007", "cr008", "cr010", "cr006_raw")
ROLE_ORDER = {"baseline": 0, "candidate": 1, "ranked": 2}

BARRACKS_TYPES = (
    "BARRACKS-KNIGHT",
    "BARRACKS-ARCHER",
    "BARRACKS-GIANT",
)


# ---------------------------------------------------------------------------
# Provenance helpers
# ---------------------------------------------------------------------------


def metric(value, provenance, **extra):
    """Return a metric leaf tagged with one of the three evidence levels."""
    if provenance not in PROVENANCE_LEVELS:
        raise ValueError(f"invalid provenance level: {provenance!r}")
    node = {"value": value, "provenance": provenance}
    node.update(extra)
    return node


def untagged_fields(node, path="root"):
    """Return paths of metric fields missing a valid provenance tag.

    A tagged metric leaf is a mapping containing ``value`` and ``provenance``.
    Container mappings are traversed recursively; tagged leaves are opaque.
    """
    issues = []
    if isinstance(node, dict):
        if "provenance" in node or "value" in node:
            if set(node) < {"value", "provenance"} or "provenance" not in node:
                issues.append(path)
            else:
                if node["provenance"] not in PROVENANCE_LEVELS:
                    issues.append(path + ".provenance")
            return issues
        for key, val in node.items():
            issues.extend(untagged_fields(val, f"{path}.{key}"))
    elif isinstance(node, list):
        for idx, val in enumerate(node):
            issues.extend(untagged_fields(val, f"{path}[{idx}]"))
    else:
        issues.append(path)
    return issues


def clean_number(value, digits=4):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if not math.isfinite(float(value)):
        return None
    rounded = round(float(value), digits)
    if abs(rounded - round(rounded)) < 1e-12:
        return int(round(rounded))
    return rounded


def median_or_none(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    return clean_number(statistics.median(vals))


# ---------------------------------------------------------------------------
# Command / warning parsing
# ---------------------------------------------------------------------------


def extract_log(obj):
    """Extract the game log from either a wrapper report or a plain log."""
    if isinstance(obj, dict) and isinstance(obj.get("response"), dict):
        log = obj["response"].get("log")
        if isinstance(log, dict):
            return log
    if isinstance(obj, dict) and isinstance(obj.get("log"), dict):
        return obj["log"]
    if isinstance(obj, dict) and "frames" in obj and "agents" in obj:
        return obj
    raise ValueError("Replay object has no game log")


def parse_command_text(text):
    """Parse one two-line player command block into an observed structure."""
    lines = str(text).strip().splitlines()
    if not lines:
        raise ValueError("Empty command block")
    action = lines[0].split()
    train_line = lines[1] if len(lines) > 1 else "TRAIN"
    train = train_line.split()
    ids = []
    if train:
        if train[0] != "TRAIN":
            raise ValueError(f"Unsupported production line: {train_line!r}")
        ids = [int(v) for v in train[1:]]
    if action[0] == "BUILD":
        if len(action) != 3:
            raise ValueError(f"Unsupported BUILD command: {lines[0]!r}")
        return {
            "action": "BUILD",
            "site": int(action[1]),
            "build": action[2],
            "train": ids,
            "action_line": lines[0],
            "train_line": train_line,
        }
    if action[0] == "MOVE":
        if len(action) != 3:
            raise ValueError(f"Unsupported MOVE command: {lines[0]!r}")
        return {
            "action": "MOVE",
            "site": None,
            "build": None,
            "train": ids,
            "x": int(action[1]),
            "y": int(action[2]),
            "action_line": lines[0],
            "train_line": train_line,
        }
    if action[0] == "WAIT":
        if len(action) != 1:
            raise ValueError(f"Unsupported WAIT command: {lines[0]!r}")
        return {
            "action": "WAIT",
            "site": None,
            "build": None,
            "train": ids,
            "action_line": lines[0],
            "train_line": train_line,
        }
    raise ValueError(f"Unsupported action line: {lines[0]!r}")


def extract_warning_events(summary_text):
    """Return [(seat, message), ...] for referee warnings in a frame summary."""
    if not summary_text:
        return []
    return [(int(m.group(1)), m.group(2).strip())
            for m in WARNING_RE.finditer(str(summary_text))]


def is_train_rejecting_warning(message):
    """True only for warnings that reject the turn's entire TRAIN command.

    ``Cannot rebuild: training is in progress`` and other BUILD warnings do
    not reject a simultaneously issued valid TRAIN line.  In the live Gold
    logs training is processed before the queen action.
    """
    text = str(message).strip()
    if text.startswith("Barracks ") and " is training" in text:
        return True
    return (
        text.startswith("Training too many creeps")
        or text.startswith("Cannot spawn from")
        or text.startswith("Training from some barracks more than once")
        or text.startswith("Training from ")
    )


def parse_log_commands(log, seat, label="game"):
    """Validate alternation and parse both players' observed command streams."""
    frames = log.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError(f"{label}: replay has no frames")
    body = frames[1:]
    if len(body) % 2:
        raise ValueError(f"{label}: uneven frame body")
    turns = len(body) // 2
    commands = {0: [], 1: []}
    warnings = {0: [[] for _ in range(turns + 1)],
                1: [[] for _ in range(turns + 1)]}
    timeout_notices = 0
    for idx, frame in enumerate(body):
        expected = idx % 2
        if frame.get("agent") != expected:
            raise ValueError(f"{label}: non-alternating frame at {idx}")
        turn = (int(frame.get("frame", 0)) + 1) // 2
        if turn != idx // 2 + 1:
            raise ValueError(f"{label}: frame numbering mismatch at {idx}")
        commands[expected].append(parse_command_text(frame.get("stdout", "")))
        summary = frame.get("summary")
        if summary:
            for w_seat, message in extract_warning_events(summary):
                warnings[w_seat][turn].append(message)
            timeout_notices += len(TIMEOUT_RE.findall(str(summary)))
    if len(commands[0]) != turns or len(commands[1]) != turns:
        raise ValueError(f"{label}: unexpected command counts")
    return {
        "turns": turns,
        "commands": commands,
        "warnings": warnings,
        "timeout_notices": timeout_notices,
    }


# ---------------------------------------------------------------------------
# Warning-aware purchase attribution and structural event helpers
# ---------------------------------------------------------------------------


def attribute_purchases(commands, turn_warnings):
    """Filter full rejected TRAIN lines and return inferred valid purchases.

    ``turn_warnings[seat][turn]`` is the list of observed warning messages for
    that player on that turn.  If any training-rejecting warning applies, the
    whole TRAIN line is rejected (all listed site IDs), not merely the site
    named in the warning.
    """
    requested_ids = 0
    requested_train_lines = 0
    rejected_train_lines = 0
    rejected_requested_ids = 0
    valid = []
    for seat in (0, 1):
        for turn, cmd in enumerate(commands[seat], 1):
            ids = cmd["train"]
            if not ids:
                continue
            requested_train_lines += 1
            requested_ids += len(ids)
            ws = turn_warnings[seat][turn]
            if any(is_train_rejecting_warning(w) for w in ws):
                rejected_train_lines += 1
                rejected_requested_ids += len(ids)
                continue
            for site in ids:
                valid.append((turn, site))
    return {
        "requested_ids": requested_ids,
        "requested_train_lines": requested_train_lines,
        "rejected_train_lines": rejected_train_lines,
        "rejected_requested_ids": rejected_requested_ids,
        "valid": valid,
    }


def infer_purchase_types(commands, seat, purchases):
    """Infer unit type of each valid purchase from earlier BUILD history."""
    history = {}
    for turn, cmd in enumerate(commands[seat], 1):
        if cmd["action"] == "BUILD" and cmd["build"] in BARRACKS_TYPES:
            history.setdefault(cmd["site"], []).append((turn, cmd["build"]))
    out = []
    for turn, site in purchases:
        events = [b for t, b in history.get(site, []) if t < turn]
        types_seen = set(events)
        unit_type = events[-1] if events else "UNKNOWN"
        ambiguous = len(types_seen) > 1
        out.append({
            "turn": turn,
            "site": site,
            "build_type": unit_type,
            "type_ambiguous": ambiguous,
        })
    return out


def opening_double_punch(valid_purchases):
    """First two valid purchases: same barracks exactly five turns apart?"""
    if len(valid_purchases) < 2:
        return {
            "first_turn": None,
            "second_turn": None,
            "interval": None,
            "same_site": False,
            "five_turn_apart": False,
        }
    t1, s1 = valid_purchases[0]
    t2, s2 = valid_purchases[1]
    return {
        "first_turn": t1,
        "second_turn": t2,
        "interval": t2 - t1,
        "same_site": s1 == s2,
        "five_turn_apart": (s1 == s2 and t2 - t1 == 5),
    }


def group_same_target_giant_episodes(commands):
    """Group observed BUILD BARRACKS-GIANT orders into same-target episodes.

    Orders on the same site on consecutive turns form one episode.  A gap of
    more than one turn or a target-site switch starts a new episode.  Returns
    episodes in chronological order and the count of uninterrupted chronological
    runs (consecutive turns with any Giant order, even across a site switch).
    """
    orders = []
    for turn, cmd in enumerate(commands, 1):
        if (cmd["action"] == "BUILD"
                and cmd["build"] == "BARRACKS-GIANT"):
            orders.append((turn, cmd["site"]))
    episodes = []
    for turn, site in orders:
        if episodes and episodes[-1]["site"] == site and \
                turn - episodes[-1]["turn_end"] == 1:
            episodes[-1]["turn_end"] = turn
            episodes[-1]["orders"] += 1
        else:
            episodes.append({"site": site, "turn_start": turn,
                             "turn_end": turn, "orders": 1})
    runs = 0
    prev = None
    for turn, _ in orders:
        if prev is None or turn - prev != 1:
            runs += 1
        prev = turn
    return {"orders": orders, "episodes": episodes, "runs": runs}


def observed_side_metrics(game, seat):
    """Directly observed command/warning summary for one side of a game."""
    commands = game["commands"][seat]
    first_req = None
    tower_first_turn = {}
    tower_order = []
    giant_orders = 0
    for turn, cmd in enumerate(commands, 1):
        if cmd["action"] == "BUILD":
            if cmd["build"] == "BARRACKS-KNIGHT" and first_req is None:
                first_req = turn
            if cmd["build"] == "BARRACKS-GIANT":
                giant_orders += 1
            if cmd["build"] == "TOWER":
                if cmd["site"] not in tower_first_turn:
                    tower_first_turn[cmd["site"]] = turn
                    tower_order.append(cmd["site"])
    first_three_by_t40 = sum(
        1 for site in tower_order[:3] if tower_first_turn[site] <= 40)
    return {
        "first_knight_barracks_request": first_req,
        "move_orders_t20": sum(1 for cmd in commands[:20]
                               if cmd["action"] == "MOVE"),
        "distinct_tower_targets": len(tower_order),
        "first_three_tower_targets_by_t40": first_three_by_t40,
        "giant_barracks_orders": giant_orders,
        "tower_order": tower_order,
        "tower_first_turn": tower_first_turn,
        "warnings_total": sum(
            len(game["warnings"][seat][t])
            for t in range(1, game["turns"] + 1)),
    }


def inferred_side_metrics(game, seat):
    """Warning-filtered purchase attribution and derived opening events."""
    commands = game["commands"]
    turn_warnings = game["warnings"]
    all_attr = attribute_purchases(commands, turn_warnings)
    # attribute_purchases aggregates both seats; compute per-seat directly.
    requested_ids = 0
    requested_train_lines = 0
    rejected_train_lines = 0
    rejected_requested_ids = 0
    valid = []
    for turn, cmd in enumerate(commands[seat], 1):
        ids = cmd["train"]
        if not ids:
            continue
        requested_train_lines += 1
        requested_ids += len(ids)
        if any(is_train_rejecting_warning(w)
               for w in turn_warnings[seat][turn]):
            rejected_train_lines += 1
            rejected_requested_ids += len(ids)
        else:
            for site in ids:
                valid.append((turn, site))
    typed = infer_purchase_types(commands, seat, valid)
    counts = {"BARRACKS-KNIGHT": 0, "BARRACKS-ARCHER": 0,
              "BARRACKS-GIANT": 0, "UNKNOWN": 0}
    for item in typed:
        counts[item["build_type"]] = counts.get(item["build_type"], 0) + 1
    simultaneous_turns = []
    by_turn = {}
    for item in typed:
        by_turn.setdefault(item["turn"], []).append(item)
    two_knight_turns = []
    for turn, items in sorted(by_turn.items()):
        if len(items) >= 2:
            simultaneous_turns.append(turn)
        if len(items) == 2 and all(
                it["build_type"] == "BARRACKS-KNIGHT" for it in items):
            two_knight_turns.append(turn)
    opening = opening_double_punch(valid)
    return {
        "requested_train_ids": requested_ids,
        "requested_train_lines": requested_train_lines,
        "rejected_train_lines": rejected_train_lines,
        "rejected_requested_ids": rejected_requested_ids,
        "valid_purchases": len(valid),
        "valid_purchases_detail": typed,
        "simultaneous_valid_order_turns": simultaneous_turns,
        "simultaneous_valid_orders": len(simultaneous_turns),
        "simultaneous_two_knight_orders": len(two_knight_turns),
        "valid_knight_purchases": counts["BARRACKS-KNIGHT"],
        "valid_archer_purchases": counts["BARRACKS-ARCHER"],
        "valid_giant_purchases": counts["BARRACKS-GIANT"],
        "valid_unknown_purchases": counts["UNKNOWN"],
        "valid_ambiguous_type_purchases": sum(
            1 for it in typed if it["type_ambiguous"]),
        "first_valid_train_turn": valid[0][0] if valid else None,
        "second_valid_train_turn": valid[1][0] if len(valid) > 1 else None,
        "opening": opening,
        "_valid": valid,
        "_all_attr": all_attr,
    }


# ---------------------------------------------------------------------------
# Replay loading and verification
# ---------------------------------------------------------------------------


def resolve_plan_replay(ref, runs_dir):
    path = Path(ref)
    candidates = []
    if path.is_absolute():
        candidates.append(path)
    else:
        candidates.append(runs_dir / path)
        candidates.append(runs_dir / path.name)
        candidates.append(runs_dir.parent / path)
    candidates.append(runs_dir / path.name)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    # Last resort: search by basename within runs_dir.
    matches = sorted(runs_dir.rglob(path.name))
    if len(matches) == 1:
        return matches[0]
    raise FileNotFoundError(f"Replay file not resolved from plan: {path.name}")


def score_result(own, enemy):
    if own > enemy:
        return "won"
    if own < enemy:
        return "lost"
    return "draw"


def build_hash_index(runs_dir):
    index = {}
    for path in sorted(runs_dir.rglob("*.json")):
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        digest = hashlib.sha256(raw).hexdigest()
        index.setdefault(digest, []).append(path)
    return index


def load_games(runs_dir):
    """Load and verify all 50 completed games and excluded Pair 4 metadata."""
    runs_dir = Path(runs_dir).resolve()
    hash_index = build_hash_index(runs_dir)
    games = []
    verification = {
        "screen_report_hashes_verified": 0,
        "screen_scores_verified": 0,
        "screen_turns_verified": 0,
        "screen_replays_matched": 0,
        "cr010_replays_matched": 0,
        "cr010_original_matches_verified": 0,
        "cr010_scores_verified": 0,
        "cr010_source_hashes_verified": 0,
        "cr006_raw_replays_matched": 0,
        "cr006_raw_scores_verified": 0,
        "cr006_raw_turns_verified": 0,
    }
    screen_summaries = {}

    # 1. CR-007 / CR-008 paired screen replays matched by report_sha256.
    for screen in (7, 8):
        report_path = EXPERIMENTS_DIR / f"CR-00{screen}.paired.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        screen_summaries[f"cr00{screen}"] = {
            "verdict": report.get("verdict"),
            "mean_gain": report.get("mean_gain"),
            "complete_pairs": report.get("complete"),
            "improved": report.get("improved"),
            "unchanged": report.get("unchanged"),
            "worsened": report.get("worsened"),
        }
        for pair_idx, pair in enumerate(report.get("pairs", [])):
            for role in ("baseline", "candidate"):
                side = pair.get(role)
                if not isinstance(side, dict):
                    raise ValueError(f"cr00{screen} pair {pair_idx} missing {role}")
                digest = side.get("report_sha256")
                matches = hash_index.get(digest, [])
                if len(matches) != 1:
                    raise ValueError(
                        f"cr00{screen} pair {pair_idx} {role}: expected one "
                        f"replay for report_sha256, found {len(matches)}")
                path = matches[0]
                raw = path.read_bytes()
                computed_digest = hashlib.sha256(raw).hexdigest()
                if computed_digest != digest:
                    raise ValueError("Screen report hash mismatch")
                verification["screen_report_hashes_verified"] += 1
                verification["screen_replays_matched"] += 1
                obj = json.loads(raw.decode("utf-8"))
                log = extract_log(obj)
                if log.get("game_id") != side.get("game_id"):
                    raise ValueError("Screen game_id mismatch")
                if list(log.get("scores", [])) != list(side.get("scores", [])):
                    raise ValueError("Screen score mismatch")
                verification["screen_scores_verified"] += 1
                parsed = parse_log_commands(
                    log, pair["seat"], f"cr00{screen}-p{pair_idx}-{role}")
                if parsed["turns"] != side.get("turns"):
                    raise ValueError("Screen turn count mismatch")
                verification["screen_turns_verified"] += 1
                own_score = float(side["scores"][pair["seat"]])
                enemy_score = float(side["scores"][1 - pair["seat"]])
                if score_result(own_score, enemy_score) != side.get("result"):
                    raise ValueError("Screen result mismatch")
                seed_text = str(log.get("game_options", "seed=0"))
                seed = int(seed_text.split("=", 1)[1])
                policy_version = (
                    5 if role == "baseline"
                    else 7 if screen == 7 else 8)
                games.append({
                    "record_key": f"cr00{screen}-p{pair_idx}-{role}",
                    "dataset": f"cr00{screen}",
                    "pair_index": pair_idx,
                    "pair_key": f"cr00{screen}-p{pair_idx}",
                    "role": role,
                    "game_id": int(side["game_id"]),
                    "seat": int(pair["seat"]),
                    "agent_id": int(pair["opponent"]),
                    "seed": seed,
                    "scores": [float(v) for v in side["scores"]],
                    "recorded_turns": int(side["turns"]),
                    "result": side["result"],
                    "replay_sha256_computed": computed_digest,
                    "replay_sha256_expected": digest,
                    "replay_sha256_verified_against_expected": True,
                    "source_sha256_verified": False,
                    "scores_verified": True,
                    "policy_version": policy_version,
                    "commands": parsed["commands"],
                    "warnings": parsed["warnings"],
                    "turns": parsed["turns"],
                    "timeout_notices": parsed["timeout_notices"],
                })

    # 2. CR-010 completed Pairs 0-3 via plan.json; Pair 4 documented separately.
    plan_path = runs_dir / "CR-010" / "plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    completed_pair_indices = []
    incomplete_plan_pairs = []
    for pair_idx, pair in enumerate(plan.get("pairs", [])):
        has_baseline = "baseline" in pair and "candidate" in pair
        if not has_baseline:
            incomplete_plan_pairs.append({
                "pair_index": pair_idx,
                "game_id": int(pair.get("game_id", -1)),
                "seat": int(pair.get("seat", -1)),
                "agent_id": int(pair.get("opponent", -1)),
                "scores": [float(v) for v in pair.get("scores", [])],
            })
            continue
        completed_pair_indices.append(pair_idx)
        for role in ("baseline", "candidate"):
            path = resolve_plan_replay(pair[role], runs_dir)
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            obj = json.loads(raw.decode("utf-8"))
            log = extract_log(obj)
            if "failure" in obj:
                raise ValueError(f"CR-010 pair {pair_idx} {role} has failure field")
            if obj.get("rules") != plan.get("rules"):
                raise ValueError("CR-010 rules mismatch")
            expected_source = (
                plan.get("baseline_sha256") if role == "baseline"
                else plan.get("candidate_sha256"))
            if obj.get("sha256") != expected_source:
                raise ValueError("CR-010 source hash mismatch")
            verification["cr010_source_hashes_verified"] += 1
            original = obj.get("original", {})
            for key in ("game_id", "options", "seat", "opponent", "scores"):
                if original.get(key) != pair.get(key):
                    raise ValueError(
                        f"CR-010 pair {pair_idx} {role} original {key} mismatch")
            verification["cr010_original_matches_verified"] += 1
            summary = obj.get("summary") or {}
            if summary.get("game_id") != log.get("game_id"):
                raise ValueError("CR-010 summary game_id mismatch")
            if list(log.get("scores", [])) != list(summary.get("scores", [])):
                raise ValueError("CR-010 log/summary score mismatch")
            parsed = parse_log_commands(
                log, pair["seat"], f"cr010-p{pair_idx}-{role}")
            if parsed["turns"] != summary.get("turns"):
                raise ValueError("CR-010 summary turns mismatch")
            verification["cr010_scores_verified"] += 1
            verification["cr010_replays_matched"] += 1
            own_score = float(log["scores"][pair["seat"]])
            enemy_score = float(log["scores"][1 - pair["seat"]])
            seed = int(str(log.get("game_options", "seed=0")).split("=", 1)[1])
            games.append({
                "record_key": f"cr010-p{pair_idx}-{role}",
                "dataset": "cr010",
                "pair_index": pair_idx,
                "pair_key": f"cr010-p{pair_idx}",
                "role": role,
                "game_id": int(log["game_id"]),
                "seat": int(pair["seat"]),
                "agent_id": int(pair["opponent"]),
                "seed": seed,
                "scores": [float(v) for v in log["scores"]],
                "recorded_turns": parsed["turns"],
                "result": score_result(own_score, enemy_score),
                "replay_sha256_computed": digest,
                "replay_sha256_expected": None,
                "replay_sha256_verified_against_expected": False,
                "source_sha256_verified": True,
                "scores_verified": True,
                "policy_version": 5 if role == "baseline" else 10,
                "commands": parsed["commands"],
                "warnings": parsed["warnings"],
                "turns": parsed["turns"],
                "timeout_notices": parsed["timeout_notices"],
            })

    # 3. cr006_raw ranked replays.
    raw_dir = runs_dir / "cr006_raw"
    manifest = json.loads((raw_dir / "manifest.json").read_text(encoding="utf-8"))
    for idx, item in enumerate(manifest.get("replays", [])):
        path = raw_dir / Path(item["file"]).name
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        obj = json.loads(raw.decode("utf-8"))
        log = extract_log(obj)
        me = [a["index"] for a in log.get("agents", []) if a.get("me")]
        if len(me) != 1 or int(me[0]) != int(item["seat"]):
            raise ValueError("Ranked replay seat mismatch")
        if int(log.get("game_id", -1)) != int(item["game_id"]):
            raise ValueError("Ranked replay game_id mismatch")
        own_hp = float(log["scores"][item["seat"]])
        enemy_hp = float(log["scores"][1 - item["seat"]])
        if own_hp != float(item["own_score"]) or enemy_hp != float(item["enemy_score"]):
            raise ValueError("Ranked replay score mismatch")
        verification["cr006_raw_scores_verified"] += 1
        parsed = parse_log_commands(
            log, item["seat"], f"raw-{idx}")
        if parsed["turns"] != int(item["turns"]):
            raise ValueError("Ranked replay turn count mismatch")
        verification["cr006_raw_turns_verified"] += 1
        verification["cr006_raw_replays_matched"] += 1
        opponent = next(a for a in log["agents"] if a["index"] != item["seat"])
        seed = int(str(log.get("game_options", "seed=0")).split("=", 1)[1])
        games.append({
            "record_key": f"raw-{idx:02d}",
            "dataset": "cr006_raw",
            "pair_index": idx,
            "pair_key": f"cr006_raw-p{idx}",
            "role": "ranked",
            "game_id": int(item["game_id"]),
            "seat": int(item["seat"]),
            "agent_id": int(opponent["agent_id"]),
            "seed": seed,
            "scores": [float(v) for v in log["scores"]],
            "recorded_turns": parsed["turns"],
            "result": item["result"],
            "replay_sha256_computed": digest,
            "replay_sha256_expected": None,
            "replay_sha256_verified_against_expected": False,
            "source_sha256_verified": False,
            "scores_verified": True,
            "policy_version": 5,
            "commands": parsed["commands"],
            "warnings": parsed["warnings"],
            "turns": parsed["turns"],
            "timeout_notices": parsed["timeout_notices"],
        })

    # Excluded Pair 4 metadata: never counted among the 50 completed games.
    excluded_pair4 = None
    for item in incomplete_plan_pairs:
        if item["pair_index"] == 4:
            record = {
                "pair_index": 4,
                "original_game_id": item["game_id"],
                "seat": item["seat"],
                "agent_id": item["agent_id"],
                "plan_scores": item["scores"],
                "status": "excluded_incomplete",
                "reason": "unverified",
                "timeout_reason_provenance": "unverified",
                "opponent_timeout_observed": False,
                "counted_in_50_games": False,
                "completed_game": False,
                "observed_replay_found": False,
            }
            # Locate any failed, unindexed wrapper for this original game id.
            for path in sorted(runs_dir.glob("replay-*.json")):
                try:
                    obj = json.loads(path.read_bytes().decode("utf-8"))
                except (ValueError, OSError):
                    continue
                original = obj.get("original") if isinstance(obj, dict) else None
                if not isinstance(original, dict):
                    continue
                if int(original.get("game_id", -1)) != item["game_id"]:
                    continue
                if not obj.get("failure") and obj.get("summary"):
                    continue
                log = extract_log(obj)
                frames = log.get("frames", [])
                timeout_notices = 0
                for frame in frames[1:]:
                    written = frame.get("summary")
                    if written:
                        timeout_notices += len(TIMEOUT_RE.findall(str(written)))
                record.update({
                    "reason": "opponent_timeout",
                    "timeout_reason_provenance": "observed",
                    "opponent_timeout_observed": True,
                    "observed_replay_found": True,
                    "observed_replay_game_id": int(log.get("game_id", -1)),
                    "observed_scores": [float(v) for v in log.get("scores", [])],
                    "observed_frame_count": len(frames),
                    "timeout_notice_count": timeout_notices,
                    "failure_field_present": "failure" in obj,
                })
                break
            excluded_pair4 = record
            break

    verification["replay_sha256_computed"] = sum(
        1 for g in games if g["replay_sha256_computed"])
    verification["replay_sha256_verified_against_expected"] = sum(
        1 for g in games if g["replay_sha256_verified_against_expected"])
    verification["source_sha256_verified"] = sum(
        1 for g in games if g["source_sha256_verified"])
    verification["scores_verified"] = sum(
        1 for g in games if g["scores_verified"])

    games.sort(key=lambda g: (
        DATASET_ORDER.index(g["dataset"]),
        g["pair_index"],
        ROLE_ORDER[g["role"]],
    ))
    if len(games) != 50:
        raise ValueError(f"Expected 50 completed games, loaded {len(games)}")
    return games, verification, {
        "screen_summaries": screen_summaries,
        "cr010_plan_pairs": len(plan.get("pairs", [])),
        "cr010_completed_pair_indices": completed_pair_indices,
        "incomplete_plan_pairs": incomplete_plan_pairs,
        "excluded_pair4": excluded_pair4,
        "cr006_manifest_summary": manifest.get("summary", {}),
    }


# ---------------------------------------------------------------------------
# Reconstruction helper wrapper
# ---------------------------------------------------------------------------


def reconstruct_dependencies(source_path):
    """Return all local headers/sources included by the reconstruct helper."""
    source_path = Path(source_path).resolve()
    completed = subprocess.run(
        [RECONSTRUCT_COMPILER, "-std=c++17", "-MM", source_path.name],
        cwd=str(source_path.parent), text=True, capture_output=True, check=True,
    )
    output = completed.stdout.replace("\\\n", " ")
    if ":" not in output:
        raise RuntimeError("g++ -MM did not report dependencies")
    _, deps_text = output.split(":", 1)
    base = source_path.parent
    deps = []
    seen = set()
    for token in shlex.split(deps_text):
        dep = (base / token).resolve()
        if dep not in seen:
            seen.add(dep)
            deps.append(dep)
    if source_path not in seen:
        deps.insert(0, source_path)
    return sorted(deps, key=lambda p: os.path.relpath(str(p), str(base)))


def reconstruct_dependency_fingerprint(source_path, flags=None):
    """Return a deterministic transitive dependency and flag hash manifest."""
    if flags is None:
        flags = RECONSTRUCT_FLAGS
    source_path = Path(source_path).resolve()
    base = source_path.parent
    dependencies = []
    for dep in reconstruct_dependencies(source_path):
        dependencies.append({
            "path": os.path.relpath(str(dep), str(base)),
            "sha256": hashlib.sha256(dep.read_bytes()).hexdigest(),
        })
    return {
        "schema": RECONSTRUCT_STAMP_SCHEMA,
        "compiler": RECONSTRUCT_COMPILER,
        "flags": list(flags),
        "dependencies": dependencies,
    }


def ensure_reconstruct_binary(source_path, build_dir, requested=None):
    source_path = Path(source_path).resolve()
    build_dir = Path(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    if requested:
        binary = Path(requested)
        if not binary.is_file():
            raise FileNotFoundError(f"Reconstruct binary not found: {binary}")
        return binary
    binary = build_dir / "reconstruct"
    stamp_path = build_dir / "reconstruct.deps.json"
    fingerprint = reconstruct_dependency_fingerprint(source_path)
    cached = None
    if stamp_path.is_file():
        try:
            cached = json.loads(stamp_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cached = None
    if binary.is_file() and cached == fingerprint:
        return binary
    temp_binary = build_dir / "reconstruct.tmp"
    try:
        if temp_binary.exists():
            temp_binary.unlink()
        subprocess.run([
            RECONSTRUCT_COMPILER, *RECONSTRUCT_FLAGS, str(source_path),
            "-o", str(temp_binary),
        ], check=True)
        os.replace(temp_binary, binary)
        stamp_path.write_text(
            json.dumps(fingerprint, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    finally:
        if temp_binary.exists():
            temp_binary.unlink()
    return binary


def run_reconstruction(games, binary):
    lines = []
    for game in games:
        lines.append(
            f"{game['seed']} {game['seat']} {game['recorded_turns']} "
            f"{game['policy_version']}")
        for turn in range(game["recorded_turns"]):
            for seat in (0, 1):
                cmd = game["commands"][seat][turn]
                lines.append(cmd["action_line"])
                lines.append(cmd["train_line"])
    payload = "\n".join(lines) + "\n"
    completed = subprocess.run(
        [str(binary)], input=payload, text=True,
        capture_output=True, check=True)
    rows = [json.loads(line) for line in completed.stdout.splitlines()
            if line.strip()]
    if len(rows) != len(games):
        raise ValueError(
            f"Reconstructor returned {len(rows)} rows for {len(games)} games")
    for game, row in zip(games, rows):
        if row["seed"] != game["seed"] or row["observer"] != game["seat"]:
            raise ValueError("Reconstructor seed/seat mismatch")
        game["rec"] = row
    return rows


def reconstructed_side_metrics(game, seat):
    rec = game["rec"]
    player = rec["players"][seat]
    inferred = game["inferred"][seat]
    first_train = inferred["first_valid_train_turn"]
    first_build_knight = None
    for idx, code in enumerate(player["build"]):
        if code == 2:
            first_build_knight = idx + 1
            break
    if first_train is not None and first_train <= len(player["gold"]):
        idx = first_train - 1
        mines = player["mines"][idx]
        income = player["income"][idx]
        cash = player["gold"][idx]
    else:
        mines = income = cash = None
    income_t15 = player["income"][14] if len(player["income"]) >= 15 else None
    return {
        "first_knight_barracks_completion": first_build_knight,
        "mines_at_first_train": mines,
        "income_at_first_train": income,
        "cash_before_first_train": cash,
        "travel_turns_t20": sum(player["travel"][:20]),
        "income_t15": income_t15,
    }


# ---------------------------------------------------------------------------
# Aggregate metric construction
# ---------------------------------------------------------------------------


def side_entry(game, seat):
    return {
        "observed": observed_side_metrics(game, seat),
        "inferred": game["inferred"][seat],
        "reconstructed": reconstructed_side_metrics(game, seat),
    }


def opening_series(games, own_key="own", opp_key="opp"):
    """Compute paired opening metrics for own policy vs opponents."""
    def collect(side_fn):
        first_req, completion, first_train, mines, income, cash = \
            [], [], [], [], [], []
        intervals, doubles, moves20, travel20 = [], [], [], []
        tower3, tower_all, inc15 = [], [], []
        for game in games:
            seat = side_fn(game)
            entry = side_entry(game, seat)
            obs = entry["observed"]
            inf = entry["inferred"]
            rec = entry["reconstructed"]
            first_req.append(obs["first_knight_barracks_request"])
            completion.append(rec["first_knight_barracks_completion"])
            first_train.append(inf["first_valid_train_turn"])
            mines.append(rec["mines_at_first_train"])
            income.append(rec["income_at_first_train"])
            cash.append(rec["cash_before_first_train"])
            interval = inf["opening"]["interval"]
            intervals.append(interval)
            doubles.append(bool(inf["opening"]["five_turn_apart"]))
            moves20.append(obs["move_orders_t20"])
            travel20.append(rec["travel_turns_t20"])
            tower3.append(obs["first_three_tower_targets_by_t40"])
            tower_all.append(obs["distinct_tower_targets"])
            inc15.append(rec["income_t15"])
        return {
            "games": metric(len(games), "observed"),
            "first_knight_barracks_request_median": metric(
                median_or_none(first_req), "observed"),
            "first_knight_barracks_completion_median": metric(
                median_or_none(completion), "reconstructed"),
            "first_valid_train_median": metric(
                median_or_none(first_train), "inferred"),
            "reconstructed_mines_at_first_train_median": metric(
                median_or_none(mines), "reconstructed"),
            "reconstructed_income_at_first_train_median": metric(
                median_or_none(income), "reconstructed"),
            "reconstructed_cash_before_first_train_median": metric(
                median_or_none(cash), "reconstructed"),
            "second_valid_train_interval_median": metric(
                median_or_none(intervals), "inferred"),
            "same_barracks_first_two_purchases_five_turns_apart_count": metric(
                sum(doubles), "inferred"),
            "same_barracks_first_two_purchases_five_turns_apart_out_of": metric(
                len(games), "inferred"),
            "explicit_move_orders_through_t20_median": metric(
                median_or_none(moves20), "observed"),
            "reconstructed_build_travel_turns_through_t20_total": metric(
                sum(travel20), "reconstructed"),
            "first_three_tower_targets_by_t40_median": metric(
                median_or_none(tower3), "observed"),
            "distinct_tower_targets_over_game_median": metric(
                median_or_none(tower_all), "observed"),
            "reconstructed_income_t15_median": metric(
                median_or_none(inc15), "reconstructed"),
        }
    return {
        "cr005": collect(lambda g: g["seat"]),
        "opponents": collect(lambda g: 1 - g["seat"]),
    }


def tower_geometry_for_side(game, seat):
    obs = observed_side_metrics(game, seat)
    order = obs["tower_order"][:3]
    sites = {row[0]: (row[1], row[2]) for row in game["rec"]["sites"]}

    def distance(a, b):
        pa, pb = sites[a], sites[b]
        return math.hypot(pa[0] - pb[0], pa[1] - pb[1])

    edges = []
    if len(order) >= 2:
        edges.append(clean_number(distance(order[0], order[1]), 1))
    if len(order) >= 3:
        edges.append(clean_number(distance(order[0], order[2]), 1))
        edges.append(clean_number(distance(order[1], order[2]), 1))
    return {
        "targets": order,
        "request_turns": [obs["tower_first_turn"][s] for s in order],
        "three_target_edges": edges,
        "third_request_turn": (
            obs["tower_first_turn"][order[2]] if len(order) >= 3 else None),
        "largest_edge": max(edges) if edges else None,
    }


def fidelity_metrics(games, selected):
    subset = [g for g in games if selected(g)]
    hp_error = 0
    exact_hp = 0
    exact_duration = 0
    outcome = 0
    prefixes = []
    mismatches = 0
    for game in subset:
        rec = game["rec"]
        seat = game["seat"]
        sim_own = int(rec["sim_scores"][seat])
        sim_enemy = int(rec["sim_scores"][1 - seat])
        rec_own = int(game["scores"][seat])
        rec_enemy = int(game["scores"][1 - seat])
        hp_error += abs(sim_own - rec_own) + abs(sim_enemy - rec_enemy)
        if (sim_own, sim_enemy) == (rec_own, rec_enemy):
            exact_hp += 1
        if (int(rec["sim_turns"]) == int(game["recorded_turns"])
                and (int(rec["sim_turns"]) == 250
                     or min(sim_own, sim_enemy) == 0)):
            exact_duration += 1
        if ((sim_own > sim_enemy) - (sim_own < sim_enemy)
                == (rec_own > rec_enemy) - (rec_own < rec_enemy)):
            outcome += 1
        prefixes.append(int(rec["policy_prefix"]))
        mismatches += int(rec["policy_mismatches"])
    return {
        "games": metric(len(subset), "observed"),
        "summed_abs_terminal_hp_error": metric(hp_error, "reconstructed"),
        "exact_hp_pairs": metric(exact_hp, "reconstructed"),
        "exact_duration": metric(exact_duration, "reconstructed"),
        "outcome_sign_agreement": metric(outcome, "reconstructed"),
        "median_matching_policy_prefix": metric(
            median_or_none(prefixes), "reconstructed"),
        "matching_policy_prefixes": metric(prefixes, "reconstructed"),
        "total_policy_mismatches": metric(mismatches, "reconstructed"),
    }


def build_summary(games, verification, meta):
    baselines = [g for g in games
                 if g["role"] == "baseline" and g["dataset"] in
                 ("cr007", "cr008", "cr010")]
    ranked = [g for g in games if g["dataset"] == "cr006_raw"]

    # Precompute per-game side metrics.
    for game in games:
        game["inferred"] = {
            0: inferred_side_metrics(game, 0),
            1: inferred_side_metrics(game, 1),
        }

    dataset_counts = {}
    for dataset in DATASET_ORDER:
        subset = [g for g in games if g["dataset"] == dataset]
        dataset_counts[dataset] = {
            "games": metric(len(subset), "observed"),
            "pairs": metric(
                len({g["pair_key"] for g in subset}), "observed"),
        }

    summary = {
        "schema": "cr011-w0-ds0a-forensics-summary-v1",
        "provenance_legend": {
            "observed": "Directly recorded commands, warnings, scores or turns.",
            "reconstructed": (
                "Nominal Gold simulator replay of both recorded command streams."
            ),
            "inferred": (
                "Behavioural interpretation consistent with observed and "
                "reconstructed evidence (warning-filtered purchases/type attribution)."
            ),
        },
        "corpus": {
            "completed_games_total": metric(len(games), "observed"),
            "datasets": dataset_counts,
            "completed_screen_pairs": metric(
                len({g["pair_key"] for g in games
                     if g["dataset"] in ("cr007", "cr008")}), "observed"),
            "completed_cr010_pairs": metric(
                len({g["pair_key"] for g in games
                     if g["dataset"] == "cr010"}), "observed"),
            "completed_pairs_total": metric(
                len({g["pair_key"] for g in games
                     if g["role"] in ("baseline", "candidate")}), "observed"),
            "baseline_openings": metric(len(baselines), "observed"),
            "ranked_replays": metric(len(ranked), "observed"),
            "excluded_incomplete_pair4": metric(
                meta["excluded_pair4"],
                "observed" if meta["excluded_pair4"]
                and meta["excluded_pair4"].get("opponent_timeout_observed")
                else "inferred"),
            "additional_plan_pairs_without_replays": metric(
                [p["pair_index"] for p in meta["incomplete_plan_pairs"]
                 if p["pair_index"] != 4], "observed"),
        },
        "verification": {
            "screen_replays_matched": metric(
                verification["screen_replays_matched"], "observed"),
            "screen_report_hashes_verified": metric(
                verification["screen_report_hashes_verified"], "observed"),
            "replay_sha256_computed": metric(
                verification["replay_sha256_computed"], "observed"),
            "replay_sha256_verified_against_expected": metric(
                verification["replay_sha256_verified_against_expected"],
                "observed"),
            "source_sha256_verified": metric(
                verification["source_sha256_verified"], "observed"),
            "scores_verified": metric(
                verification["scores_verified"], "observed"),
            "screen_scores_verified": metric(
                verification["screen_scores_verified"], "observed"),
            "screen_turns_verified": metric(
                verification["screen_turns_verified"], "observed"),
            "cr007_paired_verdict": metric(
                meta["screen_summaries"]["cr007"]["verdict"], "observed"),
            "cr007_paired_complete_pairs": metric(
                meta["screen_summaries"]["cr007"]["complete_pairs"], "observed"),
            "cr007_paired_mean_gain": metric(
                meta["screen_summaries"]["cr007"]["mean_gain"], "observed"),
            "cr008_paired_verdict": metric(
                meta["screen_summaries"]["cr008"]["verdict"], "observed"),
            "cr008_paired_complete_pairs": metric(
                meta["screen_summaries"]["cr008"]["complete_pairs"], "observed"),
            "cr008_paired_mean_gain": metric(
                meta["screen_summaries"]["cr008"]["mean_gain"], "observed"),
            "cr010_replays_matched": metric(
                verification["cr010_replays_matched"], "observed"),
            "cr010_original_matches_verified": metric(
                verification["cr010_original_matches_verified"], "observed"),
            "cr010_scores_verified": metric(
                verification["cr010_scores_verified"], "observed"),
            "cr010_source_hashes_verified": metric(
                verification["cr010_source_hashes_verified"], "observed"),
            "cr010_completed_pair_indices": metric(
                meta["cr010_completed_pair_indices"], "observed"),
            "cr006_raw_replays_matched": metric(
                verification["cr006_raw_replays_matched"], "observed"),
            "cr006_raw_scores_verified": metric(
                verification["cr006_raw_scores_verified"], "observed"),
            "cr006_raw_turns_verified": metric(
                verification["cr006_raw_turns_verified"], "observed"),
            "all_50_games_verified": metric(
                len(games) == 50
                and verification["screen_replays_matched"] == 32
                and verification["cr010_replays_matched"] == 8
                and verification["cr006_raw_replays_matched"] == 10
                and verification["replay_sha256_computed"] == 50
                and verification["replay_sha256_verified_against_expected"] == 32
                and verification["source_sha256_verified"] == 8
                and verification["scores_verified"] == 50
                and all(g["replay_sha256_computed"] and g["scores_verified"]
                        for g in games),
                "observed"),
            "dependency_hashes": metric({
                "plan_sha256": hashlib.sha256(
                    (HERE.parents[1] / "PLAN.md").read_bytes()).hexdigest(),
                "sim_hpp_sha256": hashlib.sha256(
                    (HERE.parents[2] / "cr008" / "sim.hpp").read_bytes()).hexdigest(),
                "cr005_release_sha256": hashlib.sha256(
                    (HERE.parents[3] / "releases" / "42109365.cpp").read_bytes()).hexdigest(),
                "cr007_candidate_sha256": hashlib.sha256(
                    (HERE.parents[2] / "cr007" / "candidate.cpp").read_bytes()).hexdigest(),
                "cr008_candidate_sha256": hashlib.sha256(
                    (HERE.parents[2] / "cr008" / "candidate.cpp").read_bytes()).hexdigest(),
                "cr010_candidate_sha256": hashlib.sha256(
                    (HERE.parents[2] / "cr010" / "candidate.cpp").read_bytes()).hexdigest(),
            }, "observed"),
        },
        "metrics": {},
    }
    m = summary["metrics"]

    # Opening tables.
    base_open = opening_series(baselines)
    m["opening_20_baselines"] = {
        "cr005": base_open["cr005"],
        "opponents": base_open["opponents"],
        "same_barracks_first_two_purchases_five_turns_apart_reproduced": metric(
            {
                "cr005": f"{base_open['cr005']['same_barracks_first_two_purchases_five_turns_apart_count']['value']}/20",
                "opponents": f"{base_open['opponents']['same_barracks_first_two_purchases_five_turns_apart_count']['value']}/20",
            }, "inferred"),
    }
    rank_open = opening_series(ranked)
    m["opening_10_ranked"] = {
        "cr005": {
            "games": metric(len(ranked), "observed"),
            "second_valid_train_interval_median": metric(
                median_or_none([g["inferred"][g["seat"]]["opening"]["interval"]
                                for g in ranked]), "inferred"),
            "same_barracks_first_two_purchases_five_turns_apart_count": metric(
                sum(1 for g in ranked
                    if g["inferred"][g["seat"]]["opening"]["five_turn_apart"]),
                "inferred"),
            "same_barracks_first_two_purchases_five_turns_apart_out_of": metric(
                len(ranked), "inferred"),
        },
        "opponents": {
            "games": metric(len(ranked), "observed"),
            "second_valid_train_interval_median": metric(
                median_or_none(
                    [g["inferred"][1 - g["seat"]]["opening"]["interval"]
                     for g in ranked]), "inferred"),
            "same_barracks_first_two_purchases_five_turns_apart_count": metric(
                sum(1 for g in ranked
                    if g["inferred"][1 - g["seat"]]["opening"]["five_turn_apart"]),
                "inferred"),
            "same_barracks_first_two_purchases_five_turns_apart_out_of": metric(
                len(ranked), "inferred"),
        },
        "same_barracks_first_two_purchases_five_turns_apart_reproduced": metric(
            {
                "cr005": f"{sum(1 for g in ranked if g['inferred'][g['seat']]['opening']['five_turn_apart'])}/10",
                "opponents": f"{sum(1 for g in ranked if g['inferred'][1 - g['seat']]['opening']['five_turn_apart'])}/10",
            }, "inferred"),
    }

    # Warning-filtered purchase attribution for agent 1934990 CR-008 baseline.
    target_game = next(
        g for g in games
        if g["dataset"] == "cr008" and g["role"] == "baseline"
        and g["agent_id"] == 1934990)
    target_seat = 1 - target_game["seat"]
    target_inf = target_game["inferred"][target_seat]
    target_obs = observed_side_metrics(target_game, target_seat)
    m["purchase_attribution_1934990_cr008_baseline"] = {
        "record_key": metric(target_game["record_key"], "observed"),
        "agent_id": metric(1934990, "observed"),
        "requested_barracks_ids": metric(
            target_inf["requested_train_ids"], "observed"),
        "observed_warning_lines": metric(
            target_obs["warnings_total"], "observed"),
        "rejected_train_lines": metric(
            target_inf["rejected_train_lines"], "inferred"),
        "rejected_requested_ids": metric(
            target_inf["rejected_requested_ids"], "inferred"),
        "inferred_valid_purchases": metric(
            target_inf["valid_purchases"], "inferred"),
        "inferred_valid_knight_purchases": metric(
            target_inf["valid_knight_purchases"], "inferred"),
        "simultaneous_valid_order_turns": metric(
            target_inf["simultaneous_valid_order_turns"], "inferred"),
        "simultaneous_valid_orders": metric(
            target_inf["simultaneous_valid_orders"], "inferred"),
        "first_valid_purchase_turns": metric(
            [it["turn"] for it in target_inf["valid_purchases_detail"][:3]],
            "inferred"),
        "valid_purchase_site_ids": metric(
            sorted({it["site"] for it in target_inf["valid_purchases_detail"]}),
            "inferred"),
    }

    # CR-010 Pair 0 candidate Giant-barracks episode structure.
    g0b = next(g for g in games if g["record_key"] == "cr010-p0-baseline")
    g0c = next(g for g in games if g["record_key"] == "cr010-p0-candidate")
    cand_seat = g0c["seat"]
    cand_cmds = g0c["commands"][cand_seat]
    giant_group = group_same_target_giant_episodes(cand_cmds)
    giant_orders = giant_group["orders"]
    giant_turns = [t for t, _ in giant_orders]
    rec_cand = g0c["rec"]["players"][cand_seat]
    episodes = giant_group["episodes"]
    first_five_move_followups = 0
    for ep in episodes[:5]:
        next_turn = ep["turn_end"] + 1
        if next_turn <= len(cand_cmds) and \
                cand_cmds[next_turn - 1]["action"] == "MOVE":
            first_five_move_followups += 1
    cand_inf = g0c["inferred"][cand_seat]
    opp_inf = g0c["inferred"][1 - cand_seat]
    candidate_knight_site3 = sum(
        1 for it in cand_inf["valid_purchases_detail"]
        if it["build_type"] == "BARRACKS-KNIGHT" and it["site"] == 3)
    m["giant_orders_cr010_pair0_candidate"] = {
        "record_key": metric(g0c["record_key"], "observed"),
        "seed": metric(g0c["seed"], "observed"),
        "candidate_score": metric(g0c["scores"][cand_seat], "observed"),
        "opponent_score": metric(g0c["scores"][1 - cand_seat], "observed"),
        "barracks_giant_orders_total": metric(len(giant_orders), "observed"),
        "site1_orders": metric(
            sum(1 for _, s in giant_orders if s == 1), "observed"),
        "site0_orders": metric(
            sum(1 for _, s in giant_orders if s == 0), "observed"),
        "first_order_turn": metric(min(giant_turns), "observed"),
        "last_order_turn": metric(max(giant_turns), "observed"),
        "same_target_episodes": metric(len(episodes), "observed"),
        "uninterrupted_chronological_runs": metric(
            giant_group["runs"], "observed"),
        "episodes": metric(episodes, "observed"),
        "interval_turns": metric(
            max(giant_turns) - min(giant_turns) + 1, "observed"),
        "request_share_of_interval": metric(
            clean_number(len(giant_orders)
                         / (max(giant_turns) - min(giant_turns) + 1)), "observed"),
        "reconstructed_orders_as_build_travel": metric(
            sum(rec_cand["travel"][t - 1] for t in giant_turns if t - 1 < len(rec_cand["travel"])),
            "reconstructed"),
        "first_trip_reconstructed_start_gold": metric(
            rec_cand["gold"][min(giant_turns) - 1], "reconstructed"),
        "second_trip_reconstructed_start_gold": metric(
            rec_cand["gold"][sorted(giant_turns)[1] - 1], "reconstructed"),
        "first_five_episodes_followed_immediately_by_move": metric(
            first_five_move_followups, "observed"),
        "candidate_valid_training_purchases": metric(
            cand_inf["valid_purchases"], "inferred"),
        "candidate_training_purchases_at_knight_barracks3": metric(
            candidate_knight_site3, "inferred"),
        "candidate_giant_train_purchases": metric(
            cand_inf["valid_giant_purchases"], "inferred"),
        "boss_valid_training_purchases": metric(
            opp_inf["valid_purchases"], "inferred"),
    }

    # Boss context and baseline opening routing.
    boss_games = [g for g in games if g["agent_id"] == 1886843]
    boss_turns = sum(g["recorded_turns"] for g in boss_games)
    boss_moves = sum(
        sum(1 for cmd in g["commands"][1 - g["seat"]]
            if cmd["action"] == "MOVE")
        for g in boss_games)
    boss_moves_t20 = sum(
        observed_side_metrics(g, 1 - g["seat"])["move_orders_t20"]
        for g in boss_games)
    boss_travel_t20 = sum(
        sum(g["rec"]["players"][1 - g["seat"]]["travel"][:20])
        for g in boss_games)
    boss_base = [g for g in boss_games if g["role"] == "baseline"]
    cr005_boss_moves_t20 = sum(
        observed_side_metrics(g, g["seat"])["move_orders_t20"]
        for g in boss_base)
    cr005_boss_travel_t20 = sum(
        sum(g["rec"]["players"][g["seat"]]["travel"][:20])
        for g in boss_base)
    boss_valid_total = sum(
        g["inferred"][1 - g["seat"]]["valid_purchases"] for g in boss_games)
    boss_valid_knight = sum(
        g["inferred"][1 - g["seat"]]["valid_knight_purchases"]
        for g in boss_games)
    boss_valid_giant = sum(
        g["inferred"][1 - g["seat"]]["valid_giant_purchases"]
        for g in boss_games)
    boss_valid_archer = sum(
        g["inferred"][1 - g["seat"]]["valid_archer_purchases"]
        for g in boss_games)
    new_map_raw = {
        "boss": tower_geometry_for_side(g0c, 1 - g0c["seat"]),
        "cr010": tower_geometry_for_side(g0c, g0c["seat"]),
        "cr005": tower_geometry_for_side(g0b, g0b["seat"]),
    }
    new_map = {}
    for side, geom in new_map_raw.items():
        new_map[side] = {
            "targets": metric(geom["targets"], "observed"),
            "request_turns": metric(geom["request_turns"], "observed"),
            "third_request_turn": metric(
                geom["third_request_turn"], "observed"),
            "three_target_edges": metric(
                geom["three_target_edges"], "reconstructed"),
            "largest_edge": metric(geom["largest_edge"], "reconstructed"),
        }
    boss_base_geom = []
    cr005_base_geom = []
    for game in boss_base:
        boss_base_geom.append(tower_geometry_for_side(game, 1 - game["seat"]))
        cr005_base_geom.append(tower_geometry_for_side(game, game["seat"]))
    m["boss_context"] = {
        "streams": metric(len(boss_games), "observed"),
        "total_recorded_turns": metric(boss_turns, "observed"),
        "total_explicit_move_orders": metric(boss_moves, "observed"),
        "explicit_move_share": metric(
            clean_number(boss_moves / boss_turns), "observed"),
        "first_20_turns_explicit_moves": metric(boss_moves_t20, "observed"),
        "first_20_turns_reconstructed_build_travel": metric(
            boss_travel_t20, "reconstructed"),
        "warning_filtered_train_ids_total": metric(
            boss_valid_total, "inferred"),
        "warning_filtered_train_ids_knight": metric(
            boss_valid_knight, "inferred"),
        "warning_filtered_train_ids_giant": metric(
            boss_valid_giant, "inferred"),
        "warning_filtered_train_ids_archer": metric(
            boss_valid_archer, "inferred"),
        "baseline_boss_maps": metric(len(boss_base), "observed"),
        "cr005_baseline_first_20_explicit_moves": metric(
            cr005_boss_moves_t20, "observed"),
        "cr005_baseline_first_20_build_travel": metric(
            cr005_boss_travel_t20, "reconstructed"),
        "new_boss_map_first_three_tower_targets": new_map,
        "five_baseline_boss_maps": {
            "boss_median_third_distinct_tower_request_turn": metric(
                median_or_none([x["third_request_turn"]
                                for x in boss_base_geom]), "observed"),
            "cr005_median_third_distinct_tower_request_turn": metric(
                median_or_none([x["third_request_turn"]
                                for x in cr005_base_geom]), "observed"),
            "boss_median_largest_first_three_target_edge": metric(
                median_or_none([x["largest_edge"]
                                for x in boss_base_geom]), "reconstructed"),
            "cr005_median_largest_first_three_target_edge": metric(
                median_or_none([x["largest_edge"]
                                for x in cr005_base_geom]), "reconstructed"),
        },
    }

    # CR-005 baseline simultaneous two-Knight-barracks valid orders.
    win_order_counts = []
    loss_order_counts = []
    for game in baselines:
        own = game["scores"][game["seat"]]
        enemy = game["scores"][1 - game["seat"]]
        count = game["inferred"][game["seat"]]["simultaneous_two_knight_orders"]
        if own > enemy:
            win_order_counts.append(count)
        elif own < enemy:
            loss_order_counts.append(count)
    m["cr005_baseline_simultaneous_orders"] = {
        "baseline_games": metric(len(baselines), "observed"),
        "cr005_baseline_wins": metric(len(win_order_counts), "observed"),
        "cr005_baseline_losses": metric(len(loss_order_counts), "observed"),
        "simultaneous_two_knight_orders_total": metric(
            sum(win_order_counts) + sum(loss_order_counts), "inferred"),
        "win_games_with_at_least_one": metric(
            sum(1 for c in win_order_counts if c > 0), "inferred"),
        "loss_games_with_any": metric(
            sum(1 for c in loss_order_counts if c > 0), "inferred"),
        "win_games_order_counts": metric(
            sorted(win_order_counts), "inferred"),
        "loss_games_order_counts": metric(
            sorted(loss_order_counts), "inferred"),
    }

    # CR-010 Pair 3 defensive continuation evidence.
    g3b = next(g for g in games if g["record_key"] == "cr010-p3-baseline")
    g3c = next(g for g in games if g["record_key"] == "cr010-p3-candidate")
    own_div = None
    for turn in range(1, min(g3b["turns"], g3c["turns"]) + 1):
        c1 = g3b["commands"][g3b["seat"]][turn - 1]
        c2 = g3c["commands"][g3c["seat"]][turn - 1]
        if (c1["action_line"], c1["train_line"]) != \
                (c2["action_line"], c2["train_line"]):
            own_div = turn
            break
    opp_div = None
    for turn in range(1, min(g3b["turns"], g3c["turns"]) + 1):
        c1 = g3b["commands"][1 - g3b["seat"]][turn - 1]
        c2 = g3c["commands"][1 - g3c["seat"]][turn - 1]
        if (c1["action_line"], c1["train_line"]) != \
                (c2["action_line"], c2["train_line"]):
            opp_div = turn
            break
    t27_idx = 26
    cand_rec = g3c["rec"]["players"][g3c["seat"]]
    base_rec = g3b["rec"]["players"][g3b["seat"]]
    c3_towers = tower_geometry_for_side(g3c, g3c["seat"])
    b3_towers = tower_geometry_for_side(g3b, g3b["seat"])
    c3_opp = tower_geometry_for_side(g3c, 1 - g3c["seat"])
    m["cr010_pair3"] = {
        "cr005_baseline_record_key": metric(g3b["record_key"], "observed"),
        "cr010_candidate_record_key": metric(g3c["record_key"], "observed"),
        "own_first_recorded_divergence_turn": metric(own_div, "observed"),
        "own_identical_through_turn": metric(
            own_div - 1 if own_div else min(g3b["turns"], g3c["turns"]),
            "observed"),
        "opponent_first_recorded_divergence_turn": metric(opp_div, "observed"),
        "opponent_identical_through_turn": metric(
            opp_div - 1 if opp_div else min(g3b["turns"], g3c["turns"]),
            "observed"),
        "third_valid_train_turn": metric({
            "cr005": (
                g3b["inferred"][g3b["seat"]]["valid_purchases_detail"][2]["turn"]
                if g3b["inferred"][g3b["seat"]]["valid_purchases"] >= 3
                else None),
            "cr010": (
                g3c["inferred"][g3c["seat"]]["valid_purchases_detail"][2]["turn"]
                if g3c["inferred"][g3c["seat"]]["valid_purchases"] >= 3
                else None),
        }, "inferred"),
        "valid_purchases_by_t85": metric({
            "cr005": sum(1 for it in g3b["inferred"][g3b["seat"]]["valid_purchases_detail"] if it["turn"] <= 85),
            "cr010": sum(1 for it in g3c["inferred"][g3c["seat"]]["valid_purchases_detail"] if it["turn"] <= 85),
        }, "inferred"),
        "recorded_terminal_turn": metric({
            "cr005": g3b["recorded_turns"],
            "cr010": g3c["recorded_turns"],
        }, "observed"),
        "reconstructed_terminal_turn": metric({
            "cr005": g3b["rec"]["sim_turns"],
            "cr010": g3c["rec"]["sim_turns"],
        }, "reconstructed"),
        "first_three_tower_targets": metric({
            "cr005_own": b3_towers["targets"],
            "cr010_own": c3_towers["targets"],
            "opponent": c3_opp["targets"],
        }, "observed"),
        "first_three_tower_target_edges": metric({
            "cr005_own": b3_towers["three_target_edges"],
            "cr010_own": c3_towers["three_target_edges"],
            "opponent": c3_opp["three_target_edges"],
        }, "reconstructed"),
        "reconstructed_t27_cr010_candidate": {
            "queen_position": metric(
                [cand_rec["qx"][t27_idx], cand_rec["qy"][t27_idx]],
                "reconstructed"),
            "own_hp": metric(cand_rec["hp"][t27_idx], "reconstructed"),
            "enemy_hp": metric(
                g3c["rec"]["players"][1 - g3c["seat"]]["hp"][t27_idx],
                "reconstructed"),
            "pursuing_knights": metric(
                cand_rec["enemy_knights"][t27_idx], "reconstructed"),
            "nearest_pursuing_knight_px": metric(
                cand_rec["nearest_enemy_knight"][t27_idx], "reconstructed"),
            "highest_own_tower_hp": metric(
                cand_rec["max_tower_hp"][t27_idx], "reconstructed"),
        },
        "reconstructed_t27_cr005_baseline_queen_position": metric(
            [base_rec["qx"][t27_idx], base_rec["qy"][t27_idx]],
            "reconstructed"),
    }

    # Unit mix / production attribution.
    unit_mix_by_agent = {}
    for agent_id in (7048639, 7047973, 7002915, 1887747):
        subset = [g for g in games
                  if g["agent_id"] == agent_id
                  and g["dataset"] != "cr006_raw"]
        unit_mix_by_agent[str(agent_id)] = {
            "streams": metric(len(subset), "observed"),
            "valid_knight_purchases": metric(
                sum(g["inferred"][1 - g["seat"]]["valid_knight_purchases"]
                    for g in subset), "inferred"),
            "valid_giant_purchases": metric(
                sum(g["inferred"][1 - g["seat"]]["valid_giant_purchases"]
                    for g in subset), "inferred"),
            "valid_archer_purchases": metric(
                sum(g["inferred"][1 - g["seat"]]["valid_archer_purchases"]
                    for g in subset), "inferred"),
        }
    cr010_cand = [g for g in games
                  if g["dataset"] == "cr010" and g["role"] == "candidate"]
    m["production_unit_mix"] = {
        "boss_knight_purchases": metric(boss_valid_knight, "inferred"),
        "boss_streams": metric(len(boss_games), "observed"),
        "cr010_candidate_purchases_total": metric(
            sum(g["inferred"][g["seat"]]["valid_purchases"]
                for g in cr010_cand), "inferred"),
        "cr010_candidate_knight_purchases": metric(
            sum(g["inferred"][g["seat"]]["valid_knight_purchases"]
                for g in cr010_cand), "inferred"),
        "cr010_candidate_giant_purchases": metric(
            sum(g["inferred"][g["seat"]]["valid_giant_purchases"]
                for g in cr010_cand), "inferred"),
        "cr010_candidate_archer_purchases": metric(
            sum(g["inferred"][g["seat"]]["valid_archer_purchases"]
                for g in cr010_cand), "inferred"),
        "opponent_streams_by_numeric_id": unit_mix_by_agent,
    }

    # Simulator parity / fidelity.
    m["fidelity"] = {
        "profile": metric(
            {"turns": 250, "knight_hp": 25, "birth_passes": 1}, "reconstructed"),
        "cr007_screen": fidelity_metrics(
            games, lambda g: g["dataset"] == "cr007"),
        "cr008_screen": fidelity_metrics(
            games, lambda g: g["dataset"] == "cr008"),
        "screen32": fidelity_metrics(
            games, lambda g: g["dataset"] in ("cr007", "cr008")),
        "cr010_completed": fidelity_metrics(
            games, lambda g: g["dataset"] == "cr010"),
        "cr006_raw": fidelity_metrics(
            games, lambda g: g["dataset"] == "cr006_raw"),
        "all50": fidelity_metrics(games, lambda g: True),
    }

    # Observed 100-battle CR-005 manifest aggregate (no raw rows).
    manifest_summary = meta.get("cr006_manifest_summary", {})
    if manifest_summary:
        overall = manifest_summary.get("all", {})
        m["cr005_100_battle_manifest_observed"] = {
            "submission_id": metric(
                manifest_summary.get("submission_id"), "observed"),
            "total_games": metric(
                manifest_summary.get("total_games"), "observed"),
            "wins": metric(manifest_summary.get("wins"), "observed"),
            "losses": metric(manifest_summary.get("losses"), "observed"),
            "draws": metric(manifest_summary.get("draws"), "observed"),
            "early_deaths": metric(overall.get("early_deaths"), "observed"),
            "avg_turns": metric(overall.get("avg_turns"), "observed"),
            "endings": metric(overall.get("endings"), "observed"),
        }

    # Go/no-go evidence checklist.
    m["go_no_go"] = {
        "verified_games": metric(len(games), "observed"),
        "opening_20_baselines_double_punch": metric(
            {
                "opponents": f"{base_open['opponents']['same_barracks_first_two_purchases_five_turns_apart_count']['value']}/20",
                "cr005": f"{base_open['cr005']['same_barracks_first_two_purchases_five_turns_apart_count']['value']}/20",
            }, "inferred"),
        "opening_10_ranked_double_punch": metric(
            {
                "opponents": f"{sum(1 for g in ranked if g['inferred'][1 - g['seat']]['opening']['five_turn_apart'])}/10",
                "cr005": f"{sum(1 for g in ranked if g['inferred'][g['seat']]['opening']['five_turn_apart'])}/10",
            }, "inferred"),
        "agent_1934990_inferred_valid_purchases": metric(
            target_inf["valid_purchases"], "inferred"),
        "giant_orders_pair0_total": metric(len(giant_orders), "observed"),
        "giant_same_target_episodes_pair0": metric(
            len(episodes), "observed"),
        "all_50_games_cleanly_summarized": metric(True, "observed"),
    }

    return summary


# ---------------------------------------------------------------------------
# CSV output
# ---------------------------------------------------------------------------


def bool_text(value):
    if value is None:
        return ""
    return "true" if value else "false"


def build_event_rows(games):
    rows = []
    for game in games:
        rec = game["rec"]
        own_seat = game["seat"]
        opp_seat = 1 - own_seat
        own_obs = observed_side_metrics(game, own_seat)
        opp_obs = observed_side_metrics(game, opp_seat)
        own_inf = game["inferred"][own_seat]
        opp_inf = game["inferred"][opp_seat]
        own_rec = reconstructed_side_metrics(game, own_seat)
        opp_rec = reconstructed_side_metrics(game, opp_seat)
        sim_own = int(rec["sim_scores"][own_seat])
        sim_enemy = int(rec["sim_scores"][opp_seat])
        rec_own = int(game["scores"][own_seat])
        rec_enemy = int(game["scores"][opp_seat])
        exact_duration = (
            int(rec["sim_turns"]) == int(game["recorded_turns"])
            and (int(rec["sim_turns"]) == 250 or min(sim_own, sim_enemy) == 0))
        outcome_agree = (
            (sim_own > sim_enemy) - (sim_own < sim_enemy)
            == (rec_own > rec_enemy) - (rec_own < rec_enemy))
        row = {
            "observed__record_key": game["record_key"],
            "observed__dataset": game["dataset"],
            "observed__pair_index": game["pair_index"],
            "observed__pair_key": game["pair_key"],
            "observed__role": game["role"],
            "observed__game_id": game["game_id"],
            "observed__seat": game["seat"],
            "observed__opponent_agent_id": game["agent_id"],
            "observed__score0": game["scores"][0],
            "observed__score1": game["scores"][1],
            "observed__recorded_turns": game["recorded_turns"],
            "observed__result_own": game["result"],
            "observed__replay_sha256_computed": game["replay_sha256_computed"],
            "observed__replay_sha256_expected": (
                game["replay_sha256_expected"] or ""),
            "observed__replay_sha256_verified_against_expected": bool_text(
                game["replay_sha256_verified_against_expected"]),
            "observed__source_sha256_verified": bool_text(
                game["source_sha256_verified"]),
            "observed__scores_verified": bool_text(game["scores_verified"]),
            "observed__warnings_own": own_obs["warnings_total"],
            "observed__warnings_opp": opp_obs["warnings_total"],
            "observed__own_move_orders_t20": own_obs["move_orders_t20"],
            "observed__opp_move_orders_t20": opp_obs["move_orders_t20"],
            "observed__own_first_knight_barracks_request": own_obs["first_knight_barracks_request"],
            "observed__opp_first_knight_barracks_request": opp_obs["first_knight_barracks_request"],
            "observed__own_distinct_tower_targets": own_obs["distinct_tower_targets"],
            "observed__opp_distinct_tower_targets": opp_obs["distinct_tower_targets"],
            "observed__own_first_three_tower_targets_by_t40": own_obs["first_three_tower_targets_by_t40"],
            "observed__opp_first_three_tower_targets_by_t40": opp_obs["first_three_tower_targets_by_t40"],
            "observed__own_giant_barracks_orders": own_obs["giant_barracks_orders"],
            "observed__opp_giant_barracks_orders": opp_obs["giant_barracks_orders"],
            "observed__own_requested_train_ids": own_inf["requested_train_ids"],
            "observed__opp_requested_train_ids": opp_inf["requested_train_ids"],
            "inferred__own_valid_purchases": own_inf["valid_purchases"],
            "inferred__own_rejected_train_lines": own_inf["rejected_train_lines"],
            "inferred__own_rejected_requested_ids": own_inf["rejected_requested_ids"],
            "inferred__own_simultaneous_valid_orders": own_inf["simultaneous_valid_orders"],
            "inferred__own_valid_knight_purchases": own_inf["valid_knight_purchases"],
            "inferred__own_valid_giant_purchases": own_inf["valid_giant_purchases"],
            "inferred__own_valid_archer_purchases": own_inf["valid_archer_purchases"],
            "inferred__own_first_valid_train_turn": own_inf["first_valid_train_turn"],
            "inferred__own_second_valid_train_turn": own_inf["second_valid_train_turn"],
            "inferred__own_second_purchase_interval": own_inf["opening"]["interval"],
            "inferred__own_opening_double_punch_5turn": bool_text(
                own_inf["opening"]["five_turn_apart"]),
            "inferred__opp_valid_purchases": opp_inf["valid_purchases"],
            "inferred__opp_rejected_train_lines": opp_inf["rejected_train_lines"],
            "inferred__opp_rejected_requested_ids": opp_inf["rejected_requested_ids"],
            "inferred__opp_simultaneous_valid_orders": opp_inf["simultaneous_valid_orders"],
            "inferred__opp_valid_knight_purchases": opp_inf["valid_knight_purchases"],
            "inferred__opp_valid_giant_purchases": opp_inf["valid_giant_purchases"],
            "inferred__opp_valid_archer_purchases": opp_inf["valid_archer_purchases"],
            "inferred__opp_first_valid_train_turn": opp_inf["first_valid_train_turn"],
            "inferred__opp_second_valid_train_turn": opp_inf["second_valid_train_turn"],
            "inferred__opp_second_purchase_interval": opp_inf["opening"]["interval"],
            "inferred__opp_opening_double_punch_5turn": bool_text(
                opp_inf["opening"]["five_turn_apart"]),
            "reconstructed__own_first_knight_barracks_completion": own_rec["first_knight_barracks_completion"],
            "reconstructed__opp_first_knight_barracks_completion": opp_rec["first_knight_barracks_completion"],
            "reconstructed__own_mines_at_first_train": own_rec["mines_at_first_train"],
            "reconstructed__own_income_at_first_train": own_rec["income_at_first_train"],
            "reconstructed__own_cash_before_first_train": own_rec["cash_before_first_train"],
            "reconstructed__opp_mines_at_first_train": opp_rec["mines_at_first_train"],
            "reconstructed__opp_income_at_first_train": opp_rec["income_at_first_train"],
            "reconstructed__opp_cash_before_first_train": opp_rec["cash_before_first_train"],
            "reconstructed__own_travel_turns_t20": own_rec["travel_turns_t20"],
            "reconstructed__opp_travel_turns_t20": opp_rec["travel_turns_t20"],
            "reconstructed__own_income_t15": own_rec["income_t15"],
            "reconstructed__opp_income_t15": opp_rec["income_t15"],
            "reconstructed__sim_turns": rec["sim_turns"],
            "reconstructed__sim_score0": rec["sim_scores"][0],
            "reconstructed__sim_score1": rec["sim_scores"][1],
            "reconstructed__sim_abs_hp_error": abs(sim_own - rec_own) + abs(sim_enemy - rec_enemy),
            "reconstructed__sim_exact_duration": bool_text(exact_duration),
            "reconstructed__sim_outcome_sign_agreement": bool_text(outcome_agree),
            "reconstructed__policy_prefix": rec["policy_prefix"],
            "reconstructed__policy_first_divergence_turn": rec["policy_first_divergence"],
        }
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Main / deterministic output
# ---------------------------------------------------------------------------


def write_outputs(summary, rows, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_path = out_dir / "summary_50_games.json"
    csv_path = out_dir / "paired_events.csv"
    summary_text = json.dumps(summary, indent=2, ensure_ascii=True) + "\n"
    summary_path.write_text(summary_text, encoding="utf-8")
    fieldnames = list(rows[0].keys()) if rows else []
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames,
                                lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return summary_path, csv_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runs-dir", required=True,
        help="local private Code Royale runs directory (offline)")
    parser.add_argument(
        "--out-dir", default=str(HERE),
        help="output directory for summary_50_games.json and paired_events.csv")
    parser.add_argument(
        "--reconstruct-bin", default=None,
        help="optional prebuilt reconstruct binary path")
    args = parser.parse_args(argv)

    runs_dir = Path(args.runs_dir).resolve()
    if not runs_dir.is_dir():
        parser.error(f"runs directory not found: {runs_dir}")
    games, verification, meta = load_games(runs_dir)
    binary = ensure_reconstruct_binary(
        HERE / "reconstruct.cpp", BUILD_DIR, args.reconstruct_bin)
    run_reconstruction(games, binary)
    summary = build_summary(games, verification, meta)
    issues = untagged_fields({k: summary[k] for k in
                              ("corpus", "verification", "metrics")})
    if issues:
        raise ValueError(f"Untagged metric fields: {issues[:10]}")
    rows = build_event_rows(games)
    summary_path, csv_path = write_outputs(summary, rows, args.out_dir)
    print(json.dumps({
        "games": len(games),
        "summary": str(summary_path),
        "csv": str(csv_path),
        "untagged_metric_fields": 0,
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

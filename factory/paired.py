"""Offline screening of a predeclared set of paired two-player replays."""
import json
from pathlib import Path
import re

from factory.runner import digest
from .replay import is_candidate_fault, pair_opponents, verify_identity


class CandidateFault(ValueError):
    """The candidate's own score or frame records a fault."""


def _check_plan(plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("rules"), str) or not plan["rules"].strip():
        raise ValueError("A rules revision is required")
    for key in ("baseline_sha256", "candidate_sha256"):
        if not isinstance(plan.get(key), str) or not re.fullmatch("[0-9a-f]{64}", plan[key]):
            raise ValueError(f"Missing or invalid {key}")
    if plan["baseline_sha256"] == plan["candidate_sha256"]:
        raise ValueError("The two source hashes must differ")
    if type(plan.get("min_pairs")) is not int or plan["min_pairs"] < 1:
        raise ValueError("min_pairs must be a positive integer")
    if type(plan.get("min_gain")) not in (int, float) or not 0 < plan["min_gain"] <= 1:
        raise ValueError("min_gain must be positive and at most one")
    if not isinstance(plan.get("pairs"), list) or not plan["pairs"]:
        raise ValueError("No pairs declared")
    originals = set()
    for pair in plan["pairs"]:
        if not isinstance(pair, dict):
            raise ValueError("Each pair must specify game_id, seat, opponent(s) and options")
        opps = pair_opponents(pair)
        if (type(pair.get("game_id")) is not int or pair["game_id"] <= 0
                or type(pair.get("seat")) is not int or not 0 <= pair["seat"] <= len(opps)
                or not isinstance(pair.get("options"), str)
                or not pair["options"].strip()):
            raise ValueError("Each pair must specify game_id, seat, opponent(s) and options")
        if "expected_options" in pair and (
                not isinstance(pair["expected_options"], str) or not pair["expected_options"].strip()):
            raise ValueError("expected_options must be a non-empty string when provided")
        if pair["game_id"] in originals:
            raise ValueError(f"Duplicate original game {pair['game_id']}")
        originals.add(pair["game_id"])
    return originals


def _read(product, plan, pair, role, used, *, preloaded=None):
    if preloaded is not None:
        key = (pair["game_id"], role)
        if key not in preloaded:
            raise ValueError(f"Missing preloaded report bytes for {pair['game_id']} {role}")
        raw = preloaded[key]
    else:
        raw = Path(pair[role]).read_bytes()
    report = json.loads(raw)
    if report.get("product", product.ID) != product.ID or report["kind"] != "test-game" or report["rules"] != plan["rules"]:
        raise ValueError("Report kind or rules mismatch")
    if report["sha256"] != plan[role + "_sha256"] or report["language"] not in ("Python3", "C++"):
        raise ValueError("Unexpected source or language")
    original = report["original"]
    if (any(original[key] != pair[key] for key in ("game_id", "options", "seat"))
            or ("opponent" in original) != ("opponent" in pair)
            or ("opponents" in original) != ("opponents" in pair)
            or original.get("opponent") != pair.get("opponent")
            or original.get("opponents") != pair.get("opponents")
            or original.get("expected_options") != pair.get("expected_options")):
        raise ValueError("Report refers to a different target")
    response = report["response"]
    if response["status"] != "done":
        raise ValueError("Test game did not complete")
    log = response["log"]
    game_id = log["game_id"]
    if type(game_id) is not int or game_id < 1 or game_id in used:
        raise ValueError("Invalid, historical or reused replay ID")
    used.add(game_id)

    verify_identity(log, original)
    seat = pair["seat"]
    if role == "candidate" and is_candidate_fault(log, seat):
        raise CandidateFault(f"Agent fault in candidate replay {game_id}")
    if "failure" in report:
        raise ValueError("Replay report records a failure")
    result = product.summarize(log, original)
    evidence = {key: result[key] for key in ("game_id", "result", "scores", "turns")}
    evidence["report_sha256"] = digest(raw)
    return evidence


def evaluate(product, manifest, *, preloaded=None):
    """Return a screening decision with an audit trail, without launching games."""
    try:
        used = _check_plan(manifest)
    except ValueError as exc:
        return {"verdict": "INCONCLUSIVE", "reasons": [str(exc)]}

    reasons, rows, gains = [], [], []
    fault = False
    credit = {"won": 1, "draw": 0.5, "lost": 0}
    for pair in manifest["pairs"]:
        row = {k: pair[k] for k in ("game_id", "options", "seat")}
        if "opponent" in pair:
            row["opponent"] = pair["opponent"]
        else:
            row["opponents"] = list(pair["opponents"])
        if "expected_options" in pair:
            row["expected_options"] = pair["expected_options"]
        rows.append(row)
        # Inspect both reports even when the baseline is missing. A candidate
        # fault takes precedence over incomplete evidence in another report.
        for role in ("baseline", "candidate"):
            try:
                row[role] = _read(product, manifest, pair, role, used, preloaded=preloaded)
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
                fault |= isinstance(exc, CandidateFault)
                reasons.append(f"{pair['game_id']} {role}: {exc}")
        if "baseline" in row and "candidate" in row:
            row["gain"] = credit[row["candidate"]["result"]] - credit[row["baseline"]["result"]]
            gains.append(row["gain"])

    if len(gains) < manifest["min_pairs"]:
        reasons.append("Too few complete pairs")
    mean = sum(gains) / len(gains) if len(gains) == len(rows) else None
    if fault:
        verdict = "FAIL"
    elif reasons:
        verdict = "INCONCLUSIVE"
    elif mean < manifest["min_gain"]:
        verdict = "FAIL"
        reasons.append("Mean paired gain below threshold")
    else:
        verdict = "PASS"
    return {"verdict": verdict, "reasons": reasons, "pairs": rows, "complete": len(gains),
            "improved": sum(g > 0 for g in gains), "unchanged": gains.count(0),
            "worsened": sum(g < 0 for g in gains), "mean_gain": mean,
            "policy": {k: manifest[k] for k in ("rules", "baseline_sha256", "candidate_sha256",
                                                "min_pairs", "min_gain")}}

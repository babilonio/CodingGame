"""Strict read-only live-trace replay parity checker for Wood 3 diagnostics.

Validates the optionless discovery log (or any later diagnostic report with
COK_MAP/COK_IN traces) against the live-confirmed referee model. It never calls
the network, never writes files, and fails closed on missing or tampered data.
"""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import re

from ..contracts import responses
from .referee import Game

PRODUCT = "code-of-kutulu"
RULE_FINGERPRINT = "Wood 3:617227b314bc065ea5b361694af16a9d9c6cb7955443e098e98631b1901dab8e"
OPTIONS_RE = re.compile(r"seed=(-?[0-9]+)")
SPOOK_RE = re.compile(r"^\$([0-3])\s+frightened to death$")


def _require(condition, message):
    if not condition:
        raise ValueError(f"Replay parity failed: {message}")


def _scores(log):
    scores = log.get("scores")
    _require(isinstance(scores, list) and len(scores) == 4, "scores")
    out = []
    for value in scores:
        _require(type(value) in (int, float) and math.isfinite(value) and value >= 0
                 and int(value) == value, "score value")
        out.append(int(value))
    return out


def _validate_frames(log, scores):
    frames = log.get("frames")
    _require(isinstance(frames, list) and len(frames) >= 2, "frames")
    _require(frames[0].get("frame") == 0 and "agent" not in frames[0], "display frame")
    turns = max(scores) + 1
    _require(1 <= turns <= 250, "turn count bounds")
    expected = [seat for turn in range(turns) for seat in range(4) if scores[seat] >= turn]
    _require(len(frames) == len(expected) + 1, "frame count vs scores")
    actions = {}
    index = 1
    for turn in range(turns):
        actions[turn] = {}
        for seat in range(4):
            if scores[seat] < turn:
                continue
            frame = frames[index]
            _require(isinstance(frame, dict) and frame.get("frame") == index
                     and type(frame.get("agent")) is int and frame["agent"] == seat,
                     f"frame {index} seat/turn mismatch")
            _require("error" not in frame and not frame.get("timeout"),
                     f"error or timeout frame {index}")
            output = frame.get("stdout")
            _require(isinstance(output, str) and output.strip(), f"missing stdout {index}")
            responses(output.splitlines(), 1)
            actions[turn][seat] = output
            index += 1
    return turns, actions


def _validate_identity(raw, log):
    agents = log.get("agents")
    _require(isinstance(agents, list) and len(agents) == 4, "agent count")
    indices = []
    for agent in agents:
        _require(isinstance(agent, dict) and type(agent.get("index")) is int, "agent index")
        indices.append(agent["index"])
    _require(sorted(indices) == [0, 1, 2, 3], "agent indices")
    me = [agent for agent in agents if agent.get("me") is True]
    _require(len(me) == 1, "own agent")
    own_seat = me[0]["index"]
    if isinstance(raw, dict) and raw.get("kind") == "diagnostic-discovery":
        _require(raw.get("product") == PRODUCT, "probe product")
        _require(raw.get("rules") == RULE_FINGERPRINT, "probe rules")
        _require(raw.get("language") == "C++", "probe language")
        _require(raw.get("optionless") is True, "probe not optionless")
        _require(isinstance(raw.get("opponents"), list) and len(raw["opponents"]) == 3
                 and all(type(x) is int for x in raw["opponents"]), "probe opponents")
    return own_seat


def _parse_map_line(line):
    _require(line.startswith("COK_MAP TRACE_INPUT "), "map marker")
    parts = line.split(" | ")
    head = parts[0].split()
    _require(len(head) == 8 and head[:2] == ["COK_MAP", "TRACE_INPUT"], "map header")
    width, height = int(head[2]), int(head[3])
    params = tuple(int(x) for x in head[4:8])
    rows = tuple(parts[1:])
    _require(10 <= width <= 24 and 10 <= height <= 20, "map dimensions")
    _require(len(rows) == height and all(len(row) == width for row in rows), "map rows")
    _require(sum(row.count("w") for row in rows) <= 8, "spawn count")
    return width, height, rows, params


def _parse_cokin(line):
    toks = [tok.strip() for tok in line.split(";")]
    head = toks[0].split()
    _require(len(head) == 3 and head[0] == "COK_IN", "trace header")
    turn, count = int(head[1]), int(head[2])
    entities = []
    for tok in toks[1:]:
        f = tok.split(":")
        _require(len(f) == 7, "entity format")
        entities.append((f[0], *(int(v) for v in f[1:])))
    _require(len(entities) == count, "entity count")
    return turn, entities


def _nearest_set(game, wx, wy):
    wcell = game._cell(wx, wy)
    vals = []
    for explorer in game.explorers:
        if not explorer.alive:
            continue
        distance = game.dists[game._cell(explorer.x, explorer.y)][wcell]
        vals.append((65535 if distance < 0 else distance, explorer.id))
    if not vals:
        return set(), None
    best = min(v for v, _ in vals)
    return {eid for v, eid in vals if v == best}, best


def _compare_state(game, entities, own_seat):
    explorers = {e[1]: e for e in entities if e[0] == "EXPLORER"}
    wanderers = {e[1]: e for e in entities if e[0] == "WANDERER"}
    _require(len(explorers) + len(wanderers) == len(entities), "unknown entity type")
    alive_ids = {e.id for e in game.explorers if e.alive}
    _require(set(explorers) == alive_ids, "explorer ids")
    for e in game.explorers:
        if not e.alive:
            continue
        _, eid, x, y, sanity, p1, p2 = explorers[e.id]
        _require((x, y, sanity) == (e.x, e.y, e.sanity), f"explorer {e.id} state")
        _require((p1, p2) == (2, 3), f"explorer {e.id} extra params")
    _require(set(wanderers) == {w.id for w in game.wanderers}, "wanderer ids")
    for w in game.wanderers:
        _, wid, x, y, timer, state, target = wanderers[w.id]
        _require((x, y, timer, state) == (w.x, w.y, w.timer, w.state),
                 f"wanderer {w.id} state")
        if state == 0:
            _require(target == -1, f"spawning target {w.id}")
    _require(entities and entities[0][0] == "EXPLORER"
             and entities[0][1] == game.explorers[own_seat].id, "own explorer first")
    return 0


def _validate_targets(game, entities, previous_entities):
    """Validate live target display rules; return equal-distance tie count."""
    wanders = {e[1]: e for e in entities if e[0] == "WANDERER"}
    previous = {e[1]: e for e in previous_entities if e[0] == "WANDERER"}
    alive = {e[1] for e in entities if e[0] == "EXPLORER"}
    ties = 0
    for wid, w in wanders.items():
        if w[5] != 1:
            continue
        target = w[6]
        if target == -1:
            prev = previous.get(wid)
            allowed = (prev is None or prev[5] == 0
                       or (prev[5] == 1 and prev[6] == -1)
                       or (prev[5] == 1 and prev[6] != -1 and prev[6] not in alive))
            _require(allowed, f"wanderer {wid} invalid untargeted state")
            continue
        _require(target in alive, f"wanderer {wid} dead target")
        nearest, _ = _nearest_set(game, w[2], w[3])
        _require(target in nearest, f"wanderer {wid} target")
        if len(nearest) > 1:
            ties += 1
    return ties


def check_log(raw):
    """Return a strict parity verdict for a raw probe/report object."""
    if isinstance(raw, dict) and isinstance(raw.get("response"), dict):
        log = raw["response"].get("log")
    elif isinstance(raw, dict) and isinstance(raw.get("log"), dict):
        log = raw["log"]
    else:
        log = raw
    _require(isinstance(log, dict), "log object")
    _require(type(log.get("game_id")) is int and log["game_id"] > 0, "game id")
    options = log.get("game_options")
    _require(isinstance(options, str), "game_options missing")
    m = OPTIONS_RE.fullmatch(options)
    _require(m is not None, "game_options format must be seed=<signed 64-bit int>")
    seed = int(m.group(1))
    _require(-(2 ** 63) <= seed < 2 ** 63, "seed outside signed 64-bit range")
    own_seat = _validate_identity(raw, log)
    _require(log.get("fail_cause") in (None, ""), "referee failure")
    scores = _scores(log)
    turns, actions = _validate_frames(log, scores)
    ranking = log.get("ranking")
    _require(isinstance(ranking, list) and sorted(ranking) == [0, 1, 2, 3], "ranking")
    ordered = [scores[s] for s in ranking]
    _require(all(ordered[i] >= ordered[i + 1] for i in range(3)), "ranking order")

    frames = log["frames"]
    diagnostic_seat = None
    map_lines = []
    traces = {}
    for frame in frames[1:]:
        stderr = frame.get("stderr", "")
        if not stderr:
            continue
        for line in stderr.split("\n"):
            if line.startswith("COK_MAP "):
                map_lines.append(line)
            elif line.startswith("COK_IN "):
                turn, entities = _parse_cokin(line)
                _require(turn not in traces, "duplicate COK_IN turn")
                _require(frame.get("agent") == own_seat, "trace from wrong seat")
                _require(diagnostic_seat in (None, frame.get("agent")), "mixed trace seats")
                diagnostic_seat = frame.get("agent")
                traces[turn] = entities
            elif line.strip():
                raise ValueError("Replay parity failed: unexpected diagnostic stderr line")
    if diagnostic_seat is None:
        raise ValueError("Replay parity failed: no COK_MAP/COK_IN diagnostic trace")
    _require(len(map_lines) >= 1 and all(line == map_lines[0] for line in map_lines),
             "map line missing or contradictory")
    width, height, rows, params = _parse_map_line(map_lines[0])
    _require(list(traces) == list(range(turns)), "missing COK_IN turns")
    _require(scores[diagnostic_seat] == max(scores),
             "diagnostic seat did not survive to the final turn")
    initial = traces[0]
    initial_explorers = [e for e in initial if e[0] == "EXPLORER"]
    _require(len(initial_explorers) == 4, "initial explorers")
    ids = {e[1] for e in initial_explorers}
    _require(ids == {0, 1, 2, 3}, "unsupported explorer id mapping")
    starts = []
    for eid in range(4):
        e = next(item for item in initial_explorers if item[1] == eid)
        starts.append((eid, e[2], e[3], e[4]))
    _require(not any(e[0] == "WANDERER" for e in initial), "turn 0 wanderers")
    wanderer_ids = [e[1] for turn_entities in traces.values()
                    for e in turn_entities if e[0] == "WANDERER"]
    game = Game(seed=None, rows=rows, params=params, starts=starts,
                next_id=min(wanderer_ids) if wanderer_ids else 1000)
    target_ties = 0
    movement_ties = 0
    spawn_waves = 0
    prev_ids = set()
    for turn in range(turns):
        _require(not game.finished, f"simulation ended before turn {turn}")
        _compare_state(game, traces[turn], own_seat)
        target_ties += _validate_targets(
            game, traces[turn], traces[turn - 1] if turn > 0 else [])
        next_w = None
        if turn + 1 < turns:
            next_w = {e[1]: e for e in traces[turn + 1] if e[0] == "WANDERER"}

        def choose_wanderer(current_game, w, nearest, allowed):
            nonlocal movement_ties
            if len(allowed) > 1:
                movement_ties += 1
            if next_w is not None and w.id in next_w:
                entity = next_w[w.id]
                return entity[2], entity[3]
            explorer_cells = {(e.x, e.y) for e in current_game.explorers if e.alive}
            hit = sorted(pos for pos in allowed if pos in explorer_cells)
            safe = sorted(pos for pos in allowed if pos not in explorer_cells)
            if next_w is not None:
                if w.timer > 1:
                    return hit[0] if hit else sorted(allowed)[0]
                if hit and not safe:
                    return hit[0]
                return safe[0] if safe else sorted(allowed)[0]
            return sorted(allowed)[0]

        game.step(actions[turn], wanderer_policy=choose_wanderer)
        cur_ids = {w.id for w in game.wanderers}
        if cur_ids - prev_ids:
            spawn_waves += 1
        prev_ids = cur_ids
    _require(game.finished, "simulation did not finish at final turn")
    final_scores = [e.survival for e in game.explorers]
    _require(final_scores == scores, f"final scores {final_scores} != {scores}")
    _require(game.ranking() == ranking, "ranking mismatch")
    spooks = sum(e.spooks for e in game.explorers)
    tooltips = log.get("tooltips") or []
    for tip in tooltips:
        _require(isinstance(tip, dict) and isinstance(tip.get("text"), str)
                 and SPOOK_RE.match(tip["text"].strip()), "unexpected tooltip text")
        _require(type(tip.get("frame")) is int and 0 <= tip["frame"] < len(frames),
                 "tooltip frame bounds")
    return {
        "verdict": "PASS",
        "game_id": log["game_id"],
        "seed": seed,
        "game_options": options,
        "turns": turns,
        "frames": len(frames),
        "width": width,
        "height": height,
        "params": list(params),
        "spooks": spooks,
        "spawn_waves": spawn_waves,
        "target_tie_allowances": target_ties,
        "movement_tie_steps": movement_ties,
        "tooltips": len(tooltips),
        "scores": scores,
        "ranking": ranking,
    }


def check_file(path):
    return check_log(json.loads(Path(path).read_bytes()))


def _log_of(raw):
    return (raw["response"]["log"] if isinstance(raw, dict)
            and isinstance(raw.get("response"), dict) else raw)


def _edit_cokin(raw, minimum_turn, edit):
    log = _log_of(raw)
    for frame in log["frames"][1:]:
        stderr = frame.get("stderr", "")
        if not stderr:
            continue
        lines = stderr.split("\n")
        for index, line in enumerate(lines):
            if line.startswith("COK_IN "):
                turn = int(line.split(";")[0].split()[1])
                if turn >= minimum_turn:
                    lines[index] = edit(line)
                    frame["stderr"] = "\n".join(lines)
                    return
    raise KeyError("no diagnostic COK_IN frame to mutate")


def _clear_trace(raw):
    log = _log_of(raw)
    for frame in log["frames"][1:]:
        if "COK_IN " in frame.get("stderr", ""):
            frame["stderr"] = ""
            return
    raise KeyError("no diagnostic frame")


def _edit_map(raw):
    log = _log_of(raw)
    for frame in log["frames"][1:]:
        stderr = frame.get("stderr", "")
        lines = stderr.split("\n")
        for index, line in enumerate(lines):
            if line.startswith("COK_MAP "):
                lines[index] = line[:-1]
                frame["stderr"] = "\n".join(lines)
                return
    raise KeyError("no map line")


def negative_controls(raw):
    """Mutate a valid probe in memory and require every control to fail closed."""
    controls = {}

    def run(name, mutate):
        candidate = deepcopy(raw)
        mutate(candidate)
        try:
            check_log(candidate)
        except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError):
            controls[name] = "PASS"
        else:
            raise ValueError(f"Replay parity failed: negative control {name} was accepted")

    run("options_format", lambda r: _log_of(r).__setitem__("game_options", "seed=notint"))
    run("seed_overflow", lambda r: _log_of(r).__setitem__("game_options", "seed=9223372036854775808"))
    run("missing_options", lambda r: _log_of(r).pop("game_options"))
    run("tampered_sanity", lambda r: _edit_cokin(
        r, 1, lambda line: re.sub(
            r"(EXPLORER:\d+:\d+:\d+:)(\d+)(:)",
            lambda m: m.group(1) + str(int(m.group(2)) + 1) + m.group(3),
            line, count=1)))
    run("tampered_position", lambda r: _edit_cokin(
        r, 1, lambda line: re.sub(
            r"(EXPLORER:\d+:)(\d+)(:)",
            lambda m: m.group(1) + str(int(m.group(2)) + 1) + m.group(3),
            line, count=1)))
    run("tampered_score", lambda r: _log_of(r)["scores"].__setitem__(
        0, _log_of(r)["scores"][0] - 1))
    run("tampered_ranking", lambda r: _log_of(r).__setitem__("ranking", [0, 0, 1, 2]))
    run("missing_trace", _clear_trace)
    run("error_frame", lambda r: _log_of(r)["frames"][1].__setitem__("error", "boom"))
    run("missing_frame", lambda r: _log_of(r)["frames"].pop(10))
    run("illegal_action", lambda r: _log_of(r)["frames"][1].__setitem__("stdout", "JUMP 1 1"))
    run("bad_map_row", _edit_map)
    return {"verdict": "PASS", "controls": controls}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_files", type=Path, nargs="+")
    parser.add_argument("--negative-controls", action="store_true")
    args = parser.parse_args(argv)
    if len(args.log_files) == 1:
        raw = json.loads(args.log_files[0].read_bytes())
        result = check_log(raw)
        if args.negative_controls:
            result["negative_controls"] = negative_controls(raw)
        print(json.dumps(result, indent=2))
        return 0
    probes = []
    ok = True
    for path in args.log_files:
        raw = json.loads(path.read_bytes())
        try:
            result = check_log(raw)
        except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            probes.append({"file": str(path), "verdict": "FAIL", "error": str(exc)})
            ok = False
            continue
        result = {"file": str(path), **result}
        if args.negative_controls:
            result["negative_controls"] = negative_controls(raw)
        probes.append(result)
    report = {"verdict": "PASS" if ok else "FAIL", "probes": probes}
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Reconstruct SDK requests and the legal action stream from one-lane logs."""
from collections import Counter
import json
import re
import sqlite3
from contextlib import closing

from ..arena.replay_parity import game_from_options
from ..contracts import responses
from .referee import Game, POOLS

INCUMBENT = "b42364357fd38933bdd1cd9fc0532a384f146df87cc9d52512e9c97e82c482a3"


def baseline_operation(db, original, remote_id):
    """The factory passes identical targets to summarize for both roles.

    Only allow soft skips for the archived binary's unique reservation during
    execution or its matching completed remote ID during paired re-evaluation.
    """
    if not db.is_file() or not original.get("game_id"):
        return False
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        rows = conn.execute("SELECT state,payload FROM external_ops WHERE kind='test_game'")
        matches = []
        for state, raw in rows:
            op = json.loads(raw)
            if op.get("target") == original and (state == "pending" or (
                    state == "completed" and op.get("remote_game_id") == remote_id)):
                matches.append(op)
    return (len(matches) == 1 and matches[0].get("role") == "baseline"
            and matches[0].get("source_sha256") == INCUMBENT)


def reconstruct(log, seat, *, mode=None, trace=None):
    if "fail_cause" in log or seat not in (0, 1):
        raise ValueError("Invalid game")
    scores = log["scores"]
    if len(scores) != 2 or any(type(x) not in (float, int) for x in scores):
        raise ValueError("Invalid scores")
    dq = scores[seat] == 0 and scores[1-seat] == -1
    if not dq and sorted(scores) != [0, 1]:
        raise ValueError("Fault or invalid scores")
    frames = log["frames"]
    summary = "\n".join(f.get("summary", "") for f in frames)
    if f"${seat} timeout!" in summary or f"¤RED¤${seat}:" in summary:
        raise ValueError("Candidate fault")
    for i, f in enumerate(frames):
        if f["frame"] != i or (("error" in f or "timeout" in f) and
                              (not dq or f.get("agent") != 1-seat or i != len(frames)-1)):
            raise ValueError("Broken frame sequence or fault")
    seeds = game_from_options(log["game_options"]).seeds
    picks = [(int(s), int(n)) for s, n in re.findall(r"Player \$(\d) chose .*?\(#(\d+)\)", summary)]
    # Serialized draft choices identify the pool without trusting a league hint.
    modes = [mode] if mode else ["EASY", "LESS_EASY", "NORMAL", "VERY_EASY"]
    for variant in modes:
        game = Game(None, variant, seeds=seeds)
        if all(n in game.choices[i//2] for i, (_, n) in enumerate(picks)):
            break
    else:
        raise ValueError("Unrecognized draft")
    actual, chosen = [], []
    stats = Counter()
    start = next((i for i, f in enumerate(frames) if f.get("stdout")), None)
    if start is None:
        raise ValueError("Missing game")
    # SDK draft actions are simultaneous. A seat-zero timeout can leave
    # only seat one's output on the final frame.
    if dq and seat == 1 and frames[start].get("agent") == 1 and start == len(frames)-1:
        start -= 1
    battle_display = start + 60
    ended = False
    for i, f in enumerate(frames[start:], start):
        line = f.get("stdout", "")
        if i == battle_display and not line or "performed action:" in f.get("summary", "") and not line:
            continue
        actor = game.seat
        timeout = f"${actor} timeout!" in f.get("summary", "") or "timeout" in f or "error" in f
        if dq and actor != seat and game.ply < 0 and actor == 0 and i == len(frames)-2:
            timeout |= "$0 timeout!" in frames[-1].get("summary", "")
        if ended:
            if game.ply >= 0 or f.get("agent") != seat or i != len(frames)-1:
                raise ValueError("Unexpected post-DQ action")
            responses(line.splitlines(), 1)
            if line != "PASS" and not line.startswith("PICK "):
                raise ValueError("Invalid final draft choice")
            continue
        if game.winner is not None or not timeout and actor != f.get("agent"):
            raise ValueError("Unexpected player exchange")
        if actor == seat:
            responses(line.splitlines(), 1)
        if timeout:
            if actor == seat or not dq:
                raise ValueError("Unexpected timeout")
            ended = True
            continue
        if not line and actor == seat:
            raise ValueError("Missing output")
        if game.ply >= 0:
            me = game.players[actor]
            stats["draw_max"] = max(stats["draw_max"], me.shown)
            stats["hp_max"] = max(stats["hp_max"], me.health)
            stats["rune_below_25"] += me.rune < 25
        frame = game.frame()
        try:
            game.step(line)
        except ValueError:
            if actor == seat or not dq:
                raise
            ended = True
            continue
        if trace is not None:
            trace.append((frame, line))
        if game.ply <= 0:
            chosen.append((actor, game.chosen[actor][-1]))
        else:
            for cmd, accepted, guard in game.events:
                if accepted:
                    actual.append((actor, " ".join(map(str, cmd))))
                if actor == seat:
                    stats["guard_skips"] += guard
                    stats["attack_attempts"] += cmd[0] == "ATTACK"
                    stats["attacks_applied"] += accepted and cmd[0] == "ATTACK"
                    stats["summon_skips"] += not accepted and cmd[0] == "SUMMON"
    if dq != ended or not dq and (game.winner is None or scores[game.winner] != 1):
        raise ValueError("Incomplete or divergent result")
    if picks and chosen != picks:
        raise ValueError("Draft mismatch")
    performed = [(int(s), cmd) for s, cmd in re.findall(
        r"Player \$(\d) performed action: ((?:ATTACK|SUMMON|USE) \d+(?: -?\d+)?)", summary)]
    if (picks or performed or mode is not None) and actual != performed:
        raise ValueError("Divergent actions")
    for player in (0, 1):
        warnings = summary.count(f"[Warning] ${player} Action is not legal:")
        warnings += sum(map(int, re.findall(rf"\[Warning\] \${player} Performed another (\d+)", summary)))
        if (picks or mode is not None) and warnings != game.warnings[player]:
            raise ValueError(f"Warning mismatch {player}: {warnings} vs {game.warnings[player]}")
    return dict(turns=max(0, game.ply), draft=len(chosen), performed=len(actual), dq=dq,
                warnings=game.warnings[seat], opponent_warnings=game.warnings[1-seat], **stats)

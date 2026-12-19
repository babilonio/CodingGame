import argparse
import json
from pathlib import Path
import sys
from python.factory.runner import digest, save_report
from .checks import check
from .local import CANDIDATE, REFERENCE, ROOT, command, execute, measure, responses
from .paired import evaluate
from .replay import HISTORY, SOURCES, replay, rules
from .scenarios import MAP, examples, probes


def main():
    parser = argparse.ArgumentParser(description="Code Royale factory checks")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("history", help="list recorded results without using the network")
    tag = commands.add_parser("rules", help="read the current league and rules fingerprint")
    tag.add_argument("--online", action="store_true", required=True)
    paired = commands.add_parser("paired", help="evaluate an offline replay manifest")
    paired.add_argument("manifest", type=Path)
    game = commands.add_parser("replay", help="send source to one online test game")
    game.add_argument("game_id", type=int, choices=[g["game_id"] for g in HISTORY])
    game.add_argument("--version", choices=SOURCES, required=True)
    game.add_argument("--online", action="store_true", required=True)
    probe = commands.add_parser("probe", help="reproduce a zero-based comparison index offline")
    probe.add_argument("index", type=int)
    probe.add_argument("--seed", type=int, default=42)
    probe.add_argument("--candidate", type=Path, default=CANDIDATE)
    case = commands.add_parser("case", help="inspect one named scenario offline")
    cases = {label: (data, expected) for label, data, expected in examples()}
    case.add_argument("name", choices=cases)
    case.add_argument("--candidate", type=Path, default=CANDIDATE)
    for name in ("compare", "benchmark", "check"):
        local = commands.add_parser(name)
        local.add_argument("--candidate", type=Path, default=CANDIDATE)
        local.add_argument("--count", type=int, default=1000)
        local.add_argument("--seed", type=int, default=42)
        if name == "check":
            local.add_argument("--holdout", type=Path, help="frozen private JSON cases")
            local.add_argument("--mode", choices=["port", "strategy"], required=True)
            continue
        local.add_argument("--strict", action="store_true", help="fail on decision changes")
    args = parser.parse_args()
    if args.action == "history":
        print("Game ID    Options     Opponent   Scores     Turns")
        for g in HISTORY:
            a, b = g["scores"]
            print(f"{g['game_id']}  {g['options']:10}  {g['opponent']}    {a:g} vs {b:g}    {g['turns']}")
    elif args.action == "rules":
        print(rules()[0])
    elif args.action == "paired":
        result = {"kind": "paired"}
        try:
            data = args.manifest.read_bytes()
            result["manifest_sha256"] = digest(data)
            result.update(evaluate(json.loads(data)))
        except (ValueError, OSError) as exc:
            result.update(verdict="INCONCLUSIVE", reasons=[str(exc)])
        print("Report", save_report(ROOT / "runs", "paired", result))
        print(result["verdict"], *result["reasons"], sep="\n")
        return {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2}[result["verdict"]]
    elif args.action == "replay":
        replay(args.game_id, args.version)
    elif args.action == "probe":
        if not 0 <= args.index < 100000:
            parser.error("index must be between 0 and 99999")
        turns = list(probes(args.index + 1, args.seed))
        print(MAP + turns[-1], end="")
        # Feed the entire prefix so stateful candidates see the same history.
        for label, path in [("Python", REFERENCE), ("Candidate", args.candidate)]:
            output, _ = execute(command(path), MAP + "".join(turns))
            print(label, responses(output, len(turns))[-1])
    elif args.action == "case":
        data, expected = cases[args.name]
        print(data, end="")
        print("Expected", expected)
        for label, path in [("Python", REFERENCE), ("Candidate", args.candidate)]:
            output, _ = execute(command(path), data)
            print(label, responses(output, 1)[0])
    else:
        if not 1 <= args.count <= 100000:
            parser.error("--count must be between 1 and 100000")
        if args.action == "check":
            try:
                check(args.candidate, args.mode, args.count, args.seed, holdout=args.holdout)
            except OSError as exc:
                print(f"INCONCLUSIVE: {exc}", file=sys.stderr)
                return 2
            return 0
        changes = measure(args.candidate, args.count, args.seed, 5 if args.action == "benchmark" else 1)
        return int(args.strict and changes > 0)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        sys.exit(f"Check failed: {error}")

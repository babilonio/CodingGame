"""Generate an offline product with a replaceable, tested example protocol."""
import argparse
import json
from pathlib import Path
import re
import shutil

from .arena import MatrixSpec


BOT = r'''#include <iostream>

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int input;
    while (std::cin >> input) {
        const char* action = input >= 5 ? "HIGH" : "LOW";
        for (int i = 0; i < @LINES@; ++i) {
            std::cout << action << '\n';
        }
        std::cout.flush();
    }
}
'''

BOT_VARIABLE = r'''#include <iostream>

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int input;
    while (std::cin >> input) {
        int count = (input % 3) + 1;
        const char* action = input >= 5 ? "HIGH" : "LOW";
        for (int i = 0; i < count; ++i) {
            std::cout << action << '\n';
        }
        std::cout.flush();
    }
}
'''

REFERENCE = '''"""Frozen example decisions for the port check."""
import sys

for line in sys.stdin:
    action = "LOW" if int(line) < 5 else "HIGH"
    print(*([action] * @LINES@), sep="\\n", flush=True)
'''

REFERENCE_VARIABLE = '''"""Frozen variable-arity example decisions for the port check."""
import sys

for line in sys.stdin:
    value = int(line)
    action = "LOW" if value < 5 else "HIGH"
    count = (value % 3) + 1
    print(*([action] * count), sep="\\n", flush=True)
'''

CONTRACTS = '''"""Example protocol. Replace with the product's syntax and preconditions."""
LINES = @LINES@


def split_input(data):
    if data.rstrip("\\r\\n") not in tuple("0123456789") or len(data.splitlines()) != 1:
        raise ValueError("Expected one digit")
    return "", data.strip() + "\\n"


def responses(output, count):
    if len(output) != LINES * count or any(line not in ("LOW", "HIGH") for line in output):
        raise ValueError("Invalid response")
    return [tuple(output[i:i + LINES]) for i in range(0, len(output), LINES)]


def check_action(lines, turn, geometry):
    _, data = split_input(turn)
    action, = responses(lines, 1)
    if int(data) == 0 and "HIGH" in action:
        raise ValueError("HIGH requires positive input")
    return action


def parse_case(case):
    geometry, turn = split_input(case["input"])
    if not isinstance(case["expected"], list):
        raise ValueError("Expected a list of commands")
    return geometry + turn, check_action(case["expected"], turn, geometry)
'''

CONTRACTS_VARIABLE = '''"""Example variable-arity protocol. Replace with the product's syntax and preconditions."""


def split_input(data):
    if data.rstrip("\\r\\n") not in tuple("0123456789") or len(data.splitlines()) != 1:
        raise ValueError("Expected one digit")
    return "", data.strip() + "\\n"


def expected_lines(turn_index, turn, geometry):
    _, data = split_input(turn)
    return (int(data) % 3) + 1


def responses(output, count):
    if type(count) is not int or count < 1 or not output or any(line not in ("LOW", "HIGH") for line in output):
        raise ValueError("Invalid response")
    if count != 1:
        raise ValueError("Variable-arity protocol requires expected_lines or parse_batch for multi-turn output")
    return [tuple(output)]


def check_action(lines, turn, geometry):
    _, data = split_input(turn)
    count = expected_lines(0, turn, geometry)
    if len(lines) != count or any(line not in ("LOW", "HIGH") for line in lines):
        raise ValueError("Invalid response")
    if int(data) == 0 and "HIGH" in lines:
        raise ValueError("HIGH requires positive input")
    return tuple(lines)


def parse_case(case):
    geometry, turn = split_input(case["input"])
    if not isinstance(case["expected"], list):
        raise ValueError("Expected a list of commands")
    return geometry + turn, check_action(case["expected"], turn, geometry)
'''

SCENARIOS = '''"""Deterministic examples and reproducible interactive sessions."""
import random

from .contracts import LINES


def examples():
    yield "zero", "0\\n", ("LOW",) * LINES
    yield "below", "4\\n", ("LOW",) * LINES
    yield "boundary", "5\\n", ("HIGH",) * LINES


def strategy_cases():
    yield from examples()
    yield "flexible", "7\\n", None


def sequence():
    return "", ["1\\n", "9\\n", "3\\n"], [("LOW",) * LINES, ("HIGH",) * LINES, ("LOW",) * LINES]


def batches(count, seed):
    rng = random.Random(seed)
    yield "", [f"{rng.randrange(10)}\\n" for _ in range(count)]
'''

SCENARIOS_VARIABLE = '''"""Deterministic examples and reproducible variable-arity interactive sessions."""
import random


def examples():
    yield "zero", "0\\n", ("LOW",)
    yield "below", "4\\n", ("LOW", "LOW")
    yield "boundary", "5\\n", ("HIGH", "HIGH", "HIGH")


def strategy_cases():
    yield from examples()
    yield "flexible", "7\\n", None


def sequence():
    return "", ["1\\n", "8\\n", "3\\n"], [("LOW", "LOW"), ("HIGH", "HIGH", "HIGH"), ("LOW",)]


def batches(count, seed):
    rng = random.Random(seed)
    yield "", [f"{rng.randrange(10)}\\n" for _ in range(count)]
'''

ADAPTER = '''"""Factory bindings for a synthetic protocol. Replace before live use."""
import json
from pathlib import Path

from factory.replay import two_player_summary
from .contracts import LINES, check_action, parse_case, responses, split_input
from .scenarios import batches, examples, sequence, strategy_cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ID = "@PUZZLE@"
SOURCE = HERE / "bot.cpp"
REFERENCE = @REFERENCE@
CANDIDATE = ROOT / "build" / HERE.name / "bot"
RUNS = ROOT / "runs" / HERE.name
HISTORY = json.loads((HERE / "history.json").read_text())
FIRST_MS, TURN_MS = @FIRST@, @TURN@

MUTATIONS = [
    ("missing flush", "std::cout.flush();", "", "turn 0: Response deadline"),
    ("illegal syntax", '"LOW"', '"BAD"', "turn 0: Invalid response"),
    ("threshold", "input >= 5", "input > 5", "boundary: expected"),
    ("stale input", "const char* action", "static const char* action", "sequence: expected"),
]


def check_result(log, turns):
    if any(type(n) is not int for n in log["scores"]):
        raise ValueError("Expected integer scores")


def summarize(log, original):
    return two_player_summary(log, original, 1000, responses, check_result)


def analyze_battle(log, seat):
    if type(seat) is not int or seat not in (0, 1) or not isinstance(log["frames"], list):
        raise ValueError("Invalid battle")
    turns = high = 0
    for frame in log["frames"]:
        if frame.get("agent") == seat:
            action, = responses(frame["stdout"].splitlines(), 1)
            high += action.count("HIGH")
            turns += 1
    return {"turns": turns, "high_actions": high}
'''

ADAPTER_VARIABLE = '''"""Factory bindings for a synthetic variable-arity protocol. Replace before live use."""
import json
from pathlib import Path

from factory.replay import two_player_summary
from .contracts import check_action, expected_lines, parse_case, responses, split_input
from .scenarios import batches, examples, sequence, strategy_cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ID = "@PUZZLE@"
SOURCE = HERE / "bot.cpp"
REFERENCE = @REFERENCE@
CANDIDATE = ROOT / "build" / HERE.name / "bot"
RUNS = ROOT / "runs" / HERE.name
HISTORY = json.loads((HERE / "history.json").read_text())
FIRST_MS, TURN_MS = @FIRST@, @TURN@

MUTATIONS = [
    ("missing flush", "std::cout.flush();", "", "turn 0: Response deadline"),
    ("illegal syntax", '"LOW"', '"BAD"', "turn 0: Invalid response"),
    ("wrong arity", "int count = (input % 3) + 1;", "int count = (input % 3) + 2;", "turn 0: Program sent extra output"),
    ("threshold", "input >= 5", "input > 5", "boundary: expected"),
]


def check_result(log, turns):
    if any(type(n) is not int for n in log["scores"]):
        raise ValueError("Expected integer scores")


def summarize(log, original):
    return two_player_summary(log, original, 1000, responses, check_result)


def analyze_battle(log, seat):
    if type(seat) is not int or seat not in (0, 1) or not isinstance(log["frames"], list):
        raise ValueError("Invalid battle")
    turns = high = 0
    for frame in log["frames"]:
        if frame.get("agent") == seat:
            action, = responses(frame["stdout"].splitlines(), 1)
            high += action.count("HIGH")
            turns += 1
    return {"turns": turns, "high_actions": high}
'''

TESTS = '''from importlib import import_module
import unittest

adapter = import_module("products.@SLUG@.adapter")


class AdapterTests(unittest.TestCase):
    def test_examples(self):
        for _, data, expected in adapter.examples():
            case = {"input": data, "expected": list(expected)}
            self.assertEqual(adapter.parse_case(case), (data, expected))

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            adapter.responses([], 1)
        with self.assertRaises(ValueError):
            adapter.check_action(["HIGH"] * adapter.LINES, "0\\n", "")

    def test_batch_is_reproducible(self):
        self.assertEqual(list(adapter.batches(12, 3)), list(adapter.batches(12, 3)))
'''


TESTS_VARIABLE = '''from importlib import import_module
import unittest

adapter = import_module("products.@SLUG@.adapter")


class AdapterTests(unittest.TestCase):
    def test_examples(self):
        for _, data, expected in adapter.examples():
            case = {"input": data, "expected": list(expected)}
            self.assertEqual(adapter.parse_case(case), (data, expected))

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            adapter.responses([], 1)
        with self.assertRaises(ValueError):
            adapter.check_action(["LOW"], "4\\n", "")
        with self.assertRaises(ValueError):
            adapter.check_action(["HIGH"], "0\\n", "")

    def test_batch_is_reproducible(self):
        self.assertEqual(list(adapter.batches(12, 3)), list(adapter.batches(12, 3)))
'''


def _json(data):
    return json.dumps(data, indent=2) + "\n"


def _parse_lines(raw):
    if raw == "variable":
        return raw
    try:
        return int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Expected a positive integer or 'variable'") from exc


def scaffold(slug, puzzle_id, lines, *, first_ms=1000, turn_ms=50, root=Path("."),
             dry_run=False, with_reference=False):
    """Return generated paths relative to root. Never replace existing work."""
    if not re.fullmatch("[a-z][a-z0-9_]*", slug):
        raise ValueError("Expected a lowercase product slug")
    if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]*", puzzle_id):
        raise ValueError("Invalid puzzle ID")
    variable = lines == "variable"
    if (not variable and (type(lines) is not int or lines <= 0)) or any(
        type(n) is not int or n <= 0 for n in (first_ms, turn_ms)
    ):
        raise ValueError("Expected positive line count and budgets")
    if not variable and lines * len("HIGH\n") > 4096:
        raise ValueError("Example replies exceed the factory output limit")
    root = Path(root)
    product = Path("products") / slug
    reference = Path("legacy") / f"{slug}.py" if with_reference else product / "reference.py"
    for path in (product, reference):
        dest = root / path
        if dest.parent.is_symlink() or dest.exists() or dest.is_symlink():
            raise FileExistsError(f"Refusing to overwrite or follow links at {path}")

    def render(template):
        rendered = (template.replace("@FIRST@", str(first_ms))
                    .replace("@TURN@", str(turn_ms)).replace("@SLUG@", slug)
                    .replace("@PUZZLE@", puzzle_id).replace("@REFERENCE@", f'ROOT / "{reference}"'))
        return rendered if variable else rendered.replace("@LINES@", str(lines))

    lines_label = "variable (1-3)" if variable else str(lines)
    protocol_desc = (
        "Read one digit per turn and flush (digit % 3) + 1 LOW or HIGH commands."
        if variable
        else f"Read one digit per turn and flush {lines} LOW or HIGH commands."
    )
    mutations_desc = (
        "Omit flushing, corrupt syntax, emit wrong line count or shift the threshold."
        if variable
        else "Omit flushing, corrupt syntax, shift the threshold or retain stale input."
    )
    readme_lines = (
        "on `(digit % 3) + 1` lines" if variable else f"on {lines} lines"
    )
    portal = {
        "name": slug.replace("_", " ").title(), "id": puzzle_id, "icon": "code",
        "port": "Compare the example bot with frozen Python decisions.",
        "strategy": "Check response syntax, boundary cases and repeated decisions.",
        "mutations": mutations_desc,
        "protocol": protocol_desc,
        "scenarios": "Exercise both sides of the threshold.",
        "evidence": {"title": "Offline example", "note": "No ranked evidence yet.",
                     "links": [["Guide", "README.md"]], "metrics": [["Lines per turn", lines_label]]},
    }
    spec = {"layouts": {"L1": "a", "L2": "b"}, "required_strata": ["a", "b"],
            "seats": [0, 1], "profiles": ["default"], "opponents": {"v1": "A", "v2": "B"},
            "metrics": {}}
    MatrixSpec(**spec)
    bot_tpl = BOT_VARIABLE if variable else BOT
    adapter_tpl = ADAPTER_VARIABLE if variable else ADAPTER
    contracts_tpl = CONTRACTS_VARIABLE if variable else CONTRACTS
    scenarios_tpl = SCENARIOS_VARIABLE if variable else SCENARIOS
    tests_tpl = TESTS_VARIABLE if variable else TESTS
    reference_tpl = REFERENCE_VARIABLE if variable else REFERENCE
    files = {
        "__init__.py": "",
        "__main__.py": "from factory.cli import run\nfrom . import adapter\n\n"
                       'if __name__ == "__main__":\n    run(adapter)\n',
        "bot.cpp": render(bot_tpl), "adapter.py": render(adapter_tpl),
        "contracts.py": render(contracts_tpl), "scenarios.py": scenarios_tpl,
        "portal.json": _json(portal), "history.json": "[]\n", "tickets.json": "[]\n",
        "tests/test_adapter.py": render(tests_tpl),
        "README.md": f"""# {slug}

Run `make PRODUCT={slug} phase2` at the repository root.
Each synthetic turn supplies one digit. Reply LOW below five and HIGH otherwise
{readme_lines}. The reference lives in `{reference}`.
Replace the synthetic protocol, reference, cases, mutations, replay checks and
telemetry before using {puzzle_id} online. See [onboarding](../../factory/ONBOARDING.md).
""",
        "arena/arena_spec.json": _json(spec),
        "arena/README.md": """# Offline panel

The two layouts and two families are examples. Freeze real aliases, strata,
profiles and seats before collecting matrices. Keep the private layout mapping,
spent ledger and raw CSVs under runs/. Supply a product referee and row validator.
See [arena commands](../../../factory/README.md#offline-arena).
""",
    }
    paths = {product / name: text for name, text in files.items()}
    paths[reference] = render(reference_tpl)
    if not dry_run:
        (root / product).mkdir(parents=True)
        try:
            for path, text in paths.items():
                dest = root / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("x", encoding="utf-8") as stream:
                    stream.write(text)
        except BaseException:
            shutil.rmtree(root / product)
            raise
    return list(paths)


def scaffold_experiment(
    product,
    ticket_id,
    *,
    env_fingerprint,
    target_tier="Legend",
    priority=1,
    title=None,
    root=Path("."),
    dry_run=False,
):
    """Create validated starter experiment templates without enrolling or executing anything."""
    from factory import campaign, job as job_mod, tickets

    if not re.fullmatch("[a-z][a-z0-9_]*", product):
        raise ValueError("Expected a lowercase product slug")
    if not re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]+", ticket_id):
        raise ValueError("Use a ticket ID such as ABC-001")
    if not re.fullmatch(r"[^:]+:[0-9a-f]{64}", env_fingerprint):
        raise ValueError("Expected env_fingerprint format '<Tier>:<64-hex-sha256>'")
    if not isinstance(target_tier, str) or not target_tier.strip():
        raise ValueError("target_tier must be a non-empty string")
    root = Path(root)
    prod_dir = root / "products" / product
    if prod_dir.is_symlink() or not prod_dir.is_dir():
        raise ValueError(f"Product directory not found: products/{product}")
    exp_rel = Path("products") / product / "experiments" / ticket_id.lower().replace("-", "")
    exp_abs = root / exp_rel
    if exp_abs.parent.is_symlink() or exp_abs.exists() or exp_abs.is_symlink():
        raise FileExistsError(f"Refusing to overwrite or follow links at {exp_rel}")

    objective = {
        "campaign_id": f"{product.replace('_', '-')}-{target_tier.strip().lower()}-01",
        "product": product,
        "connector": "codingame",
        "goal_predicate": {
            "target_metric": "tier",
            "operator": "==",
            "target_value": target_tier.strip(),
            "require_settled": True,
            "min_settled_samples": 1,
        },
        "budgets": {
            "cost_meter": f"{ticket_id.lower()}-meter",
            "max_cost_units": 12,
            "max_wall_seconds": 172800,
            "max_tickets": 12,
            "max_external_evals": 160,
            "max_releases": 6,
            "max_stagnant_cycles": 3,
        },
        "authority": {"release_authorized": False, "rollback_authorized": False},
    }
    campaign.validate_objective(objective)

    ticket_doc = {
        "id": ticket_id,
        "priority": int(priority),
        "title": title or f"{ticket_id} candidate for {target_tier.strip()}",
        "evidence": f"{env_fingerprint} baseline evidence pending.",
        "criteria": "Pass local parity, sanitizer, latency, independent review, sealed matrix, and paired live screen.",
        "replays": [],
    }
    tickets.validate(ticket_doc)

    mod_prefix = f"products.{product}.experiments.{ticket_id.lower().replace('-', '')}"
    gates_doc = {
        "manifest_version": 1,
        "env_fingerprint": env_fingerprint,
        "gates": [
            {"gate_id": "strategy", "kind": "verify", "runner": "factory.job", "required": True},
            {"gate_id": "sanitizer", "kind": "sanitizer", "runner": "factory.job", "required": True},
            {"gate_id": "parity", "kind": "custom", "runner": f"{mod_prefix}.parity", "required": True},
            {"gate_id": "latency", "kind": "latency", "runner": f"{mod_prefix}.latency", "required": True},
            {"gate_id": "matrix", "kind": "offline_matrix", "runner": f"{mod_prefix}.qualify", "required": True},
            {"gate_id": "paired", "kind": "live_paired", "runner": "factory.job", "required": True},
        ],
    }
    job_mod._validate_gate_manifest(gates_doc)

    audit_tpl = f'''"""Phase-aware audit skeleton for {ticket_id}.

Implement product-specific ledger, matrix, and seed checks before returning PASS.
"""


def audit(phase="auto"):
    raise NotImplementedError(
        "Implement product-specific pre/post-qualification checks for {ticket_id} (phase={{phase!r}})."
    )


if __name__ == "__main__":
    audit()
'''
    files = {
        exp_rel / "objective.template.json": _json(objective),
        exp_rel / "ticket.template.json": _json(ticket_doc),
        exp_rel / "gates.template.json": _json(gates_doc),
        exp_rel / "audit.py": audit_tpl,
        exp_rel / "README.md": (f"# {ticket_id}\n\n<!-- factory:paired-summary:v1 BEGIN -->\n"
                                "<!-- factory:paired-summary:v1 END -->\n"),
    }
    if not dry_run:
        exp_abs.mkdir(parents=True)
        try:
            for rel, text in files.items():
                dest = root / rel
                with dest.open("x", encoding="utf-8") as stream:
                    stream.write(text)
        except BaseException:
            shutil.rmtree(exp_abs)
            raise
    return list(files)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("new")
    new.add_argument("slug")
    new.add_argument("--puzzle-id", required=True)
    new.add_argument("--lines", required=True, type=_parse_lines)
    new.add_argument("--first-ms", type=int, default=1000)
    new.add_argument("--turn-ms", type=int, default=50)
    new.add_argument("--root", type=Path, default=Path("."))
    new.add_argument("--dry-run", action="store_true")
    new.add_argument("--with-reference", action="store_true")

    exp = sub.add_parser("experiment")
    exp.add_argument("product")
    exp.add_argument("ticket_id")
    exp.add_argument("--env-fingerprint", required=True)
    exp.add_argument("--target-tier", default="Legend")
    exp.add_argument("--priority", type=int, default=1)
    exp.add_argument("--title")
    exp.add_argument("--root", type=Path, default=Path("."))
    exp.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "new":
            paths = scaffold(
                args.slug,
                args.puzzle_id,
                args.lines,
                first_ms=args.first_ms,
                turn_ms=args.turn_ms,
                root=args.root,
                dry_run=args.dry_run,
                with_reference=args.with_reference,
            )
        else:
            paths = scaffold_experiment(
                args.product,
                args.ticket_id,
                env_fingerprint=args.env_fingerprint,
                target_tier=args.target_tier,
                priority=args.priority,
                title=args.title,
                root=args.root,
                dry_run=args.dry_run,
            )
        for path in paths:
            print(path)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

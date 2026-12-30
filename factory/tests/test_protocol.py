"""Unit and end-to-end checks for variable-arity protocol framing (M1)."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from factory import batch, checks
from factory.runner import digest


class ProtocolFramingTests(unittest.TestCase):
    def test_turn_lines_and_parse_batch_legacy(self):
        product = SimpleNamespace(
            LINES=2,
            responses=lambda output, count: [
                tuple(output[i:i + 2]) for i in range(0, len(output), 2)
            ][:count],
        )
        self.assertEqual(checks.turn_lines(product, "", ["a\n", "b\n"]), 2)
        self.assertEqual(
            checks.parse_batch(product, ["x", "y", "z", "w"], ["a\n", "b\n"], ""),
            [("x", "y"), ("z", "w")],
        )

    def test_turn_lines_and_parse_batch_variable(self):
        def check_action(lines, turn, _geometry):
            if "BAD" in lines:
                raise ValueError("bad token")
            return (turn.strip(), tuple(lines))

        product = SimpleNamespace(
            expected_lines=lambda _index, turn, _geometry: int(turn),
            check_action=check_action,
        )
        turns = ["2\n", "3\n", "1\n"]
        resolver = checks.turn_lines(product, "", turns)
        self.assertEqual([resolver(i, t) for i, t in enumerate(turns)], [2, 3, 1])
        self.assertEqual(
            checks.parse_batch(product, ["a", "b", "c", "d", "e", "f"], turns, ""),
            [("2", ("a", "b")), ("3", ("c", "d", "e")), ("1", ("f",))],
        )
        with self.assertRaisesRegex(ValueError, "Expected 6 output lines, received 5"):
            checks.parse_batch(product, ["a", "b", "c", "d", "e"], turns, "")
        with self.assertRaisesRegex(ValueError, "turn 1: bad token"):
            checks.parse_batch(product, ["a", "b", "c", "BAD", "e", "f"], turns, "")

    def test_parse_batch_custom(self):
        product = SimpleNamespace(
            parse_batch=lambda output, turns, geometry: [
                (geometry, turn.strip(), output[i]) for i, turn in enumerate(turns)
            ]
        )
        self.assertEqual(
            checks.parse_batch(product, ["u", "v"], ["1\n", "2\n"], "G\n"),
            [("G\n", "1", "u"), ("G\n", "2", "v")],
        )
        bad = SimpleNamespace(parse_batch=lambda _output, _turns, _geometry: [])
        with self.assertRaisesRegex(ValueError, "Expected 2 responses, received 0"):
            checks.parse_batch(bad, ["u", "v"], ["1\n", "2\n"], "")

    def test_turn_lines_and_parse_batch_rejections(self):
        with self.assertRaises(ValueError):
            checks.turn_lines(SimpleNamespace(), "", ["1\n"])
        with self.assertRaises(ValueError):
            checks.turn_lines(SimpleNamespace(LINES=True), "", ["1\n"])
        with self.assertRaises(ValueError):
            checks.turn_lines(SimpleNamespace(expected_lines=2), "", ["1\n"])
        with self.assertRaises(ValueError):
            checks.parse_batch(SimpleNamespace(expected_lines=2), [], ["1\n"], "")
        with self.assertRaises(ValueError):
            checks.parse_batch(SimpleNamespace(parse_batch="nope"), [], ["1\n"], "")
        for bad in (0, -1, True, "2"):
            prod = SimpleNamespace(
                expected_lines=lambda _i, _t, _g, val=bad: val,
                check_action=lambda lines, _t, _g: tuple(lines),
            )
            with self.subTest(bad=bad):
                resolver = checks.turn_lines(prod, "", ["1\n"])
                with self.assertRaisesRegex(ValueError, "turn 0"):
                    resolver(0, "1\n")
                with self.assertRaisesRegex(ValueError, "turn 0"):
                    checks.parse_batch(prod, ["x"], ["1\n"], "")

    def test_variable_product_end_to_end_checks_and_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bot = root / "var_bot.py"
            bot.write_text(
                "import sys\n"
                "header = sys.stdin.readline().strip()\n"
                "for line in sys.stdin:\n"
                "    n = int(line)\n"
                "    print(*([f'{header}:{n}:{i}' for i in range(n)]), sep='\\n', flush=True)\n"
            )
            sha = digest(bot.read_bytes())
            holdout = root / "holdout.json"
            holdout.write_text(
                json.dumps(
                    {
                        "candidate_sha256": sha,
                        "cases": [{"input": "H\n3\n", "expected": ["H:3:0", "H:3:1", "H:3:2"]}],
                    }
                )
            )

            def split_input(data):
                first, rest = data.splitlines(keepends=True)
                return first, rest

            def expected_lines(_index, turn, _geometry):
                return int(turn)

            def check_action(lines, turn, geometry):
                expected = [f"{geometry.strip()}:{int(turn)}:{i}" for i in range(int(turn))]
                if lines != expected:
                    raise ValueError(f"Expected {expected}, received {lines}")
                return tuple(lines)

            def parse_case(case):
                geometry, turn = split_input(case["input"])
                return geometry + turn, check_action(case["expected"], turn, geometry)

            product = SimpleNamespace(
                ID="var-mock",
                REFERENCE=bot,
                FIRST_MS=1000,
                TURN_MS=200,
                RUNS=root / "runs",
                split_input=split_input,
                expected_lines=expected_lines,
                check_action=check_action,
                parse_case=parse_case,
                examples=lambda: [("two", "H\n2\n", ("H:2:0", "H:2:1"))],
                strategy_cases=lambda: [("flex", "H\n3\n", None)],
                sequence=lambda: (
                    "H\n",
                    ["2\n", "3\n", "1\n"],
                    [("H:2:0", "H:2:1"), ("H:3:0", "H:3:1", "H:3:2"), ("H:1:0",)],
                ),
                batches=lambda count, _seed: iter(
                    [("H\n", (f"{(i % 3) + 1}\n" for i in range(count)))]
                ),
            )
            self.assertFalse(hasattr(product, "LINES"))
            port_report = checks.check(product, bot, "port", 6, 42, directory=root / "runs")
            self.assertEqual(port_report["verdict"], "PASS")
            strat_report = checks.check(
                product, bot, "strategy", 6, 42, directory=root / "runs", holdout=holdout
            )
            self.assertEqual(strat_report["verdict"], "PASS")
            self.assertEqual(strat_report["holdout"]["passed"], 1)
            self.assertEqual(batch.measure(product, bot, 6, 42, 2, directory=root / "runs"), 0)


if __name__ == "__main__":
    unittest.main()

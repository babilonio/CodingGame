"""Black-box programs exercise live pipes, with no arena access."""
import sys
import unittest

from factory.interactive import interact, InteractionError


def run(program, requests=("first\n", "second\n"), **kwargs):
    return interact([sys.executable, "-E", "-c", program], requests, lines=2,
                    first_timeout=0.6, turn_timeout=0.2, **kwargs)


class InteractiveTests(unittest.TestCase):
    def test_fragmented_outputs_and_stderr(self):
        results = run("""
import os, sys
for line in sys.stdin:
    os.write(2, b'x' * 100000)
    os.write(1, b'one')
    os.write(1, b' two\\r\\n')
    print(line.strip(), flush=True)
""")
        self.assertEqual([r.lines for r in results], [["one two", "first"], ["one two", "second"]])
        self.assertTrue(all(0 <= r.elapsed_ms < 600 for r in results))

    def test_requires_flush_before_more_input(self):
        with self.assertRaisesRegex(InteractionError, 'turn 0.*deadline'):
            run("import sys\nfor line in sys.stdin: print('a\\nb', flush=False)")

    def test_short_second_response(self):
        with self.assertRaisesRegex(InteractionError, 'turn 1.*deadline'):
            run("import sys\ninput()\nprint('a\\nb', flush=True)\ninput()\nprint('a', flush=True)\ninput()")

    def test_exit_and_output_failures(self):
        for program, reason in [
            ("input(); print('one')", "incomplete"),
            ("input(); raise SystemExit(2)", "incomplete|exited"),
            ("input(); print('a\\nb\\nc', flush=True)", "extra"),
            ("input(); print('a\\nb', flush=True); input()", "exited|incomplete"),
            ("input(); print('a\\nb', flush=True); raise SystemExit(7)", "exited"),
            ("input(); print('a\\nb', flush=True); import time; time.sleep(3)", "deadline"),
            ("input(); print('a\\nb', flush=True); import sys; sys.stdin.read(); print('c')", "extra"),
            ("input(); print('x' * 5000)", "output limit"),
            ("input(); import os; os.write(1, b'\\xff\\nb\\n')", "UTF-8"),
        ]:
            with self.subTest(program=program), self.assertRaisesRegex(InteractionError, reason):
                run(program, ["one\n"], shutdown_timeout=0.2)

    def test_writer_cannot_block_past_deadline(self):
        with self.assertRaisesRegex(InteractionError, "deadline"):
            run("import time; time.sleep(5)", ["x" * 1000000])

    def test_limit_stderr(self):
        with self.assertRaisesRegex(InteractionError, "stderr limit"):
            run("import sys; input(); print('x' * 10000, file=sys.stderr)", stderr_limit=1024)

    def test_variable_lines_callable(self):
        program = """
import sys
for line in sys.stdin:
    n = int(line)
    for i in range(n):
        print(f"L{i}", flush=False)
    sys.stdout.flush()
"""
        results = interact(
            [sys.executable, "-E", "-c", program],
            ("2\n", "3\n", "1\n"),
            lines=lambda _index, request: int(request),
            first_timeout=0.6,
            turn_timeout=0.2,
        )
        self.assertEqual(
            [r.lines for r in results],
            [["L0", "L1"], ["L0", "L1", "L2"], ["L0"]],
        )

    def test_variable_lines_catches_extra_and_short(self):
        program = "import sys\nfor line in sys.stdin:\n    print('a\\nb', flush=True)\n"
        with self.assertRaisesRegex(InteractionError, "turn 1.*extra"):
            interact(
                [sys.executable, "-E", "-c", program],
                ("2\n", "1\n"),
                lines=lambda _index, request: int(request),
                first_timeout=0.6,
                turn_timeout=0.2,
            )
        with self.assertRaisesRegex(InteractionError, "turn 1.*deadline"):
            interact(
                [sys.executable, "-E", "-c", program],
                ("2\n", "3\n"),
                lines=lambda _index, request: int(request),
                first_timeout=0.6,
                turn_timeout=0.2,
            )

    def test_rejects_invalid_line_counts(self):
        for bad in (0, -1, True, "1"):
            with self.subTest(static=bad), self.assertRaises(ValueError):
                interact(
                    [sys.executable, "-E", "-c", "pass"],
                    ("1\n",),
                    lines=bad,
                    first_timeout=0.6,
                    turn_timeout=0.2,
                )
            with self.subTest(callable_ret=bad), self.assertRaisesRegex(ValueError, "turn 0"):
                interact(
                    [sys.executable, "-E", "-c", "pass"],
                    ("1\n",),
                    lines=lambda _index, _request, value=bad: value,
                    first_timeout=0.6,
                    turn_timeout=0.2,
                )

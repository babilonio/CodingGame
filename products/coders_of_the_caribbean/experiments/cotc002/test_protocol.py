"""Fault injections for the frozen tournament runner."""
import sys
import unittest

from factory.interactive import InteractionError
from ...scenarios import bow
from .matches import Monitor, player


class ProtocolTest(unittest.TestCase):
    def exchange(self, reply):
        request = bow(1)
        script = ("import sys,time\n"
                  f"for _ in range({len(request.splitlines())}): sys.stdin.readline()\n"
                  + reply)
        monitor = Monitor()
        with player([sys.executable, "-c", script], monitor) as send:
            send(0, request)
        return monitor.counters(1)

    def test_bad_output(self):
        for code in (
            "print('WAIT\\nWAIT')",
            "print('WAIT\\npartial',end='')",
            "print('WAIT',flush=True);sys.stdin.read();print('late',end='')",
            "print('WAIT',flush=True);time.sleep(.02);print('WAIT')",
            "print('WAIT',flush=True);sys.exit(1)",
            "print('BAD')",
            "pass",
        ):
            with self.subTest(code=code), self.assertRaises((InteractionError, ValueError)):
                self.exchange(code)

    def test_warning(self):
        self.assertEqual(self.exchange("print('WAIT');print('warn',file=sys.stderr)"), (1, 0))
        self.assertEqual(self.exchange("print('WAIT')"), (0, 0))
        self.assertEqual(Monitor(replies=1, exited=True).counters(2), (0, 1))


if __name__ == "__main__":
    unittest.main()

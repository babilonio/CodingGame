import sys
import unittest

from factory.arena import strict_bot_session
from factory.interactive import InteractionError
from products.mad_pod_racing import adapter
from products.mad_pod_racing.arena.matches import match
from products.mad_pod_racing.arena.referee import Race, options, track
from products.mad_pod_racing.experiments.mpr001.replay_parity import check


def command(code):
    return [sys.executable, "-u", "-c", "import sys,time; input(); "+code]


class Protocol(unittest.TestCase):
    def play(self, code):
        with strict_bot_session(command(code),expected_lines=2,first_turn_ms=300,
                                validator=lambda lines,_:adapter.responses(lines,1)) as (decide,m):
            decide(0,"3\n")
        return m.counters(1)

    def test_bad_programs(self):
        for code in ["sys.exit(1)", "print('0 0 0')", "print('0 0 101\\n0 0 0')",
                     "print('0 0 0\\n0 0 0\\nextra')", "time.sleep(1)",
                     "print('0 0 0\\n0 0 0');sys.stdin.read();print('trailing',end='')",
                     "print('0 0 0\\n0 0 0');sys.exit(2)"]:
            with self.subTest(code=code), self.assertRaises((ValueError,InteractionError)):
                self.play(code)

    def test_warning(self):
        self.assertEqual(self.play("print('0 0 0\\n0 0 0');print('warn',file=sys.stderr)"),(1,0))

    def test_elimination(self):
        for seat in (0,1):
            cmds=[command("print('0 0 0\\n0 0 0');sys.stdin.read()")]*2
            cmds[seat]=command("print('bad\\nbad')")
            with self.assertRaisesRegex(RuntimeError, f"Elimination seat {seat} turn 0"):
                match(17,cmds)

    def test_bad_protocol(self):
        for moves in [["1 2 -1","2 3 100"],["1 2 BOOSTED","2 3 100"],
                      ["2147483648 0 0","2 3 100"],["1 2 3 extra","2 3 100"]]:
            with self.assertRaises(ValueError):
                adapter.responses(moves,1)
        data = Race(track(17)).request(0)
        for bad in [data[:-4], data+"1\n", data.replace("-1 1","-1 9")]:
            with self.assertRaises(ValueError):
                adapter.split_input(bad)

    def test_replay_state_required(self):
        race = Race(track(9))
        log = dict(game_options=options(9),frames=[{}],scores=[0,0])
        while race.scores is None:
            for i in range(2):
                state = race.request(i).splitlines()[-4:]
                log["frames"].append(dict(agent=i,stdout="0 0 0\n0 0 0",
                    stderr="" if i else "\n".join("POD "+line for line in state)))
            race.step(["0 0 0"]*4)
        self.assertEqual(check(log)["transitions"],99)
        trace = log["frames"][3]
        trace["stderr"] = trace["stderr"].replace("POD ","POD 1 ",1)
        with self.assertRaisesRegex(ValueError,"diverged"):
            check(log)
        trace["stderr"]=""
        with self.assertRaisesRegex(ValueError,"Missing independently"):
            check(log)

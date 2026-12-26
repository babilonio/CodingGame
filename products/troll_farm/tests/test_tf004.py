"""Public, deterministic TF-004 regressions. No archived games required."""
import csv
from pathlib import Path
import subprocess
import tempfile
import unittest

from products.troll_farm import contracts
from products.troll_farm.scenarios import MAP, sequence, strategy_cases, troll, turn

SOURCE = Path(__file__).resolve().parents[1] / 'experiments' / 'tf004'
WALK = (1, 1, 1, 1)
LOG = (0, 0, 0, 0, 0, 1)


class Challenger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.bot = Path(temp.name) / 'candidate'
        subprocess.run(['g++', '-std=c++17', '-O2', str(SOURCE / 'candidate.cpp'),
                        '-o', cls.bot], check=True)

    def play(self, geometry, frames):
        lines = subprocess.check_output([self.bot], input=geometry+''.join(frames),
                                        text=True, timeout=5).splitlines()
        self.assertEqual(len(lines), len(frames))
        return [contracts.check_action([a],s,geometry) for a,s in zip(lines,frames)]

    def test_strategy_and_seed_sequence(self):
        for name, data, expected in strategy_cases():
            with self.subTest(name=name):
                board,state = contracts.split_input(data)
                result, = self.play(board,[state])
                if expected:
                    self.assertEqual(result, expected)
        board,frames,expected = sequence()
        self.assertEqual(self.play(board,frames),expected)

    def test_invalid_input(self):
        for bad in (turn(troll(owner=2)), turn(troll(owner=-1)), turn(troll(),troll()),
                    turn(troll(3,2)), turn(troll(skills=(0,2,2,2))), '0 0 0'):
            self.assertEqual(subprocess.check_output([self.bot], input=MAP+bad,
                                                     text=True, timeout=3),'WAIT\n')

    def test_specialist_requires_exact_iron(self):
        units = [troll(4,4,skills=(2,2,2,2)), troll(1,2,uid=2,skills=WALK)]
        trees = [('BANANA',10,1,4,6,0,3)]
        frames = [turn(*units,stock=(6,18,2,0,i,0),trees=trees) for i in [4,6]]
        before,after = self.play(MAP,frames)
        self.assertIn('MINE 0',before)
        self.assertNotIn('TRAIN',before)
        self.assertIn('TRAIN 2 4 0 2',after)
        self.assertNotIn('MINE',after)

    def test_disconnected_mine(self):
        board = MAP.replace('.0..............', '.0#.............')
        board = '\n'.join(line if i==0 else line[:2]+'#'+line[3:]
                          for i,line in enumerate(board.splitlines()))+'\n'
        state = turn(troll(4,4,skills=WALK),troll(1,2,uid=2,skills=WALK),
                     stock=(6,18,2,0,0,0))
        self.assertNotIn('MINE',self.play(board,[state])[0])

    def test_single_exit_yields_to_carrier(self):
        board = MAP.replace('.0..............','#0..............').replace(
            '................','.#..............',1).replace('...~','.#.~')
        state = turn(troll(3,1,skills=WALK,load=LOG),troll(2,1,uid=2,skills=WALK),
                     trees=[('APPLE',2,1,4,20,1,1)])
        lines = self.play(board,[state]*6)
        self.assertIn('HARVEST 2',lines[0])
        self.assertIn('MOVE 0 2 1',lines[-1])
        self.assertNotIn('HARVEST 2',lines[-1])
        self.assertIn('MOVE 2',lines[-1])

    def test_no_spawn_debit_when_board_depleted(self):
        units = [troll(3,1,skills=WALK),troll(2,1,uid=2,skills=WALK)]
        state = turn(*units,trees=[('LEMON',5,1,4,12,2,3)],stock=(10,20,10,0,6,0))
        self.assertNotIn('TRAIN',self.play(MAP,[state]*138)[-1])

    def test_disjoint_maps_and_qualified_panel(self):
        seeds = set()
        for folder in (SOURCE.parent/'tf003', SOURCE):
            for file in sorted(folder.glob('*.seeds')):
                values = list(map(int,file.read_text().split()))
                self.assertEqual(len(values),len(set(values)))
                self.assertFalse(seeds.intersection(values))
                seeds.update(values)
        with (SOURCE/'qualification.csv').open() as f:
            rows = list(csv.reader(f))
        self.assertEqual(len(rows),128*2*4)
        scores = [(int(r[5])>int(r[4]))+.5*(r[5]==r[4]) for r in rows]
        self.assertGreaterEqual(sum(scores)/len(rows),.65)

    def test_archive_diagnostics(self):
        with (SOURCE/'diagnostics.csv').open() as f:
            rows = {r['game']:r for r in csv.DictReader(f)}
        self.assertEqual(len(rows),22)
        for row in rows.values():
            self.assertEqual([row[k] for k in ('blocked','failed','cycle')],['0']*3)
        self.assertLess(int(rows['953404757']['age']),24)
        self.assertEqual(rows['953413033']['iron'],'0')
        for game,score in [('953402625',418),('953410399',402)]:
            self.assertGreaterEqual(int(rows[game]['score']),score)

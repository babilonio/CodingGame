from importlib import import_module
import unittest

adapter = import_module("products.legends_of_code_magic.adapter")


class AdapterTests(unittest.TestCase):
    def test_examples(self):
        for _, data, expected in adapter.examples():
            case = {"input": data, "expected": list(expected)}
            self.assertEqual(adapter.parse_case(case), (data, expected))

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            adapter.responses([], 1)
        with self.assertRaises(ValueError):
            adapter.check_action(["USE 1 -1"] * adapter.LINES, "0\n", "")

    def test_batch_is_reproducible(self):
        self.assertEqual(list(adapter.batches(12, 3)), list(adapter.batches(12, 3)))

    def test_reject_invalid_actions(self):
        from products.legends_of_code_magic.scenarios import state
        turn = state(2, [6], [3], [4])
        for bad in ("ATTACK 1 0", "ATTACK 61 -1", "ATTACK 1 -2", "SUMMON -1", "PASS;",
                    "USE 13 2", "PICK 0", "ATTACK 1 1", "SUMMON 13;ATTACK 13 -1",
                    "SUMMON 13;SUMMON 13", "ATTACK 1 -1;ATTACK 1 -1", "PASS msg"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                adapter.check_action([bad], turn, "")
        for bad in ("SUMMON 1", "PICK 3", "PICK -1", "PASS;PASS", "PASS ;PASS"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                adapter.check_action([bad], next(adapter.examples())[1], "")

    def test_reject_keywords_and_truncated_frames(self):
        turn = next(adapter.examples())[1]
        for data in (turn.replace("------", "---G--"), turn.replace("------", "-----W"),
                     turn[:-14], turn + "0\n"):
            with self.assertRaises(ValueError):
                adapter.split_input(data)

from pathlib import Path
import unittest

from products.code_of_kutulu.arena import replay_parity

ROOT = Path(__file__).resolve().parents[3]
PROBE = ROOT / "runs" / "code_of_kutulu" / "diagnostic_probe" / "probe_optionless.json"


class ReplayParityUnitTests(unittest.TestCase):
    def test_parse_map_and_cokin_reject_bad_shapes(self):
        with self.assertRaises(ValueError):
            replay_parity._parse_map_line("COK_MAP TRACE_INPUT bad")
        with self.assertRaises(ValueError):
            replay_parity._parse_cokin("COK_IN 0 2 ; EXPLORER:0:0:0:250:2:3")

    @unittest.skipUnless(PROBE.is_file(), "private discovery probe is not present")
    def test_probe_parity_and_negative_controls(self):
        import json
        raw = json.loads(PROBE.read_bytes())
        report = replay_parity.check_log(raw)
        self.assertEqual(report["verdict"], "PASS")
        self.assertRegex(report["game_options"], r"^seed=-?[0-9]+$")
        self.assertEqual(report["scores"], [88, 69, 87, 56])
        self.assertEqual(report["turns"], 89)
        controls = replay_parity.negative_controls(raw)
        self.assertEqual(controls["verdict"], "PASS")
        self.assertTrue(all(v == "PASS" for v in controls["controls"].values()))

    @unittest.skipUnless((PROBE.parent / "probe_diag_1.json").is_file(),
                         "private diagnostic probes are not present")
    def test_all_three_live_probes_pass_with_tie_steps(self):
        import json
        cases = {
            "probe_diag_1.json": ([108, 107, 38, 89], 109, 44),
            "probe_diag_2.json": ([93, 92, 66, 91], 94, 10),
        }
        for name, (scores, turns, min_ties) in cases.items():
            raw = json.loads((PROBE.parent / name).read_bytes())
            report = replay_parity.check_log(raw)
            self.assertEqual(report["verdict"], "PASS")
            self.assertEqual(report["scores"], scores)
            self.assertEqual(report["turns"], turns)
            self.assertGreaterEqual(report["movement_tie_steps"], min_ties)
            controls = replay_parity.negative_controls(raw)
            self.assertEqual(controls["verdict"], "PASS")
            self.assertTrue(all(v == "PASS" for v in controls["controls"].values()))


if __name__ == "__main__":
    unittest.main()

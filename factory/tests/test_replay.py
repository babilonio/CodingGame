import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from factory import replay


class ReplayInspectTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _base_log(self, **overrides):
        log = {
            "game_id": 123456,
            "agents": [
                {"index": 0, "me": True, "agent_id": -1, "nickname": "SecretSelf"},
                {"index": 1, "me": False, "agent_id": 999, "nickname": "SecretRival"},
            ],
            "scores": [500, 100],
            "ranking": [0, 1],
            "frames": [
                {"frame": 0, "referee": "Game starting..."},
                {"frame": 1, "agent": 0, "referee": "$0 moved", "stdout": "RAW_OUT", "stderr": "RAW_ERR" * 1200},
                {"frame": 2, "agent": 1, "referee": "Timeout! $1 inactive", "error": "timeout"},
            ],
        }
        log.update(overrides)
        return log

    def test_unwrap_shapes_options_states_and_privacy(self):
        for name, payload in (
            ("raw.json", self._base_log()),
            ("log.json", {"log": self._base_log(game_options=None)}),
            ("resp.json", {"response": {"log": self._base_log(game_options="")}}),
            ("present.json", {"response": {"log": self._base_log(game_options="nbZones=4\nnbDrones=5")}}),
        ):
            p = self.root / name
            p.write_text(json.dumps(payload), encoding="utf-8")
            info = replay.inspect_log(p)
            dump = json.dumps(info)
            for secret in ("SecretSelf", "SecretRival", "RAW_OUT", "RAW_ERR"):
                self.assertNotIn(secret, dump)
            self.assertEqual(info["game_id"], 123456)
            self.assertEqual(info["own_seats"], [0])
            self.assertEqual(info["error_frames"], [2])
            self.assertEqual(info["timeout_frames"], [2])
            self.assertTrue(info["stderr_summary"]["0"]["suspected_truncation"])
            self.assertEqual(info["stderr_summary"]["0"]["without_trailing_newline"], 1)

        self.assertEqual(replay.inspect_log(self.root / "raw.json")["game_options_state"], "missing")
        self.assertEqual(replay.inspect_log(self.root / "log.json")["game_options_state"], "null")
        self.assertEqual(replay.inspect_log(self.root / "resp.json")["game_options_state"], "empty")
        self.assertEqual(replay.inspect_log(self.root / "present.json")["game_options"], "nbZones=4\nnbDrones=5")

    def test_cli_json_and_oversized_rejection(self):
        p = self.root / "sample.json"
        p.write_text(json.dumps(self._base_log(game_options="seed=7")), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "factory.replay", "inspect", str(p)],
            capture_output=True,
            text=True,
            check=True,
        )
        parsed = json.loads(proc.stdout)
        self.assertEqual(parsed["game_options"], "seed=7")
        with self.assertRaisesRegex(ValueError, "exceeds"):
            replay.inspect_log(p, max_bytes=10)
        bad = self.root / "bad.json"
        bad.write_text(json.dumps({"hello": "world"}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "agents"):
            replay.inspect_log(bad)


class MultiplayerIdentityAndFaultTests(unittest.TestCase):
    def _make_log(self, seat=0, opp_ids=(101, 202, 303), options="seed=9", scores=None, frames=None):
        agents = []
        opp_iter = iter(opp_ids)
        total = len(opp_ids) + 1
        for idx in range(total):
            if idx == seat:
                agents.append({"index": idx, "me": True, "agent_id": 777})
            else:
                agents.append({"index": idx, "me": False, "agent_id": next(opp_iter)})
        return {
            "game_id": 555,
            "game_options": options,
            "agents": agents,
            "scores": list(scores) if scores is not None else [10] * total,
            "frames": list(frames) if frames is not None else [],
        }

    def test_verify_identity_supports_p2_p3_p4_and_rejects_invalid_specs(self):
        # Legacy 2p still works.
        replay.verify_identity(
            self._make_log(seat=1, opp_ids=(999,)),
            {"seat": 1, "opponent": 999, "options": "seed=9"},
        )
        # 3p and 4p work for every seat index 0..P-1 with exact opponent ordering.
        for seat in range(3):
            replay.verify_identity(
                self._make_log(seat=seat, opp_ids=(11, 22)),
                {"seat": seat, "opponents": [11, 22], "options": "seed=9"},
            )
        for seat in range(4):
            replay.verify_identity(
                self._make_log(seat=seat, opp_ids=(101, 202, 303)),
                {"seat": seat, "opponents": [101, 202, 303], "options": "seed=9"},
            )
        # Wrong opponent order rejected.
        with self.assertRaisesRegex(ValueError, "differ"):
            replay.verify_identity(
                self._make_log(seat=2, opp_ids=(101, 202, 303)),
                {"seat": 2, "opponents": [101, 303, 202], "options": "seed=9"},
            )
        # Both opponent and opponents rejected.
        with self.assertRaisesRegex(ValueError, "exactly one"):
            replay.verify_identity(
                self._make_log(seat=0, opp_ids=(101,)),
                {"seat": 0, "opponent": 101, "opponents": [101], "options": "seed=9"},
            )
        # Bool rejected for both single and list forms.
        with self.assertRaisesRegex(ValueError, "integer"):
            replay.pair_opponents({"opponent": True})
        with self.assertRaisesRegex(ValueError, "non-empty list of integer"):
            replay.pair_opponents({"opponents": [101, False]})
        with self.assertRaisesRegex(ValueError, "non-empty list of integer"):
            replay.pair_opponents({"opponents": []})
        # Missing both rejected.
        with self.assertRaisesRegex(ValueError, "exactly one"):
            replay.pair_opponents({"seat": 0})

    def test_is_candidate_fault_supports_seats_above_one(self):
        log_neg = self._make_log(seat=2, opp_ids=(11, 22, 33), scores=[5, 4, -1, 2])
        self.assertTrue(replay.is_candidate_fault(log_neg, 2))
        self.assertFalse(replay.is_candidate_fault(log_neg, 3))
        log_err = self._make_log(
            seat=3,
            opp_ids=(11, 22, 33),
            scores=[5, 4, 3, 0],
            frames=[{"frame": 1, "agent": 3, "error": "timeout"}],
        )
        self.assertTrue(replay.is_candidate_fault(log_err, 3))
        self.assertFalse(replay.is_candidate_fault(log_err, 0))
        self.assertFalse(replay.is_candidate_fault(log_err, -1))


if __name__ == "__main__":
    unittest.main()

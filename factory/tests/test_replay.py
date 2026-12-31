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


if __name__ == "__main__":
    unittest.main()

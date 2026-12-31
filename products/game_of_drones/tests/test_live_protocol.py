import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path

from products.game_of_drones.arena import panel, referee, replay_parity

adapter = import_module("products.game_of_drones.adapter")


def build_log(seed, game_id=100, *, traced_rounds=200, stderr_newline=False,
              truncate_last=False, referee_strings=True, display=True):
    game = referee.Game(seed)
    policy_a, policy_b = panel.make_policy("swarm"), panel.make_policy("auction")
    frames = []
    if display:
        frame = {"frame": 0}
        if referee_strings:
            frame["referee"] = "Game starting..."
        frames.append(frame)
    index = len(frames)
    while not game.done:
        round_index = game.round
        requests = [game.request(seat) for seat in range(2)]
        targets = [policy_a.act(panel.observe(game, 0)),
                   policy_b.act(panel.observe(game, 1))]
        for seat in range(2):
            frame = {"frame": index, "agent": seat,
                     "stdout": "\n".join(f"{x} {y}" for x, y in targets[seat]) + "\n"}
            if referee_strings:
                frame["referee"] = f"${seat} moved their drones"
            if seat == 0 and round_index < traced_rounds:
                lines = ["GOD_IN " + row for row in requests[seat].splitlines()]
                if truncate_last and round_index == traced_rounds - 1:
                    cut = game.Z + 1
                    partial = lines[cut][:9]
                    lines = lines[:cut] + [partial]
                stderr = "\n".join(lines)
                if stderr_newline:
                    stderr += "\n"
                frame["stderr"] = stderr
            else:
                frame["stderr"] = ""
            frames.append(frame)
            index += 1
        game.step([tuple(x) for x in targets])
    log = {"game_id": game_id,
           "agents": [{"index": 0, "agent_id": 7, "me": True},
                      {"index": 1, "agent_id": 9}],
           "game_options": replay_parity.format_game_options(game.Z, game.D, seed),
           "scores": list(game.scores),
           "frames": frames}
    original = {"game_id": game_id, "seat": 0, "opponent": 9,
                "options": log["game_options"]}
    return log, original


class GameOptionsTests(unittest.TestCase):
    def test_format_and_parse_canonical(self):
        text = replay_parity.format_game_options(4, 7, 1798711491692)
        self.assertEqual(text, "nbZones=4\nnbDrones=7\ngameSeed=1798711491692")
        self.assertEqual(replay_parity.parse_game_options(text),
                         {"nbZones": 4, "nbDrones": 7, "gameSeed": 1798711491692})
        self.assertEqual(replay_parity.game_options_seed(text), 1798711491692)

    def test_reject_malformed_missing_extra_duplicate_and_types(self):
        bad = [
            None, "", "seed=1",
            "nbZones=4\nnbDrones=7",
            "nbZones=4\ngameSeed=5",
            "nbZones=4\nnbDrones=7\ngameSeed=5\nextra=1",
            "nbZones=4\nnbZones=4\ngameSeed=5",
            "nbZones=4\nnbDrones=7.0\ngameSeed=5",
            "nbZones=4\nnbDrones=seven\ngameSeed=5",
            "nbZones=4\nnbDrones=7\ngameSeed=+5",
            "nbZones=4\nnbDrones=7\ngameSeed=5\n",
            "nbDrones=7\nnbZones=4\ngameSeed=5",
            "nbZones=4\nnbDrones=7\ngameSeed=5\nbad",
            "nbZones=4\nnbDrones=7\ngameSeed=5=6",
        ]
        for text in bad:
            with self.subTest(text=text), self.assertRaises(ValueError):
                replay_parity.parse_game_options(text)

    def test_reject_out_of_range(self):
        bad = [
            replay_parity.format_game_options(3, 7, 5),
            replay_parity.format_game_options(9, 7, 5),
            replay_parity.format_game_options(4, 2, 5),
            replay_parity.format_game_options(4, 12, 5),
            replay_parity.format_game_options(4, 7, 0),
            replay_parity.format_game_options(4, 7, -3),
        ]
        for text in bad:
            with self.subTest(text=text), self.assertRaises(ValueError):
                replay_parity.parse_game_options(text)

    def test_format_bounds_are_accepted(self):
        for z in (4, 8):
            for d in (3, 11):
                text = replay_parity.format_game_options(z, d, 1)
                self.assertEqual(replay_parity.parse_game_options(text),
                                 {"nbZones": z, "nbDrones": d, "gameSeed": 1})


class TraceParityTests(unittest.TestCase):
    def test_stripped_trailing_newline_keeps_last_line(self):
        log, _ = build_log(1, traced_rounds=200, stderr_newline=False)
        result = replay_parity.compare(log, 0, traced=True, min_traced=10)
        self.assertEqual(result["turns"], 200)
        self.assertEqual(result["traced_turns"], 200)
        self.assertEqual(result["scores"], log["scores"])

    def test_trailing_newline_still_accepted(self):
        log, _ = build_log(1, traced_rounds=200, stderr_newline=True)
        result = replay_parity.compare(log, 0, traced=True, min_traced=10)
        self.assertEqual(result["traced_turns"], 200)

    def test_mid_line_cap_truncation_at_last_nonempty_frame(self):
        log, _ = build_log(1, traced_rounds=12, truncate_last=True)
        result = replay_parity.compare(log, 0, traced=True, min_traced=10)
        self.assertEqual(result["turns"], 200)
        self.assertEqual(result["traced_turns"], 11)

    def test_partial_prefix_cap_line_at_end_accepted(self):
        log, _ = build_log(1, traced_rounds=12)
        last_index = max(i for i, frame in enumerate(log["frames"])
                         if frame.get("agent") == 0 and frame.get("stderr"))
        lines = log["frames"][last_index]["stderr"].splitlines()
        log["frames"][last_index]["stderr"] = "\n".join(lines[:-1] + ["GOD_"])
        result = replay_parity.compare(log, 0, traced=True, min_traced=10)
        self.assertEqual(result["traced_turns"], 11)

    def test_unexpected_stderr_in_earlier_frame_fails(self):
        log, _ = build_log(1, traced_rounds=12)
        for frame in log["frames"]:
            if frame.get("agent") == 0 and frame.get("stderr"):
                frame["stderr"] += "\nERROR unexpected"
                break
        with self.assertRaises(ValueError):
            replay_parity.compare(log, 0, traced=True, min_traced=10)

    def test_unexpected_stderr_final_line_fails(self):
        log, _ = build_log(1, traced_rounds=12)
        last_index = max(i for i, frame in enumerate(log["frames"])
                         if frame.get("agent") == 0 and frame.get("stderr"))
        log["frames"][last_index]["stderr"] += "\nERROR unexpected"
        with self.assertRaises(ValueError):
            replay_parity.compare(log, 0, traced=True, min_traced=10)

    def test_earlier_line_unexpected_in_last_frame_fails(self):
        log, _ = build_log(1, traced_rounds=12)
        last_index = max(i for i, frame in enumerate(log["frames"])
                         if frame.get("agent") == 0 and frame.get("stderr"))
        log["frames"][last_index]["stderr"] = "ERROR\n" + log["frames"][last_index]["stderr"]
        with self.assertRaises(ValueError):
            replay_parity.compare(log, 0, traced=True, min_traced=10)

    def test_options_layout_must_match_trace(self):
        log, _ = build_log(1, traced_rounds=12)
        options = replay_parity.parse_game_options(log["game_options"])
        wrong_z = 5 if options["nbZones"] == 4 else 4
        bad_z = json.loads(json.dumps(log))
        bad_z["game_options"] = replay_parity.format_game_options(
            wrong_z, options["nbDrones"], options["gameSeed"])
        with self.assertRaises(ValueError):
            replay_parity.compare(bad_z, 0, traced=True, min_traced=10)
        wrong_d = 4 if options["nbDrones"] == 3 else 3
        bad_d = json.loads(json.dumps(log))
        bad_d["game_options"] = replay_parity.format_game_options(
            options["nbZones"], wrong_d, options["gameSeed"])
        with self.assertRaises(ValueError):
            replay_parity.compare(bad_d, 0, traced=True, min_traced=10)

    def test_diagnostic_requires_distinct_seeds(self):
        log_a, _ = build_log(1, game_id=901, traced_rounds=200)
        log_b, _ = build_log(2, game_id=902, traced_rounds=200)
        with tempfile.TemporaryDirectory() as tmp:
            path_a = Path(tmp) / "a.json"
            path_b = Path(tmp) / "b.json"
            path_dup = Path(tmp) / "dup.json"
            path_a.write_text(json.dumps({"response": {"log": log_a}}))
            path_b.write_text(json.dumps({"response": {"log": log_b}}))
            result = replay_parity.diagnostic([path_a, path_b])
            self.assertEqual(result["verdict"], "PASS")
            self.assertEqual(len({g["seed"] for g in result["games"]}), 2)
            dup = json.loads(json.dumps(log_a))
            dup["game_id"] = 999
            path_dup.write_text(json.dumps({"response": {"log": dup}}))
            with self.assertRaises(ValueError):
                replay_parity.diagnostic([path_a, path_dup])


class RefereeAndAdapterTests(unittest.TestCase):
    def test_benign_referee_strings_allowed(self):
        log, original = build_log(1, traced_rounds=200)
        result = replay_parity.compare(log, 0, traced=True, min_traced=10)
        self.assertEqual(result["turns"], 200)
        summary = adapter.summarize(log, original)
        self.assertEqual(summary["turns"], 200)
        self.assertEqual(summary["scores"], log["scores"])
        missing = json.loads(json.dumps(log))
        for frame in missing["frames"]:
            frame.pop("referee", None)
        replay_parity.compare(missing, 0, traced=True, min_traced=10)
        adapter.summarize(missing, original)

    def test_bad_referee_error_and_timeout_fail_closed(self):
        log, original = build_log(1, traced_rounds=200)
        mutations = []
        bad_start = json.loads(json.dumps(log))
        bad_start["frames"][0]["referee"] = "¤RED¤Failure: invalid input§RED§\nseed=5"
        mutations.append(bad_start)
        wrong_agent = json.loads(json.dumps(log))
        wrong_agent["frames"][1]["referee"] = "$1 moved their drones"
        mutations.append(wrong_agent)
        non_string = json.loads(json.dumps(log))
        non_string["frames"][2]["referee"] = 123
        mutations.append(non_string)
        late_start = json.loads(json.dumps(log))
        late_start["frames"][3]["referee"] = "Game starting..."
        mutations.append(late_start)
        error_frame = json.loads(json.dumps(log))
        error_frame["frames"][1]["error"] = "boom"
        mutations.append(error_frame)
        timeout_frame = json.loads(json.dumps(log))
        timeout_frame["frames"][2]["timeout"] = True
        mutations.append(timeout_frame)
        for broken in mutations:
            with self.assertRaises(ValueError):
                replay_parity.compare(broken, 0, traced=True, min_traced=10)
            with self.assertRaises(ValueError):
                adapter.summarize(broken, original)

    def test_adapter_referee_accepts_display_and_agent_strings(self):
        log, original = build_log(1, traced_rounds=200)
        summary = adapter.summarize(log, original)
        self.assertEqual(summary["result"], "won" if log["scores"][0] > log["scores"][1]
                         else ("draw" if log["scores"][0] == log["scores"][1] else "lost"))
        self.assertEqual(summary["scores"], [float(x) for x in log["scores"]])


if __name__ == "__main__":
    unittest.main()

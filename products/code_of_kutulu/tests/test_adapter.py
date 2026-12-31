from importlib import import_module
import unittest

adapter = import_module("products.code_of_kutulu.adapter")


class AdapterTests(unittest.TestCase):
    def test_examples(self):
        for _, data, expected in adapter.examples():
            case = {"input": data, "expected": list(expected)}
            self.assertEqual(adapter.parse_case(case), (data, expected))

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            adapter.responses([], 1)
        with self.assertRaises(ValueError):
            adapter.check_action(["JUMP"], "4\n", "")

    def test_batch_is_reproducible(self):
        self.assertEqual(list(adapter.batches(12, 3)), list(adapter.batches(12, 3)))

    def test_accepts_message_and_unknown_map(self):
        self.assertEqual(adapter.responses(["WAIT feast"], 1), [("WAIT feast",)])
        self.assertEqual(adapter.responses(["MOVE -1 4 stay"], 1), [("MOVE -1 4 stay",)])
        geometry, turns = next(adapter.batches(1, 7))
        split_geometry, turn = adapter.split_input(geometry + turns[0])
        self.assertEqual(len(split_geometry.splitlines()), int(split_geometry.splitlines()[1]) + 3)
        adapter.check_action(["WAIT"], turn, split_geometry)


class SummarizeTests(unittest.TestCase):
    def _log(self):
        return {
            "game_id": 123,
            "game_options": "seed=7",
            "agents": [
                {"index": 0, "me": True, "agent_id": -1},
                {"index": 1, "me": False, "agent_id": 11},
                {"index": 2, "me": False, "agent_id": 22},
                {"index": 3, "me": False, "agent_id": 33},
            ],
            "scores": [1.0, 0.0, 0.0, 0.0],
            "ranking": [0, 1, 2, 3],
            "frames": [
                {"frame": 0},
                {"frame": 1, "agent": 0, "stdout": "WAIT"},
                {"frame": 2, "agent": 1, "stdout": "WAIT"},
                {"frame": 3, "agent": 2, "stdout": "WAIT"},
                {"frame": 4, "agent": 3, "stdout": "WAIT"},
                {"frame": 5, "agent": 0, "stdout": "WAIT"},
            ],
        }

    def test_strict_summarize_and_analyze(self):
        log = self._log()
        original = {"game_id": 123, "options": "seed=7", "seat": 0,
                    "opponents": [11, 22, 33], "scores": [0.0, 0.0, 0.0, 0.0]}
        summary = adapter.summarize(log, original)
        self.assertEqual(summary["result"], "won")
        self.assertEqual(summary["turns"], 2)
        self.assertEqual(summary["own_rank"], 1)
        metrics = adapter.analyze_battle(log, 0)
        self.assertEqual((metrics["turns"], metrics["moves"], metrics["waits"]), (2, 0, 2))

    def _original(self):
        return {"game_id": 123, "options": "seed=7", "seat": 0,
                "opponents": [11, 22, 33], "scores": [0.0, 0.0, 0.0, 0.0]}

    def test_opponent_plan_stdout_and_invalid_move_summary_pass(self):
        log = self._log()
        log["frames"][2]["stdout"] = "PLAN"
        log["frames"][3]["summary"] = "Invalid move from $1\nInvalid move from $3"
        summary = adapter.summarize(log, self._original())
        self.assertEqual(summary["result"], "won")
        self.assertEqual(summary["scores"], [1, 0, 0, 0])

    def test_opponent_timeout_and_error_frames_pass(self):
        log = self._log()
        log["frames"][2]["timeout"] = True
        log["frames"][3]["error"] = "opponent crashed"
        summary = adapter.summarize(log, self._original())
        self.assertEqual(summary["result"], "won")

    def test_full_rules_own_actions(self):
        for command in ("PLAN", "LIGHT", "YELL", "WAIT", "MOVE 0 1"):
            for message in ("", " take cover"):
                log = self._log()
                log["frames"][1]["stdout"] = command + message
                adapter.summarize(log, self._original())
                metrics = adapter.analyze_battle(log, 0)
                self.assertEqual(metrics[command.split()[0].lower()+"s"], 1 + (command == "WAIT"))

    def test_invalid_full_rules_actions_and_faults(self):
        for update in [{"stdout": s} for s in ("PLAN!", "LIGHTER", "yell", "YELL;MOVE",
                       "MOVE 1", "MOVE 2147483648 0", "LIGHT\nWAIT", "PL AN")] + [
                           {"error": "failed"}, {"timeout": True}, {"summary": "Invalid effect from $0"}]:
            log = self._log()
            log["frames"][1].update(update)
            with self.assertRaises(ValueError):
                adapter.summarize(log, self._original())
            with self.assertRaises(ValueError):
                adapter.analyze_battle(log, 0)

    def test_own_seat_missing_stdout_fails_closed(self):
        for value in (None, "", "   "):
            log = self._log()
            if value is None:
                del log["frames"][1]["stdout"]
            else:
                log["frames"][1]["stdout"] = value
            with self.assertRaises(ValueError):
                adapter.summarize(log, self._original())

    def test_own_seat_timeout_fails_closed(self):
        log = self._log()
        log["frames"][1]["timeout"] = True
        with self.assertRaises(ValueError):
            adapter.summarize(log, self._original())

    def test_own_seat_error_fails_closed(self):
        log = self._log()
        log["frames"][1]["error"] = "candidate crashed"
        with self.assertRaises(ValueError):
            adapter.summarize(log, self._original())

    def test_own_seat_invalid_move_summary_fails_closed(self):
        log = self._log()
        log["frames"][3]["summary"] = "Invalid move from $0"
        with self.assertRaises(ValueError):
            adapter.summarize(log, self._original())

    def test_summary_seat_references_are_zero_indexed(self):
        log = self._log()
        log["agents"] = [
            {"index": 0, "me": False, "agent_id": 11},
            {"index": 1, "me": True, "agent_id": -1},
            {"index": 2, "me": False, "agent_id": 22},
            {"index": 3, "me": False, "agent_id": 33},
        ]
        log["scores"] = [1.0, 1.0, 0.0, 0.0]
        log["ranking"] = [0, 1, 2, 3]
        log["frames"].append({"frame": 6, "agent": 1, "stdout": "WAIT"})
        original = {"game_id": 123, "options": "seed=7", "seat": 1,
                    "opponents": [11, 22, 33], "scores": [0.0, 0.0, 0.0, 0.0]}
        log["frames"][3]["summary"] = "Invalid move from $0"
        self.assertEqual(adapter.summarize(log, original)["scores"], [1, 1, 0, 0])
        log["frames"][3]["summary"] = "Invalid move from $1"
        with self.assertRaises(ValueError):
            adapter.summarize(log, original)

    def _dq_log(self, scores, counts, ranking=None, missing_stdout=()):
        log = self._log()
        log["scores"] = scores
        log["ranking"] = [0, 1, 2, 3] if ranking is None else ranking
        turns = max(scores) + 1
        frames = [{"frame": 0}]
        for turn in range(turns):
            for agent in range(4):
                if turn < counts[agent]:
                    frame = {"frame": len(frames), "agent": agent}
                    if (agent, turn) not in missing_stdout:
                        frame["stdout"] = "WAIT"
                    frames.append(frame)
        log["frames"] = frames
        return log

    def test_opponent_dq_midgame_with_missing_stdout_passes(self):
        log = self._dq_log([2, 2, 2, -1], [3, 3, 3, 2], ranking=[0, 1, 2, 3],
                           missing_stdout={(3, 1)})
        summary = adapter.summarize(log, self._original())
        self.assertEqual(summary["scores"], [2, 2, 2, -1])
        self.assertEqual(summary["turns"], 3)
        self.assertEqual(summary["result"], "draw")
        metrics = adapter.analyze_battle(log, 0)
        self.assertEqual((metrics["turns"], metrics["moves"], metrics["waits"]), (3, 0, 3))
        self.assertEqual(metrics["scores"], [2, 2, 2, -1])
        self.assertEqual(metrics["best_opponent"], 2)

    def test_last_survivor_timeout_after_scored_players(self):
        log = self._log()
        log["scores"] = [0, 0, 0, -1]
        log["frames"][-1] = {"frame": 5, "agent": 3}
        log["tooltips"] = [{"frame": 5, "text": "$3 timeout!"}]
        self.assertEqual(adapter.summarize(log, self._original())["turns"], 2)
        self.assertEqual(adapter.analyze_battle(log, 0)["turns"], 1)

    def test_bonus_sanity_at_turn_cap(self):
        log = self._dq_log([200, 200, 0, 0], [201, 201, 1, 1])
        log["scores"][0] += 42
        self.assertEqual(adapter.summarize(log, self._original())["turns"], 201)

    def test_opponent_dq_turn_zero_passes(self):
        for counts, missing in (([2, 1, 1, 0], ()), ([2, 1, 1, 1], {(3, 0)})):
            log = self._dq_log([1, 0, 0, -1], counts, missing_stdout=missing)
            summary = adapter.summarize(log, self._original())
            self.assertEqual(summary["scores"], [1, 0, 0, -1])
            self.assertEqual(summary["turns"], 2)
            self.assertEqual(summary["result"], "won")
            metrics = adapter.analyze_battle(log, 0)
            self.assertEqual(metrics["turns"], 2)
            self.assertEqual(metrics["own_score"], 1)
            self.assertEqual(metrics["best_opponent"], 0)

    def test_own_seat_negative_score_fails_closed(self):
        log = self._log()
        log["scores"] = [-1.0, 0.0, 0.0, 0.0]
        with self.assertRaises(ValueError):
            adapter.summarize(log, self._original())
        with self.assertRaises(ValueError):
            adapter.analyze_battle(log, 0)

    def test_opponent_score_below_minus_one_fails_closed(self):
        log = self._log()
        log["scores"] = [1.0, 0.0, 0.0, -2.0]
        with self.assertRaises(ValueError):
            adapter.summarize(log, self._original())
        with self.assertRaises(ValueError):
            adapter.analyze_battle(log, 0)

    def test_opponent_dq_frames_must_follow_round_robin_schedule(self):
        log = self._log()
        log["scores"] = [1.0, 0.0, 0.0, -1.0]
        log["frames"] = [
            {"frame": 0},
            {"frame": 1, "agent": 0, "stdout": "WAIT"},
            {"frame": 2, "agent": 1, "stdout": "WAIT"},
            {"frame": 3, "agent": 2, "stdout": "WAIT"},
            {"frame": 4, "agent": 0, "stdout": "WAIT"},
            {"frame": 5, "agent": 3, "stdout": "WAIT"},
        ]
        with self.assertRaises(ValueError):
            adapter.summarize(log, self._original())

    def test_opponent_dq_frame_count_cannot_exceed_turns(self):
        log = self._log()
        log["scores"] = [1.0, -1.0, -1.0, -1.0]
        frames = [{"frame": 0}]
        for index, agent in enumerate([0, 1, 2, 3, 0, 1, 2, 3, 3], start=1):
            frame = {"frame": index, "agent": agent}
            if agent == 0:
                frame["stdout"] = "WAIT"
            frames.append(frame)
        log["frames"] = frames
        with self.assertRaises(ValueError):
            adapter.summarize(log, self._original())

    def test_widened_own_fault_summary_keywords_fail_closed(self):
        for summary in ("Illegal move from $0", "Disqualified $0"):
            log = self._log()
            log["frames"][3]["summary"] = summary
            with self.assertRaises(ValueError):
                adapter.summarize(log, self._original())
        log = self._log()
        log["frames"][3]["summary"] = "Illegal move from $1"
        self.assertEqual(adapter.summarize(log, self._original())["result"], "won")

    def test_reject_bad_frame_and_identity(self):
        log = self._log()
        log["frames"][1]["stdout"] = "JUMP"
        original = {"game_id": 123, "options": "seed=7", "seat": 0,
                    "opponents": [11, 22, 33], "scores": [0.0, 0.0, 0.0, 0.0]}
        with self.assertRaises(ValueError):
            adapter.summarize(log, original)
        log = self._log()
        original["opponents"] = [11, 22, 44]
        with self.assertRaises(ValueError):
            adapter.summarize(log, original)

#!/usr/bin/env python3
"""Unit and integration tests for CR-011 Wave 0 DS-0A replay forensics."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import parse_replays as P  # noqa: E402


def cmd(action="WAIT", site=None, build=None, train=None):
    train_ids = list(train or [])
    action_line = action
    if action == "BUILD":
        action_line = f"BUILD {site} {build}"
    elif action == "MOVE":
        action_line = f"MOVE {site}"
    train_line = "TRAIN" + ("" if not train_ids else " " +
                             " ".join(str(x) for x in train_ids))
    return {
        "action": action,
        "site": site,
        "build": build,
        "train": train_ids,
        "action_line": action_line,
        "train_line": train_line,
    }


class ParsingTests(unittest.TestCase):
    def test_parse_command_text(self):
        parsed = P.parse_command_text("BUILD 7 BARRACKS-KNIGHT\nTRAIN 7 12")
        self.assertEqual(parsed["action"], "BUILD")
        self.assertEqual(parsed["site"], 7)
        self.assertEqual(parsed["build"], "BARRACKS-KNIGHT")
        self.assertEqual(parsed["train"], [7, 12])
        self.assertEqual(parsed["action_line"], "BUILD 7 BARRACKS-KNIGHT")
        self.assertEqual(parsed["train_line"], "TRAIN 7 12")

        parsed = P.parse_command_text("WAIT\nTRAIN")
        self.assertEqual(parsed["action"], "WAIT")
        self.assertEqual(parsed["train"], [])
        with self.assertRaises(ValueError):
            P.parse_command_text("TELEPORT 1 2\nTRAIN")

    def test_warning_extraction_and_classification(self):
        summary = ("$0: [WARNING] Barracks 5 is training\n"
                   "$1: [WARNING] Cannot rebuild: training is in progress")
        events = P.extract_warning_events(summary)
        self.assertEqual(events, [
            (0, "Barracks 5 is training"),
            (1, "Cannot rebuild: training is in progress"),
        ])
        self.assertTrue(P.is_train_rejecting_warning("Barracks 5 is training"))
        self.assertTrue(P.is_train_rejecting_warning(
            "Training too many creeps (160 total gold requested)"))
        self.assertTrue(P.is_train_rejecting_warning(
            "Cannot spawn from 4: not a barracks"))
        self.assertFalse(P.is_train_rejecting_warning(
            "Cannot rebuild: training is in progress"))
        self.assertEqual(
            P.extract_warning_events(
                "$1 failed to provide 2 lines of output in time."), [])

    def test_warning_aware_purchase_attribution_filters_full_line(self):
        # Turn 2: two barracks IDs requested, one warning rejects the full line.
        commands = {
            0: [
                cmd(),                                  # T1 no request
                cmd(train=[5, 12]),                     # T2 rejected entirely
                cmd(train=[5, 12]),                     # T3 valid
                cmd(train=[12]),                        # T4 build warning only
            ],
            1: [
                cmd(),
                cmd(train=[9]),                         # T2 valid for seat 1
                cmd(),
                cmd(),
            ],
        }
        warnings = [
            [[] for _ in range(5)],
            [[] for _ in range(5)],
        ]
        warnings[0][2] = ["Barracks 5 is training"]
        warnings[0][4] = ["Cannot rebuild: training is in progress"]
        warnings[1][2] = ["Barracks 7 is training"]
        result = P.attribute_purchases(commands, warnings)
        # Seat 0: T2 [5,12] rejected, T3 [5,12] valid, T4 [12] valid.
        # Seat 1: T2 [9] rejected. Total requested = 6 IDs, rejected = 3.
        self.assertEqual(result["requested_ids"], 6)
        self.assertEqual(result["requested_train_lines"], 4)
        self.assertEqual(result["rejected_train_lines"], 2)
        self.assertEqual(result["rejected_requested_ids"], 3)
        self.assertEqual(result["valid"], [
            (3, 5), (3, 12), (4, 12),
        ])

    def test_1934990_pattern_filters_nine_warnings_to_thirteen(self):
        # Synthetic replica of the warning pattern in the live CR-008 baseline:
        # early single orders, rejected attempts, then five simultaneous
        # two-barracks orders plus the T196 follow-up.
        turns = 200
        commands = {0: [cmd() for _ in range(turns)],
                    1: [cmd() for _ in range(turns)]}
        for t in (20, 25, 79):
            commands[0][t - 1] = cmd(train=[5])
        for t in range(80, 88):
            commands[0][t - 1] = cmd(train=[5, 12] if t >= 82 else [5])
        commands[0][194] = cmd(train=[5, 12])  # T195 rejected
        commands[0][195] = cmd(train=[5, 12])  # T196 valid
        for t in (103, 125, 148, 168):
            commands[0][t - 1] = cmd(train=[5, 12])
        warnings = [[[] for _ in range(turns + 1)],
                    [[] for _ in range(turns + 1)]]
        for t in (80, 81, 82, 83):
            warnings[0][t] = ["Barracks 5 is training"]
        for t in (84, 85, 86, 87, 195):
            warnings[0][t] = ["Training too many creeps (160 total gold requested)"]
        result = P.attribute_purchases(commands, warnings)
        requested_for_seat0 = sum(
            len(c["train"]) for c in commands[0])
        self.assertEqual(requested_for_seat0, 29)
        self.assertEqual(result["rejected_train_lines"], 9)
        self.assertEqual(result["rejected_requested_ids"], 16)
        valid0 = [(t, s) for t, s in result["valid"] if t <= turns]
        self.assertEqual(len(valid0), 13)
        simultaneous = sorted({
            t for t, s in valid0 if sum(1 for tt, _ in valid0 if tt == t) >= 2
        })
        self.assertEqual(simultaneous, [103, 125, 148, 168, 196])

    def test_purchase_type_inference_and_repurposing(self):
        commands = {
            0: [
                cmd("BUILD", 5, "BARRACKS-KNIGHT"),   # T1 observed build
                cmd(train=[5]),                        # T2 valid: knight
                cmd(train=[5]),                        # T3 valid: knight
                cmd("BUILD", 5, "BARRACKS-GIANT"),    # T4 repurpose request
                cmd(train=[5]),                        # T5 valid: giant/ambiguous
                cmd(train=[6]),                        # T6 unknown site
            ],
            1: [cmd() for _ in range(6)],
        }
        typed = P.infer_purchase_types(
            commands, 0, [(2, 5), (3, 5), (5, 5), (6, 6)])
        self.assertEqual(typed[0]["build_type"], "BARRACKS-KNIGHT")
        self.assertFalse(typed[0]["type_ambiguous"])
        self.assertEqual(typed[2]["build_type"], "BARRACKS-GIANT")
        self.assertTrue(typed[2]["type_ambiguous"])
        self.assertEqual(typed[3]["build_type"], "UNKNOWN")

    def test_opening_double_punch_detection(self):
        hit = P.opening_double_punch([(10, 3), (15, 3)])
        self.assertTrue(hit["five_turn_apart"])
        self.assertEqual(hit["interval"], 5)

        different_site = P.opening_double_punch([(10, 3), (15, 4)])
        self.assertFalse(different_site["five_turn_apart"])
        self.assertEqual(different_site["interval"], 5)

        wrong_gap = P.opening_double_punch([(10, 3), (16, 3)])
        self.assertFalse(wrong_gap["five_turn_apart"])
        self.assertEqual(wrong_gap["interval"], 6)

        simultaneous = P.opening_double_punch([(10, 3), (10, 4)])
        self.assertFalse(simultaneous["five_turn_apart"])
        self.assertEqual(simultaneous["interval"], 0)

        single = P.opening_double_punch([(10, 3)])
        self.assertFalse(single["five_turn_apart"])
        self.assertIsNone(single["interval"])


class GiantEpisodeTests(unittest.TestCase):
    def test_same_target_giant_episode_grouping_matches_plan(self):
        giant_turns = {
            106: 1,
            **{t: 1 for t in range(115, 120)},
            **{t: 1 for t in range(127, 131)},
            **{t: 1 for t in range(139, 146)},
            **{t: 1 for t in range(162, 164)},
            **{t: 1 for t in range(171, 178)},
            **{t: 0 for t in range(178, 180)},
            **{t: 0 for t in range(185, 190)},
        }
        commands = [
            cmd("BUILD", site, "BARRACKS-GIANT")
            if turn in giant_turns
            else cmd("MOVE", "100 100")
            for turn in range(1, 190)
            for site in [giant_turns.get(
                turn, 0 if turn >= 178 else 1)]
        ]
        grouped = P.group_same_target_giant_episodes(commands)
        self.assertEqual(len(grouped["orders"]), 33)
        self.assertEqual(len(grouped["episodes"]), 8)
        self.assertEqual(grouped["runs"], 7)
        self.assertEqual(sum(1 for _, s in grouped["orders"] if s == 1), 26)
        self.assertEqual(sum(1 for _, s in grouped["orders"] if s == 0), 7)
        expected = [
            (1, 106, 106, 1),
            (1, 115, 119, 5),
            (1, 127, 130, 4),
            (1, 139, 145, 7),
            (1, 162, 163, 2),
            (1, 171, 177, 7),
            (0, 178, 179, 2),
            (0, 185, 189, 5),
        ]
        got = [(e["site"], e["turn_start"], e["turn_end"], e["orders"])
               for e in grouped["episodes"]]
        self.assertEqual(got, expected)

    def test_adjacent_site_switch_splits_episode(self):
        commands = [
            cmd(),
            cmd("BUILD", 1, "BARRACKS-GIANT"),
            cmd("BUILD", 0, "BARRACKS-GIANT"),
        ]
        grouped = P.group_same_target_giant_episodes(commands)
        self.assertEqual(len(grouped["episodes"]), 2)
        self.assertEqual(grouped["runs"], 1)


class ProvenanceTests(unittest.TestCase):
    def test_metric_leaf_requires_valid_provenance(self):
        self.assertEqual(P.metric(1, "observed"),
                         {"value": 1, "provenance": "observed"})
        with self.assertRaises(ValueError):
            P.metric(1, "guessed")
        self.assertEqual(P.untagged_fields({"a": P.metric(1, "inferred")}), [])
        self.assertTrue(P.untagged_fields({"a": 1}))
        self.assertTrue(P.untagged_fields({
            "a": {"value": 1, "provenance": "unknown"}}))

    def test_tracked_summary_has_full_provenance(self):
        summary_path = HERE / "summary_50_games.json"
        if not summary_path.is_file():
            self.skipTest("summary output not generated yet")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        for section in ("corpus", "verification", "metrics"):
            self.assertEqual(
                P.untagged_fields(summary[section]), [],
                f"untagged field in {section}")
        text = summary_path.read_text(encoding="utf-8")
        self.assertNotIn("/home/", text)
        self.assertNotIn("/Users/", text)
        for forbidden in ('"frames"', '"stdout"', '"stderr"',
                          '"nickname"', '"log"'):
            self.assertNotIn(forbidden, text)


class DeterministicOutputTests(unittest.TestCase):
    def test_write_outputs_is_byte_deterministic(self):
        summary = {
            "corpus": {"games": P.metric(1, "observed")},
            "verification": {"ok": P.metric(True, "observed")},
            "metrics": {"x": P.metric(0.5, "reconstructed")},
        }
        rows = [{"observed__record_key": "x", "inferred__valid": 1}]
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / "a"
            b = Path(tmp) / "b"
            pa = P.write_outputs(summary, rows, a)
            pb = P.write_outputs(summary, rows, b)
            self.assertEqual(pa[0].read_bytes(), pb[0].read_bytes())
            self.assertEqual(pa[1].read_bytes(), pb[1].read_bytes())


class LiveRunsIntegrationTests(unittest.TestCase):
    """Runs only when CR011_RUNS_DIR points at the private local corpus."""

    @classmethod
    def setUpClass(cls):
        cls.runs_dir = os.environ.get("CR011_RUNS_DIR")
        cls.tmp = None
        cls.summary = None
        cls.tempdir = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls.tempdir.name)
        if cls.runs_dir and not Path(cls.runs_dir).is_dir():
            cls.runs_dir = None
        if cls.runs_dir:
            rc = P.main(["--runs-dir", cls.runs_dir,
                         "--out-dir", str(cls.tmp / "run1")])
            if rc != 0:
                raise RuntimeError("parse_replays main returned non-zero")
            cls.summary = json.loads(
                (cls.tmp / "run1" / "summary_50_games.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tempdir.cleanup()

    def require_runs(self):
        if not self.runs_dir:
            self.skipTest("CR011_RUNS_DIR not set")

    @staticmethod
    def v(node):
        return node["value"] if isinstance(node, dict) and \
            "value" in node and "provenance" in node else node

    def test_deterministic_repeated_run_byte_identical(self):
        self.require_runs()
        rc = P.main(["--runs-dir", self.runs_dir,
                     "--out-dir", str(self.tmp / "run2")])
        self.assertEqual(rc, 0)
        for name in ("summary_50_games.json", "paired_events.csv"):
            a = (self.tmp / "run1" / name).read_bytes()
            b = (self.tmp / "run2" / name).read_bytes()
            self.assertEqual(a, b, f"{name} differs between runs")
            tracked = (HERE / name).read_bytes()
            self.assertEqual(a, tracked, f"{name} differs from tracked output")

    def test_all_50_games_and_go_no_go_metrics(self):
        self.require_runs()
        s = self.summary
        self.assertTrue(self.v(s["verification"]["all_50_games_verified"]))
        self.assertEqual(self.v(s["corpus"]["completed_games_total"]), 50)
        self.assertEqual(self.v(s["verification"]["screen_replays_matched"]), 32)
        self.assertEqual(self.v(s["verification"]["screen_report_hashes_verified"]), 32)
        self.assertEqual(self.v(s["verification"]["replay_sha256_computed"]), 50)
        self.assertEqual(
            self.v(s["verification"]["replay_sha256_verified_against_expected"]), 32)
        self.assertEqual(self.v(s["verification"]["source_sha256_verified"]), 8)
        self.assertEqual(self.v(s["verification"]["scores_verified"]), 50)
        self.assertEqual(self.v(s["verification"]["screen_scores_verified"]), 32)
        self.assertEqual(self.v(s["verification"]["cr010_replays_matched"]), 8)
        self.assertEqual(self.v(s["verification"]["cr006_raw_replays_matched"]), 10)
        base = s["metrics"]["opening_20_baselines"]
        self.assertEqual(self.v(base["cr005"]["same_barracks_first_two_purchases_five_turns_apart_count"]), 1)
        self.assertEqual(self.v(base["opponents"]["same_barracks_first_two_purchases_five_turns_apart_count"]), 12)
        ranked = s["metrics"]["opening_10_ranked"]
        self.assertEqual(self.v(ranked["cr005"]["same_barracks_first_two_purchases_five_turns_apart_count"]), 1)
        self.assertEqual(self.v(ranked["opponents"]["same_barracks_first_two_purchases_five_turns_apart_count"]), 6)
        purchases = s["metrics"]["purchase_attribution_1934990_cr008_baseline"]
        self.assertEqual(self.v(purchases["requested_barracks_ids"]), 29)
        self.assertEqual(self.v(purchases["inferred_valid_purchases"]), 13)
        self.assertEqual(self.v(purchases["simultaneous_valid_order_turns"]),
                         [103, 125, 148, 168, 196])
        giant = s["metrics"]["giant_orders_cr010_pair0_candidate"]
        self.assertEqual(self.v(giant["barracks_giant_orders_total"]), 33)
        self.assertEqual(self.v(giant["same_target_episodes"]), 8)
        self.assertEqual(self.v(giant["site1_orders"]), 26)
        self.assertEqual(self.v(giant["site0_orders"]), 7)
        self.assertEqual(self.v(giant["first_order_turn"]), 106)
        self.assertEqual(self.v(giant["last_order_turn"]), 189)
        self.assertEqual(self.v(giant["uninterrupted_chronological_runs"]), 7)
        fidelity = s["metrics"]["fidelity"]["all50"]
        self.assertEqual(self.v(fidelity["summed_abs_terminal_hp_error"]), 589)
        self.assertEqual(self.v(fidelity["exact_hp_pairs"]), 0)
        self.assertEqual(self.v(fidelity["exact_duration"]), 26)
        self.assertEqual(self.v(fidelity["outcome_sign_agreement"]), 40)
        cr010_fidelity = s["metrics"]["fidelity"]["cr010_completed"]
        self.assertEqual(self.v(cr010_fidelity["summed_abs_terminal_hp_error"]), 51)
        self.assertEqual(
            self.v(cr010_fidelity["matching_policy_prefixes"]),
            [23, 23, 32, 32, 15, 16, 20, 20])
        self.assertEqual(
            self.v(cr010_fidelity["median_matching_policy_prefix"]), 21.5)
        excluded_node = s["corpus"]["excluded_incomplete_pair4"]
        excluded = self.v(excluded_node)
        self.assertEqual(excluded["original_game_id"], 952709999)
        self.assertFalse(excluded["counted_in_50_games"])
        self.assertFalse(excluded["completed_game"])
        self.assertEqual(excluded["reason"], "opponent_timeout")
        self.assertEqual(excluded["timeout_reason_provenance"], "observed")
        self.assertTrue(excluded["opponent_timeout_observed"])
        self.assertEqual(excluded_node["provenance"], "observed")
        self.assertEqual(excluded["observed_scores"], [11.0, -1.0])
        for section in ("corpus", "verification", "metrics"):
            self.assertEqual(P.untagged_fields(s[section]), [])

    def _shadow_copy(self, name):
        dest = self.tmp / name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(self.runs_dir, dest)
        return dest

    @staticmethod
    def _find_pair4_replay(runs_dir):
        for path in sorted(Path(runs_dir).glob("replay-*.json")):
            try:
                obj = json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            original = obj.get("original") if isinstance(obj, dict) else None
            if not isinstance(original, dict):
                continue
            if int(original.get("game_id", -1)) != 952709999:
                continue
            if obj.get("failure") or not obj.get("summary"):
                return path
        raise AssertionError("Pair 4 failed replay not found")

    def test_missing_pair4_replay_does_not_report_observed_timeout(self):
        self.require_runs()
        shadow = self._shadow_copy("shadow_missing_pair4")
        self._find_pair4_replay(shadow).unlink()
        out_dir = self.tmp / "missing_pair4_out"
        rc = P.main(["--runs-dir", str(shadow), "--out-dir", str(out_dir)])
        self.assertEqual(rc, 0)
        summary = json.loads(
            (out_dir / "summary_50_games.json").read_text(encoding="utf-8"))
        node = summary["corpus"]["excluded_incomplete_pair4"]
        excluded = self.v(node)
        self.assertNotEqual(node["provenance"], "observed")
        self.assertFalse(excluded["observed_replay_found"])
        self.assertNotEqual(excluded["reason"], "opponent_timeout")
        self.assertFalse(excluded["opponent_timeout_observed"])
        self.assertNotEqual(excluded["timeout_reason_provenance"], "observed")
        self.assertNotIn("observed_scores", excluded)

    def test_ranked_replay_digest_change_is_never_hash_verified(self):
        self.require_runs()
        shadow = self._shadow_copy("shadow_ranked_whitespace")
        manifest = json.loads(
            (shadow / "cr006_raw" / "manifest.json").read_text(encoding="utf-8"))
        first = manifest["replays"][0]
        path = shadow / "cr006_raw" / Path(first["file"]).name
        original_raw = path.read_bytes()
        original_digest = hashlib.sha256(original_raw).hexdigest()
        modified_raw = original_raw + b" \n"
        path.write_bytes(modified_raw)
        modified_digest = hashlib.sha256(modified_raw).hexdigest()
        self.assertNotEqual(original_digest, modified_digest)
        games, verification, _meta = P.load_games(shadow)
        raw_game = next(g for g in games if g["record_key"] == "raw-00")
        self.assertEqual(raw_game["replay_sha256_computed"], modified_digest)
        self.assertNotEqual(
            raw_game["replay_sha256_computed"], original_digest)
        self.assertFalse(
            raw_game["replay_sha256_verified_against_expected"])
        self.assertIsNone(raw_game["replay_sha256_expected"])
        self.assertFalse(raw_game["source_sha256_verified"])
        self.assertTrue(raw_game["scores_verified"])
        self.assertEqual(
            verification["replay_sha256_verified_against_expected"], 32)
        self.assertEqual(verification["replay_sha256_computed"], 50)
        self.assertEqual(verification["source_sha256_verified"], 8)
        self.assertEqual(verification["scores_verified"], 50)
        for game in games:
            if game["dataset"] in ("cr010", "cr006_raw"):
                self.assertFalse(
                    game["replay_sha256_verified_against_expected"])
                self.assertIsNone(game["replay_sha256_expected"])

    def test_csv_has_50_rows_and_provenance_prefixed_columns(self):
        self.require_runs()
        csv_path = self.tmp / "run1" / "paired_events.csv"
        with csv_path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
            fields = reader.fieldnames
        self.assertEqual(len(rows), 50)
        self.assertTrue(fields)
        for field in fields:
            self.assertTrue(
                field.startswith(("observed__", "reconstructed__", "inferred__")),
                field)
        keys = [row["observed__record_key"] for row in rows]
        self.assertEqual(len(set(keys)), 50)
        self.assertEqual(keys[0], "cr007-p0-baseline")
        self.assertEqual(keys[-1], "raw-09")
        self.assertIn("observed__own_requested_train_ids", fields)
        self.assertIn("observed__opp_requested_train_ids", fields)
        self.assertNotIn("inferred__own_requested_train_ids", fields)
        self.assertNotIn("inferred__opp_requested_train_ids", fields)
        self.assertIn("observed__replay_sha256_computed", fields)
        self.assertIn(
            "observed__replay_sha256_verified_against_expected", fields)
        self.assertIn("observed__source_sha256_verified", fields)
        self.assertIn("observed__scores_verified", fields)
        verified_against_expected = 0
        for row in rows:
            expected_flag = row[
                "observed__replay_sha256_verified_against_expected"]
            if row["observed__dataset"] in ("cr007", "cr008"):
                self.assertEqual(expected_flag, "true")
                verified_against_expected += 1
            else:
                self.assertEqual(expected_flag, "false")
                self.assertEqual(row["observed__replay_sha256_expected"], "")
            if row["observed__dataset"] == "cr010":
                self.assertEqual(
                    row["observed__source_sha256_verified"], "true")
            else:
                self.assertEqual(
                    row["observed__source_sha256_verified"], "false")
            self.assertEqual(row["observed__scores_verified"], "true")
        self.assertEqual(verified_against_expected, 32)
        text = csv_path.read_text(encoding="utf-8")
        self.assertNotIn("/home/", text)
        self.assertNotIn("/Users/", text)


class ReconstructorSmokeTests(unittest.TestCase):
    def test_dependency_fingerprint_covers_transitive_headers_and_flags(self):
        fingerprint = P.reconstruct_dependency_fingerprint(HERE / "reconstruct.cpp")
        deps = {entry["path"]: entry["sha256"]
                for entry in fingerprint["dependencies"]}
        for expected_path in (
                "reconstruct.cpp",
                "../../../cr008/sim.hpp",
                "../../../../releases/42109365.cpp",
                "../../../cr007/candidate.cpp",
                "../../../cr008/candidate.cpp",
                "../../../cr010/candidate.cpp"):
            self.assertIn(expected_path, deps)
            self.assertEqual(len(deps[expected_path]), 64)
        self.assertEqual(fingerprint["flags"], list(P.RECONSTRUCT_FLAGS))
        changed_flags = P.reconstruct_dependency_fingerprint(
            HERE / "reconstruct.cpp",
            flags=("-std=c++17", "-O0"))
        self.assertNotEqual(fingerprint, changed_flags)

    def test_rebuilds_when_included_header_changes_despite_mtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "dummy.cpp"
            header = root / "dep.hpp"
            build_dir = root / "build"
            source.write_text(
                '#include "dep.hpp"\n'
                "#include <iostream>\n"
                'int main() { std::cout << VALUE << "\\n"; }\n',
                encoding="utf-8")
            header.write_text("#define VALUE 1\n", encoding="utf-8")
            binary = P.ensure_reconstruct_binary(source, build_dir)
            first = subprocess.check_output(
                [str(binary)], text=True).strip()
            self.assertEqual(first, "1")
            stamp = build_dir / "reconstruct.deps.json"
            self.assertTrue(stamp.is_file())
            stamp_before = stamp.read_text(encoding="utf-8")
            old_stat = header.stat()
            header.write_text("#define VALUE 2\n", encoding="utf-8")
            os.utime(header, ns=(old_stat.st_atime_ns, old_stat.st_mtime_ns))
            binary = P.ensure_reconstruct_binary(source, build_dir)
            second = subprocess.check_output(
                [str(binary)], text=True).strip()
            self.assertEqual(second, "2")
            self.assertNotEqual(stamp.read_text(encoding="utf-8"), stamp_before)

    def test_reconstructor_tiny_fixture_fields(self):
        binary = P.ensure_reconstruct_binary(HERE / "reconstruct.cpp", P.BUILD_DIR)
        # One WAIT/TRAIN turn on a valid map seed; profile must be deterministic.
        payload = ("101 0 1 0\nWAIT\nTRAIN\nWAIT\nTRAIN\n")
        out1 = subprocess.check_output(
            [str(binary)], input=payload, text=True)
        out2 = subprocess.check_output(
            [str(binary)], input=payload, text=True)
        self.assertEqual(out1, out2)
        row = json.loads(out1.strip())
        self.assertEqual(row["observer"], 0)
        self.assertEqual(row["sim_turns"], 1)
        self.assertIn("players", row)
        for key in ("policy_prefix", "policy_first_divergence",
                    "policy_mismatches", "sim_turns", "sites"):
            self.assertIn(key, row)
        for player in row["players"]:
            for key in ("gold", "income", "mines", "travel", "build",
                        "enemy_knights", "max_tower_hp"):
                self.assertIn(key, player)


if __name__ == "__main__":
    unittest.main()

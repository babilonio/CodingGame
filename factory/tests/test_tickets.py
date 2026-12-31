"""No live database, product data, subprocesses or network needed."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from factory import tickets
from factory.tests import support


def spec(key="A-001", priority=2):
    return dict(
        id=key, priority=priority, title="Compare moves", evidence="Game 1", criteria="Repeatable"
    )


class TicketTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "private" / "db"
        root = patch.object(tickets, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)
        self.queue = self.open()

    def open(self):
        return tickets.Queue(self.path, ["one", "two"])

    def test_seed_once_and_recover_active_owner(self):
        folder = self.root / "products" / "one"
        folder.mkdir(parents=True)
        (folder / "tickets.json").write_text(json.dumps([spec()]))
        self.open().start_next("Alex")
        (item,) = self.open().snapshot()
        self.assertEqual((item["owner"], item["state"]), ("Alex", "active"))
        self.assertEqual([e["action"] for e in item["events"]], ["start", "create"])

    def test_product_isolation_and_global_priority(self):
        for product, key, priority in [
            ("one", "A-1", 3),
            ("two", "B-1", 1),
            ("one", "A-3", 2),
            ("one", "A-2", 2),
        ]:
            self.queue.create(product, spec(key, priority), "Alex")
        self.assertEqual(self.queue.start_next("Alex"), "B-1")
        self.assertEqual(self.queue.start_next("Alex", "one"), "A-3")
        self.assertEqual(self.queue.start_next("Alex"), "A-2")
        self.assertEqual(len(self.queue.snapshot("two")), 1)
        with self.assertRaises(ValueError):
            self.queue.update("two", "A-1", "start", "Alex")
        with self.assertRaises(tickets.Conflict):
            self.queue.create("two", spec("A-1"), "Alex")

    def test_concurrent_claim_is_exclusive(self):
        self.queue.create("one", spec(), "Alex")

        def claim(name):
            try:
                return self.queue.start_next(name)
            except tickets.Conflict:
                return None

        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(claim, ["A", "B", "C", "D"]))
        self.assertCountEqual(outcomes, ["A-001", None, None, None])
        self.assertEqual(len(self.queue.snapshot()[0]["events"]), 2)

    def test_reject_stale_edits_and_skipped_review(self):
        key = self.queue.create("one", spec(), "Alex")
        before = self.queue.snapshot()[0]["version"]
        self.queue.update("one", key, "start", "Alex", version=before)
        with self.assertRaises(tickets.Conflict):
            self.queue.update("one", key, "note", "Chris", "stale", before)
        with self.assertRaises(tickets.Conflict):
            self.queue.update("one", key, "complete", "Alex", "skipped review")
        with self.assertRaises(ValueError):
            self.queue.update("one", key, "block", "Alex", " ")
        self.assertEqual(len(self.queue.snapshot()[0]["events"]), 2)

    def test_full_lifecycle_and_notes(self):
        key = self.queue.create("one", spec(), "Alex")
        actions = "start note block requeue start review revise review complete reopen".split()
        for action in actions:
            self.queue.update("one", key, action, "Alex", note="Reason for " + action)
        (item,) = self.open().snapshot()
        self.assertIsNone(item["owner"])
        self.assertEqual(item["state"], "queued")
        self.assertEqual([e["action"] for e in reversed(item["events"])], ["create", *actions])
        self.assertEqual(item["events"][1]["note"], "Reason for complete")

    def test_invalid_input_leaves_no_partial_record(self):
        for change in [
            dict(id="../escape"),
            dict(title=None),
            dict(priority=True),
            dict(replays=["host"]),
            dict(command="make"),
            dict(criteria="a" * 2001),
        ]:
            with self.assertRaises(ValueError):
                self.queue.create("one", dict(spec(), **change), "Alex")
        with self.assertRaises(ValueError):
            self.queue.create("one", spec(), "")
        self.assertEqual(self.queue.snapshot(), [])

    def test_published_events_restore_once_and_preserve_local_progress(self):
        for product, key in [("one", "A-1"), ("two", "B-1")]:
            folder = self.root / "products" / product
            (folder / "history").mkdir(parents=True)
            (folder / "tickets.json").write_text(json.dumps([spec(key)]))
            self.queue.create(product, spec(key), "tester")
        self.queue.update("one", "A-1", "start", "Alex")
        self.queue.update("two", "B-1", "note", "Chris", "evidence")
        self.queue.update("one", "A-1", "review", "Alex", "Ready")
        for item in self.queue.snapshot():
            archive = self.root / "products" / item["product"] / "history" / "tickets.json"
            archive.write_text(json.dumps({item["id"]: item["events"][::-1]}))
        self.path = self.root / "clone" / "db"
        clone = self.open()
        self.assertEqual(clone.snapshot(), self.queue.snapshot())
        clone.update("one", "A-1", "complete", "Chris", "Tested")
        self.assertEqual(self.open().snapshot(key="A-1")[0]["state"], "done")
        self.assertEqual(len(self.open().snapshot(key="A-1")[0]["events"]), 4)

    def test_published_events_remap_cross_product_seq_collision(self):
        for product, key in [("one", "A-1"), ("two", "B-1")]:
            folder = self.root / "products" / product
            (folder / "history").mkdir(parents=True)
            (folder / "tickets.json").write_text(json.dumps([spec(key)]))
            events = [
                {
                    "seq": 100,
                    "ticket": key,
                    "time": 1.0,
                    "action": "create",
                    "state": "queued",
                    "actor": "tester",
                    "owner": None,
                    "note": "",
                    "run": None,
                    "sha": None,
                },
                {
                    "seq": 101,
                    "ticket": key,
                    "time": 2.0,
                    "action": "start",
                    "state": "active",
                    "actor": "tester",
                    "owner": "tester",
                    "note": "",
                    "run": None,
                    "sha": None,
                },
            ]
            (folder / "history" / "tickets.json").write_text(json.dumps({key: events}))
        self.path = self.root / "colliding" / "db"
        queue = self.open()
        a_item = queue.snapshot(key="A-1")[0]
        b_item = queue.snapshot(key="B-1")[0]
        self.assertEqual(a_item["state"], "active")
        self.assertEqual(b_item["state"], "active")
        self.assertEqual([e["seq"] for e in a_item["events"]], [101, 100])
        self.assertEqual([e["seq"] for e in b_item["events"]], [103, 102])
        queue.update("two", "B-1", "review", "tester", "Ready")
        self.assertEqual(self.open().snapshot(key="B-1")[0]["state"], "review")

        bad = self.root / "products" / "one" / "history" / "tickets.json"
        for seqs in ([200, 200], [201, 200]):
            bad_events = [
                {
                    "seq": seqs[0],
                    "ticket": "A-1",
                    "time": 1.0,
                    "action": "create",
                    "state": "queued",
                    "actor": "tester",
                    "owner": None,
                    "note": "",
                    "run": None,
                    "sha": None,
                },
                {
                    "seq": seqs[1],
                    "ticket": "A-1",
                    "time": 2.0,
                    "action": "start",
                    "state": "active",
                    "actor": "tester",
                    "owner": "tester",
                    "note": "",
                    "run": None,
                    "sha": None,
                },
            ]
            bad.write_text(json.dumps({"A-1": bad_events}))
            self.path = self.root / f"bad-{seqs[0]}-{seqs[1]}" / "db"
            with self.assertRaises(ValueError):
                self.open()

    def test_cli_db_flag_before_and_after_subcommand(self):
        import subprocess

        db_path = self.root / "isolated" / "tickets.sqlite3"
        tfile = self.root / "new_ticket.json"
        tfile.write_text(json.dumps(spec("Z-1")))
        cli = support.cli(db_path, "tickets")
        subprocess.run(
            [*cli, "--product", "game_of_drones", "create", str(tfile)],
            check=True,
            capture_output=True,
            text=True,
        )
        out = subprocess.run(
            [*cli[:-2], "show", "Z-1", *cli[-2:], "--product", "game_of_drones"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertEqual(json.loads(out)["id"], "Z-1")
        self.assertTrue(db_path.is_file())
        self.assertEqual(self.queue.snapshot(key="Z-1"), [])


class CatalogTests(unittest.TestCase):
    def test_sync_conflicts_and_duplicate_seq_across_tickets(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tickets, "ROOT", Path(tmp)):
            root = Path(tmp)
            queue = tickets.Queue(root / "db", ["one"])
            path = root / "products" / "one" / "tickets.json"
            queue.create("one", spec("A-1"), "owner")
            self.assertFalse(path.exists())
            for key in ("A-1", "A-2", "A-2"):
                queue.create("one", spec(key), "owner", sync_catalog=True)
            with queue.transaction(False) as db:
                tickets.validate_catalog(db, "one", root)
            before = path.read_bytes()
            with self.assertRaises(tickets.Conflict):
                queue.create("one", spec("A-2", 3), "owner", sync_catalog=True)
            self.assertEqual(before, path.read_bytes())
            history = {i["id"]: i["events"] for i in queue.snapshot()}
            self.assertEqual(len(history["A-2"]), 1)
            history["A-2"][0]["seq"] = history["A-1"][0]["seq"]
            (path.parent / "history").mkdir()
            (path.parent / "history" / path.name).write_text(json.dumps(history))
            with self.assertRaisesRegex(ValueError, "duplicate"):
                tickets.Queue(root / "clone", ["one"])

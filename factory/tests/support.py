"""Private catalogs and ledgers for offline factory tests."""

from pathlib import Path
import sys
from unittest.mock import patch

from factory import job, meter, tickets


def isolated_store(root, product="code_royale", db_path=None):
    with patch.object(tickets, "ROOT", root):
        return job.JobStore(db_path or root / "tickets.sqlite3", [product])


def isolated_meter(root, name, unit, cap):
    return meter.LedgerCostMeter(name, unit=unit, cap=cap, db_path=root / "meters.sqlite3")


def cli(db_path, module="job"):
    """Run the actual parser with a private catalog, including in child processes."""
    root = Path(db_path).resolve().parent
    if root == tickets.DATABASE.parent or module not in ("job", "tickets"):
        raise ValueError("Expected a private database and job or tickets CLI")
    bootstrap = (
        "import sys; from pathlib import Path; from factory import tickets, job; "
        "from factory.tests.support import private_product; "
        "tickets.ROOT = Path(sys.argv.pop(1)); "
        "job.load_product = private_product; "
        f"{module}.main()"
    )
    return [sys.executable, "-B", "-c", bootstrap, str(root), "--db", str(db_path)]


def private_product(name, load=job.load_product):
    product = load(name)
    product.RUNS = tickets.ROOT / "runs" / name
    return product


class FakeProduct:
    ID = "demo-game"
    SOURCE = Path("bot.cpp")

    def __init__(self, runs_dir: Path):
        self.RUNS = runs_dir

    def summarize(self, log, target):
        seat = target["seat"]
        sc = log["scores"]
        d = sc[seat] - sc[1 - seat]
        return {
            "game_id": log["game_id"],
            "scores": sc,
            "turns": len(log["frames"]),
            "result": "won" if d > 0 else "lost" if d < 0 else "draw",
            "fault": False,
        }

    def analyze_battle(self, log, seat):
        sc = log["scores"]
        d = sc[seat] - sc[1 - seat]
        return {
            "game_id": log["game_id"],
            "result": "won" if d > 0 else "lost" if d < 0 else "draw",
            "seat": seat,
            "own_score": sc[seat],
            "enemy_score": sc[1 - seat],
            "turns": len(log["frames"]),
            "fault": 0,
        }


def frozen_job(root: Path, ticket_id="CR-950", lease_seconds=3600.0):
    db_path = root / "tickets.sqlite3"
    runs = root / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    store = isolated_store(root)
    q = store.queue
    q.create(
        "code_royale",
        {"id": ticket_id, "priority": 1, "title": "M8 test", "evidence": "ev", "criteria": "crit", "replays": []},
        "impl", sync_catalog=True,
    )
    job = store.start(ticket_id, "impl", lease_seconds=lease_seconds, budget={"max_seconds": 86400, "max_games": 60, "max_submits": 1, "max_attempts": 3})
    base_src = root / "baseline.cpp"
    base_src.write_text("int main(){return 0;}\n", encoding="utf-8")
    cand_src = root / "candidate.cpp"
    cand_src.write_text("int main(){return 1;}\n", encoding="utf-8")
    cand_bin = root / "candidate.bin"
    cand_bin.write_bytes(b"ELF")
    store.freeze_candidate(job["job_id"], "impl", cand_src, cand_bin)
    return db_path, runs, store, FakeProduct(runs), store.get(job["job_id"]), base_src, cand_src, cand_bin

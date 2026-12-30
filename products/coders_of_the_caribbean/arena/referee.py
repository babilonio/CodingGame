"""Drive the pinned upstream Java referee without vendoring its source."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from factory.runner import digest
from ..adapter import RUNS, CANDIDATE

PIN = "0478489c0a3a18163b87a773d53902847bd98a81"
SHA = "00b026355d40f461ba436e62cb730d906000cd17884f7e8072e2e4d9ecd41567"
BRIDGE = Path(__file__).with_name("Bridge.java")


def source():
    repo = RUNS / "referee"
    rev = subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()
    raw = (repo / "Referee.java").read_bytes()
    if rev != PIN or digest(raw) != SHA:
        raise ValueError("Wrong upstream referee revision or file digest")
    imports, body = raw.decode().split("class Referee extends MultiReferee")
    return imports + BRIDGE.read_text() + "\nclass Referee extends MultiReferee" + body.replace("@Override", "")


@contextmanager
def referee():
    CANDIDATE.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=CANDIDATE.parent) as tmp:
        path = Path(tmp) / "Bridge.java"
        path.write_text(source())
        with subprocess.Popen(["java", "-Xmx384m", path], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, bufsize=1) as proc:
            try:
                yield proc
            except BaseException:
                proc.kill()
                raise
            proc.stdin.close()
            if proc.wait(timeout=10):
                raise RuntimeError("Java referee failed")


def play(proc, options, orders):
    """Call orders(seat, turn index, request) for each side, in order."""
    print("|".join(options.splitlines()), file=proc.stdin)
    for frame in range(401):
        line = proc.stdout.readline().rstrip("\n")
        if not line:
            raise RuntimeError("Unexpected referee EOF")
        if line.startswith("END "):
            turns, left, right = map(int, line.split()[1:])
            if frame != 2 * turns or not turns:
                raise ValueError("Incomplete turn")
            return turns, [left, right]
        request = line.replace("|", "\n") + "\n"
        actions = orders(frame % 2, frame // 2, request)
        if actions is None:
            print("#TIMEOUT", file=proc.stdin)
            continue
        if len(actions) != int(request.splitlines()[0]):
            raise ValueError(f"Arity mismatch at frame {frame + 1}")
        # Only the order affects play. Remove optional player messages.
        commands = []
        for action in actions:
            parts = action.split()
            commands.append(" ".join(parts[:3 if parts[0].upper() in ("FIRE", "MOVE") else 1]))
        print("|".join(commands), file=proc.stdin)
    raise ValueError("Missing terminal score")


def replay(proc, log, *, inspect=None):
    def recorded(seat, index, request):
        frame = log["frames"][2 * index + seat + 1]
        if inspect is not None:
            inspect(seat, index, request, frame)
        if frame["agent"] != seat or "error" in frame:
            raise ValueError("Missing or faulted frame")
        if "Timeout:" in frame.get("referee", ""):
            return None
        return frame["stdout"].splitlines()

    turns, scores = play(proc, log["game_options"], recorded)
    if scores != log["scores"] or 2 * turns + 1 != len(log["frames"]):
        raise ValueError(f"Replay {log['game_id']} differs at {turns} turns: {scores} vs {log['scores']}")
    return turns


if __name__ == "__main__":
    import sys
    if not sys.argv[1:]:
        raise SystemExit("Pass private game JSON files")
    with referee() as engine:
        for name in sys.argv[1:]:
            data = json.loads(Path(name).read_text())
            print("PASS", replay(engine, data.get("log", data)), "turns")

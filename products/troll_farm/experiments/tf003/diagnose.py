from validate import load, commands
from pathlib import Path
import subprocess
import sys

for game in load(Path(sys.argv[1])):
    side, = [a["index"] for a in game["agents"] if a.get("me")]
    for policy in sys.argv[3:]:
        data = str(side) + " " + commands(game)
        print(game["game_id"], policy, subprocess.check_output(
            [sys.argv[2], policy], text=True, input=data).strip())

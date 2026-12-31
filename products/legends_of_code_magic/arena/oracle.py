"""Verify every draft/battle observation and outcome against the upstream Java engine."""
import json
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

from factory.runner import digest
from .panel import BUILD, RUNS, HERE, cmd, bindings, verify_splits
from .session import play
from .referee import Game

REVISION = "1aacfeafcf183b9e3bd79b037391e990b9a49749"


def compare():
    ref = RUNS/"ref"
    if subprocess.check_output(["git", "-C", ref, "rev-parse", "HEAD"], text=True).strip() != REVISION:
        raise ValueError("Unexpected upstream revision")
    subprocess.run(["git", "-C", ref, "diff", "--exit-code", "HEAD", "--", "src/main"], check=True)
    root = ref/"src/main"
    engine = root/"java/com/codingame/game/engine"
    inputs, expected = [], []
    seeds, _ = verify_splits()
    cases = seeds["calibration"][:24] + seeds["development-01"][::8]
    for i, seed in enumerate(cases):
        if i < 2:
            game = Game(seed)
            trace = []
            while game.winner is None:
                line = "PASS" if i == 0 or game.ply < 0 else "USE 1 -1;SUMMON 99"
                trace.append((game.frame(), line))
                game.step(line)
            result = dict(trace=trace, winner=game.winner, warnings=game.warnings)
        else:
            foe = ("racer", "trader", "planner")[i % 3]
            role = "baseline" if i < 24 else "candidate"
            result = play(seed, [cmd(role), cmd(foe)][::1-2*(i%2)], record=True)
            if any(result["faults"]):
                raise ValueError("Fault in oracle input")
        inputs.append(str(seed))
        for frame, action in result["trace"]:
            expected.extend(frame.splitlines())
            inputs.append(action)
        expected.append("END {} {} {}".format(result["winner"], *result["warnings"]))
    with TemporaryDirectory(dir=BUILD) as directory:
        work = Path(directory)
        player, manager = work/"Player.java", work/"MultiplayerGameManager.java"
        player.write_text("package com.codingame.game; public class Player {}")
        manager.write_text("""package com.codingame.gameengine.core;
            public abstract class MultiplayerGameManager<T> {
                public abstract Long getSeed();
                public abstract java.util.Properties getGameParameters();
            }""")
        sources = [p for p in engine.glob("*.java") if p.name != "EngineReferee.java"]
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-d", work,
                        *sources, player, manager, HERE/"arena/Oracle.java"], check=True)
        output = subprocess.check_output(["java", "-cp", f"{work}:{root}/resources", "Oracle"],
                                         input="\n".join(inputs)+"\n", text=True)
    for i, (actual, wanted) in enumerate(zip(output.splitlines(), expected, strict=True)):
        if actual != wanted:
            raise ValueError(f"Mismatch at line {i}: {actual!r} != {wanted!r}")
    return dict(verdict="PASS", games=len(cases), lines=len(expected), revision=REVISION,
                frames_sha256=digest(output.encode()), inputs=bindings())


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))

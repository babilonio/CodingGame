"""Run upstream Java rules offline, omitting only the viewer and engine I/O."""

import subprocess

from .fixtures import BUILD, HERE, UPSTREAM, logs

PIN = "6b9b7c8b21e8c9c4ff5af53f12999a648b4c6253"


def build():
    root = UPSTREAM.parents[1]
    repo = BUILD / "upstream"
    if (
        subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo, text=True
        ).strip()
        != PIN
    ):
        raise ValueError("Unexpected public referee revision")
    subprocess.run(
        ["git", "diff", "--exit-code", "HEAD", "--", "codeOfKutulu/src/main/java"],
        cwd=repo,
        check=True,
    )
    package = root / "com/codingame/game"
    source = (package / "Referee.java").read_text()

    def section(start, end):
        return source[source.index(start) : source.index(end, source.index(start))]

    methods = "".join(
        [
            section("private static final String KILL", "private ViewController"),
            section("private void pickMaze", "private Long getSeed"),
            section("void killPlayer", "private void sendInput"),
            section("void updateGame()", "@Override"),
            source[source.index("public static boolean isKutuluComing") :].rsplit(
                "}", 1
            )[0],
        ]
    ).replace("view.createMinionView(minion);", "")
    shim = BUILD / "Referee.java"
    shim.write_text((HERE / "Oracle.java").read_text().replace("// METHODS", methods))
    imports, body = shim.read_text().split("class Player {")
    player, referee = body.split("public class Referee {")
    (BUILD / "Player.java").write_text(imports + "public class Player {" + player)
    shim.write_text(imports + "public class Referee {" + referee)
    sources = [
        shim,
        BUILD / "Player.java",
        package / "PlayerAction.java",
        package / "League.java",
    ]
    base = UPSTREAM.parent
    for sub in ("models", "mazes", "pathfinder"):
        sources.extend((base / sub).rglob("*.java"))
    sources.extend(base.glob("*.java"))
    # Upstream references an unpublished, unused maze outside both pools.
    sources.remove(UPSTREAM / "MazeFactory.java")
    factory = BUILD / "MazeFactory.java"
    factory.write_text(
        "\n".join(
            line
            for line in (UPSTREAM / "MazeFactory.java").read_text().splitlines()
            if "BigPacMan" not in line
        )
    )
    sources.append(factory)
    subprocess.run(
        [
            "java",
            "-m",
            "jdk.compiler/com.sun.tools.javac.Main",
            "-d",
            BUILD / "classes",
            *sources,
        ],
        check=True,
    )


def rounds(log):
    turns = []
    for frame in log["frames"][1:]:
        if not turns or turns[-1][-1]["agent"] >= frame["agent"]:
            turns.append([])
        turns[-1].append(frame)
    return turns


def oracle():
    build()
    payload = []
    for seed, league, _, log in logs():
        turns = rounds(log)
        payload.append(f"{seed} {3 if league == 'Wood 1' else 4} {len(turns)}")
        payload.extend(f.get("stdout", "DQ") for turn in turns for f in turn)
    return subprocess.check_output(
        ["java", "-Xmx512m", "-cp", BUILD / "classes", "com.codingame.game.Referee"],
        input="\n".join(payload) + "\n",
        text=True,
    ).splitlines()

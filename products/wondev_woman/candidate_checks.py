"""Legality, latency and self-play checks for the declared Wondev Woman candidate."""
from pathlib import Path

from factory import arena
from factory.runner import digest

from .arena.greedy import choose
from .arena.referee import Game
from .arena.session import play
from .contracts import check_action


def _sessions(seeds=range(8), league="gold"):
    for seed in seeds:
        game = Game(seed, league)
        requests = []
        first = True
        while not game.done and len(requests) < 40:
            seat = game.to_move
            if seat == 0:
                requests.append(game.request(0, first=first))
                first = False
            grid, coords, legal = game.parse_view(seat)
            action = choose(grid, coords[:game.units_per_player], legal)
            game.apply(seat, action)
        if len(requests) >= 2:
            yield requests


def check_release_candidate(source, binary):
    source = Path(source)
    binary = Path(binary)
    geometry_holder = {}

    def validate(lines, request):
        text = request if isinstance(request, str) else request.decode()
        rows = text.splitlines()
        if rows and rows[0].isdigit() and len(rows[0]) < 3 and len(rows) > 2 and rows[1].isdigit():
            geometry_holder["g"] = f"{rows[0]}\n{rows[1]}\n"
            turn = text[len(geometry_holder["g"]):]
        else:
            turn = text
        return check_action(lines, turn, geometry_holder["g"]) is not False

    latency = arena.measure_protocol_latency(
        binary, _sessions(), lines=1, validate=validate, first_ms=1000, turn_ms=50)
    if not (latency["turn0_max_ms"] < 1000 and latency["turn_max_ms"] < 50):
        raise RuntimeError(
            f"candidate latency exceeded budgets: first {latency['turn0_max_ms']} ms, "
            f"later {latency['turn_max_ms']} ms"
        )
    print(
        f"PASS candidate latency: turn0 max {latency['turn0_max_ms']:.1f} ms, "
        f"later max {latency['turn_max_ms']:.1f} ms, sha256 {digest(source.read_bytes())}"
    )

    wins = losses = draws = faults = 0
    later = []
    for seed in range(4):
        for seat in (0, 1):
            cmds = [str(binary), None] if seat == 0 else [None, str(binary)]
            result = play(seed, cmds, league="gold")
            faults += sum(result["faults"])
            mine, other = result["scores"][seat], result["scores"][1 - seat]
            wins += mine > other
            losses += mine < other
            draws += mine == other
            later.extend(result["times"][seat][1:])
            if result["times"][seat] and result["times"][seat][0] >= 1000:
                raise RuntimeError("candidate first-turn self-play deadline exceeded")
    if faults:
        raise RuntimeError(f"candidate self-play recorded {faults} faults")
    if later and max(later) >= 50:
        raise RuntimeError(f"candidate later-turn self-play max {max(later):.1f} ms")
    if wins <= losses:
        raise RuntimeError(f"candidate self-play did not beat greedy: {wins}W {losses}L {draws}D")
    print(f"PASS candidate self-play vs greedy: {wins}W {losses}L {draws}D faults={faults}")

    wood = play(3, [str(binary), None], league="wood")
    if wood["faults"] != [0, 0]:
        raise RuntimeError(f"candidate wood protocol faults: {wood['faults']}")
    times = wood["times"][0]
    if times and times[0] >= 1000:
        raise RuntimeError("candidate wood first-turn deadline exceeded")
    if len(times) > 1 and max(times[1:]) >= 50:
        raise RuntimeError(f"candidate wood later-turn max {max(times[1:]):.1f} ms")
    print("PASS candidate wood legality")

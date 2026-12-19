"""Code Royale order preconditions and protected strategy decisions."""
from .scenarios import EMPTY, READY, examples, turn


TRAINING_COST = {0: 80, 1: 100, 2: 140}  # Knight, archer, giant


def validate_turn(sites, gold, action, train):
    """Check parsed orders against the seven-field site rows before the turn.

    Call adapter.responses first for syntax. BUILD can move toward a distant site,
    so only its target ID is checked. Training precedes movement and construction.
    """
    state = {row[0]: row for row in sites}
    if action.startswith("BUILD "):
        target = int(action.split()[1])
        if target not in state:
            raise ValueError(f"BUILD unknown site {target}")

    selected = set()
    cost = 0
    for site_id in map(int, train.split()[1:]):
        if site_id in selected:
            raise ValueError(f"TRAIN duplicate site {site_id}")
        selected.add(site_id)
        if site_id not in state:
            raise ValueError(f"TRAIN unknown site {site_id}")
        _, _, _, kind, owner, cooldown, subtype = state[site_id]
        if kind != 2 or owner != 0:
            raise ValueError(f"TRAIN site {site_id} must be a friendly barracks")
        if cooldown != 0:
            raise ValueError(f"TRAIN site {site_id} is busy")
        if subtype not in TRAINING_COST:
            raise ValueError(f"TRAIN site {site_id} has unknown troop type {subtype}")
        cost += TRAINING_COST[subtype]
    if cost > gold:
        raise ValueError(f"TRAIN costs {cost} gold, only {gold} available")


def strategy_cases():
    """Keep strategy expectations independent of the historical port outputs."""
    inputs = {name: data for name, data, _ in examples()}
    # An unpinned decision must still be legal and deterministic.
    yield "under-attack", inputs["under-attack"], None
    for label, action, train in [
        ("opening", "BUILD 7 BARRACKS-KNIGHT", "TRAIN"),
        ("safe", "BUILD 1 BARRACKS-KNIGHT", "TRAIN"),
        ("danger-419", "BUILD 1 TOWER", "TRAIN 0"),
        ("danger-420", "BUILD 1 MINE", "TRAIN 0"),
        ("mine-upgrade", "BUILD 0 MINE", "TRAIN"),
        ("mine-full", "WAIT", "TRAIN"),
        ("mine-depleted", "WAIT", "TRAIN"),
        ("gold-0", "WAIT", "TRAIN"),
        ("gold-79", "WAIT", "TRAIN"),
        ("gold-80", "WAIT", "TRAIN 1"),
        ("gold-159", "WAIT", "TRAIN 1"),
        ("gold-160", "WAIT", "TRAIN 1 0"),
        ("gold-500", "WAIT", "TRAIN 1 0"),
    ]:
        yield label, inputs[label], (action, train)

    # Rotate the danger fixtures to the other seat at the Bronze HP minimum.
    geometry = "2\n0 1820 800 70\n1 1220 700 70\n"
    queens = [(1820, 700, 0, -1, 25), (200, 200, 1, -1, 25)]
    for distance, kind in [(419, "TOWER"), (420, "MINE"), (421, "MINE")]:
        units = [*queens, (1820 - distance, 700, 1, 0, 25)]
        data = geometry + turn([(1, *EMPTY), (0, *READY)], units, gold=80, touched=0)
        yield f"low-hp-{distance}", data, (f"BUILD 1 {kind}", "TRAIN 0")


def training_sequence():
    """A mine supplies one gold, then the ready barracks starts training."""
    geometry = "2\n0 100 200 70\n1 700 300 70\n"
    queens = [(100, 300, 0, -1, 25), (1720, 800, 1, -1, 25)]
    turns = []
    for gold, remaining in [(79, 80), (80, 79), (1, 78)]:
        cooldown = 4 if gold == 1 else 0
        sites = [(0, 100, 3, 2, 0, cooldown, 0), (1, remaining, 1, 0, 0, 1, -1)]
        turns.append(turn(sites, queens, gold=gold, touched=0))
    return geometry, turns, [("WAIT", "TRAIN"), ("WAIT", "TRAIN 0"), ("WAIT", "TRAIN")]

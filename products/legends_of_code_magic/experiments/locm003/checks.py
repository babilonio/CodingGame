"""Factory checks and a strict protocol stress benchmark in private storage."""
from factory import arena, checks
from ... import adapter
from .splits import EXP, WORK, save, sha


def run():
    source = EXP/"candidate.cpp"
    for label, count, build, binary in (
            ("strategy",5000,arena.build_strict,WORK/"candidate"),
            ("sanitizer",1000,arena.build_sanitized,WORK/"sanitized")):
        build(source,binary)
        report = checks.check(adapter,binary,"strategy",count,42,WORK)
        save(WORK/f"{label}.json",dict(source=sha(source),report=report))
    # Worst-case crowded boards are uncommon in complete games.
    scenarios = [turns for _,turns in adapter.batches(5000,42)]
    result = arena.measure_protocol_latency(
        WORK/"candidate",scenarios,lines=1,turn_ms=75,
        validate=lambda lines,turn: adapter.check_action(lines,turn,""))
    print(result)
    save(WORK/"stress.json",dict(source=sha(source),binary=sha(WORK/"candidate"),**result))


if __name__ == "__main__":
    run()

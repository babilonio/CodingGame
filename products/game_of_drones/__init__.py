"""Install ordered multiplayer identity checks alongside the frozen Wood adapter."""

from factory import replay

from . import adapter

_legacy_identity = adapter.verify_identity


def verify_identity(log, original):
    # The GOD-001 rebind pins adapter.py. Keep legacy fixtures (including
    # scalar opponent membership in multiplayer) on that exact code path.
    if not isinstance(original, dict) or "opponents" not in original:
        return _legacy_identity(log, original)
    if (
        not isinstance(log, dict)
        or not isinstance(log.get("agents"), list)
        or not (2 <= len(log["agents"]) <= 4 and "seat" in original and "options" in original)
    ):
        raise ValueError("Invalid multiplayer replay")
    replay.verify_identity(log, original)


# Both job.run_plan and audit_job import the same module. Its summarize()
# looks up verify_identity at call time, including on the baseline side.
adapter.verify_identity = verify_identity

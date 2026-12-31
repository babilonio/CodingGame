"""Role-isolated worker dispatcher with enforceable cost metering and attestation (M5)."""

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import secrets
import time
from typing import Any

from factory import meter as meter_mod
from factory.runner import digest

_SENSITIVE_ENV_RE = re.compile(r"(TOKEN|SECRET|KEY|AUTH|CREDENTIAL|CODINGAME)", re.IGNORECASE)

ROLE_PROFILES = {
    "investigator": {
        "read_only": True,
        "allow_credentials": False,
        "allow_holdouts": False,
        "allow_release": False,
        "requires_isolated_workspace": False,
    },
    "implementer": {
        "read_only": False,
        "allow_credentials": False,
        "allow_holdouts": False,
        "allow_release": False,
        "requires_isolated_workspace": True,
    },
    "reviewer": {
        "read_only": True,
        "allow_credentials": False,
        "allow_holdouts": True,
        "allow_release": False,
        "requires_isolated_workspace": False,
    },
    "release_operator": {
        "read_only": True,
        "allow_credentials": True,
        "allow_holdouts": False,
        "allow_release": True,
        "requires_isolated_workspace": False,
    },
}


class DispatchError(ValueError):
    """Invalid dispatch request or worker result."""


class IsolationViolation(DispatchError):
    """Requested worker violated role filesystem, credential, holdout or independence boundaries."""


@dataclass(frozen=True)
class WorkerSpec:
    role: str
    worker_id: str
    provider: str
    workspace: Path
    estimated_cost: int = 1
    env: dict[str, str] = field(default_factory=dict)
    holdout_paths: tuple[Path, ...] = ()
    credential_paths: tuple[Path, ...] = ()


@dataclass(frozen=True)
class Attestation:
    dispatch_id: str
    role: str
    worker_id: str
    provider: str
    workspace: str
    cost_units: int
    meter_id: str | None
    timestamp: float
    attestation_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "dispatch_id": self.dispatch_id,
            "role": self.role,
            "worker_id": self.worker_id,
            "provider": self.provider,
            "workspace": self.workspace,
            "cost_units": self.cost_units,
            "meter_id": self.meter_id,
            "timestamp": self.timestamp,
            "attestation_sha256": self.attestation_sha256,
        }


def _is_within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _make_attestation(
    dispatch_id: str,
    spec: WorkerSpec,
    workspace: Path,
    cost_units: int,
    meter_id: str | None,
    ts: float,
) -> Attestation:
    core = {
        "dispatch_id": dispatch_id,
        "role": spec.role,
        "worker_id": spec.worker_id,
        "provider": spec.provider,
        "workspace": str(workspace),
        "cost_units": cost_units,
        "meter_id": meter_id,
        "timestamp": ts,
    }
    sha = digest(json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return Attestation(**core, attestation_sha256=sha)


class WorkerDispatcher:
    """Enforces role isolation, cost metering and dispatcher-stamped actor attestation."""

    def __init__(self, *, repo_root: Path | None = None, credential_roots=None, holdout_roots=()):
        self.repo_root = Path(repo_root).resolve() if repo_root is not None else None
        default_creds = (Path.home() / ".config" / "codingame",)
        self.credential_roots = tuple(
            Path(p).resolve() for p in (default_creds if credential_roots is None else credential_roots)
        )
        self.holdout_roots = tuple(Path(p).resolve() for p in holdout_roots)

    def _validate_isolation(self, spec: WorkerSpec) -> tuple[dict[str, Any], Path, dict[str, str]]:
        if spec.role not in ROLE_PROFILES:
            raise DispatchError(f"Unknown worker role: {spec.role!r}")
        if not isinstance(spec.worker_id, str) or not spec.worker_id.strip():
            raise DispatchError("worker_id must be a non-empty string")
        if not isinstance(spec.provider, str) or not spec.provider.strip():
            raise DispatchError("provider must be a non-empty string")
        if type(spec.estimated_cost) is not int or spec.estimated_cost <= 0:
            raise DispatchError("estimated_cost must be a positive integer")
        profile = ROLE_PROFILES[spec.role]
        ws = Path(spec.workspace).resolve()

        if not profile["allow_credentials"]:
            if spec.credential_paths:
                raise IsolationViolation(
                    f"Role {spec.role!r} is forbidden from receiving credential paths"
                )
            if any(_is_within(ws, root) for root in self.credential_roots):
                raise IsolationViolation(
                    f"Role {spec.role!r} workspace cannot lie inside credential root"
                )
            bad_keys = sorted(k for k in spec.env if _SENSITIVE_ENV_RE.search(k))
            if bad_keys:
                raise IsolationViolation(
                    f"Role {spec.role!r} cannot receive sensitive env vars: {bad_keys}"
                )

        if not profile["allow_holdouts"]:
            if spec.holdout_paths:
                raise IsolationViolation(
                    f"Role {spec.role!r} is forbidden from receiving holdout paths"
                )
            if any(_is_within(ws, root) for root in self.holdout_roots):
                raise IsolationViolation(
                    f"Role {spec.role!r} workspace cannot lie inside holdout root"
                )

        if profile["requires_isolated_workspace"] and self.repo_root is not None:
            if ws == self.repo_root:
                raise IsolationViolation(
                    "implementer must run in an isolated workspace, not the primary repo root"
                )
            if _is_within(ws, self.repo_root / "runs"):
                raise IsolationViolation(
                    "implementer workspace cannot reside inside primary runs/ directory"
                )

        if profile["allow_credentials"]:
            clean_env = dict(os.environ)
        else:
            clean_env = {k: v for k, v in os.environ.items() if not _SENSITIVE_ENV_RE.search(k)}
        clean_env.update(spec.env)
        return profile, ws, clean_env

    def dispatch(
        self,
        spec: WorkerSpec,
        runner,
        *,
        payload: Any = None,
        meter: meter_mod.CostMeter | None = None,
        require_meter: bool = False,
    ) -> dict[str, Any]:
        """Run a role-isolated worker, committing cost and stamping verified identity."""
        profile, ws, clean_env = self._validate_isolation(spec)
        if require_meter and (meter is None or not meter.is_enforceable()):
            raise meter_mod.MeterExhausted("Enforceable cost meter required for dispatch")
        res_id = None
        if meter is not None:
            res_id = meter.reserve(spec.estimated_cost, label=f"{spec.role}:{spec.worker_id}")
        dispatch_id = f"disp-{time.time_ns()}-{secrets.token_hex(4)}"
        context = {
            "dispatch_id": dispatch_id,
            "role": spec.role,
            "worker_id": spec.worker_id,
            "provider": spec.provider,
            "workspace": ws,
            "read_only": profile["read_only"],
            "allow_release": profile["allow_release"],
            "env": clean_env,
            "holdout_paths": tuple(Path(p).resolve() for p in spec.holdout_paths),
            "credential_paths": tuple(Path(p).resolve() for p in spec.credential_paths),
            "payload": payload,
        }
        try:
            out = runner(context)
        except BaseException:
            if meter is not None and res_id is not None:
                meter.release(res_id)
            raise
        actual_cost = spec.estimated_cost
        if isinstance(out, dict) and "cost_units" in out:
            raw_cost = out["cost_units"]
            if type(raw_cost) is not int or raw_cost < 0:
                if meter is not None and res_id is not None:
                    meter.release(res_id)
                raise DispatchError("Worker cost_units must be a non-negative integer")
            actual_cost = raw_cost
        if meter is not None and res_id is not None:
            meter.commit(res_id, actual_cost)
        att = _make_attestation(
            dispatch_id,
            spec,
            ws,
            actual_cost,
            meter.meter_id if meter is not None else None,
            time.time(),
        )
        return {
            "dispatch_id": dispatch_id,
            "result": out,
            "attestation": att.to_dict(),
        }

    def dispatch_review(
        self,
        job_store,
        job_id: str,
        spec: WorkerSpec,
        runner,
        *,
        meter: meter_mod.CostMeter | None = None,
        require_meter: bool = False,
    ) -> dict[str, Any]:
        """Dispatch an independent reviewer and stamp dispatcher-verified identity onto the job."""
        if spec.role != "reviewer":
            raise IsolationViolation("dispatch_review requires role='reviewer'")
        job = job_store.get(job_id)
        if spec.worker_id in job_store._implementers(job):
            raise IsolationViolation(
                f"Reviewer {spec.worker_id!r} cannot review work implemented by the same identity"
            )
        snapshot = job_store.review_snapshot(job)
        dispatched = self.dispatch(
            spec, runner, payload={"job": job}, meter=meter, require_meter=require_meter
        )
        result = dispatched["result"]
        if not isinstance(result, dict):
            raise DispatchError("Reviewer runner must return a dict containing verdict and note")
        verdict = result.get("verdict")
        note = result.get("note")
        # Always stamp spec.worker_id from dispatcher attestation, never worker-supplied strings.
        updated_job = job_store.record_review(
            job_id,
            spec.worker_id,
            verdict,
            note,
            attestation=dispatched["attestation"],
            expected_snapshot=snapshot,
        )
        return {
            "dispatch_id": dispatched["dispatch_id"],
            "attestation": dispatched["attestation"],
            "job": updated_job,
        }

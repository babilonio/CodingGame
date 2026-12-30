"""Domain-agnostic external environment connector protocol and CodinGame adapter (M4)."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Protocol, runtime_checkable
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from factory import replay
from factory.runner import digest


def submit_request(path: str, payload: dict[str, Any] | None = None) -> Any:
    """Authenticated CodinGame request preferring a dedicated submit-token for releases."""
    base = Path.home() / ".config/codingame/token"
    submit_tok = base.with_name("submit-token")
    token_file = submit_tok if submit_tok.is_file() else base
    if not token_file.is_file():
        raise RuntimeError(
            "CodinGame credential is missing at ~/.config/codingame/submit-token or token"
        )
    headers = {
        "Authorization": "Bearer " + token_file.read_text(encoding="utf-8").strip(),
        "Content-Type": "application/json",
    }
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = Request(replay.API + path, data=body, headers=headers)
    try:
        with build_opener(replay.NoRedirect()).open(req, timeout=45) as response:
            return json.load(response)
    except HTTPError as exc:
        wait = exc.headers.get("Retry-After")
        message = f"HTTP {exc.code}"
        if wait:
            message += f". Wait at least {wait} seconds before retrying"
        try:
            message += " " + json.load(exc).get("hint", "")
        except (ValueError, AttributeError):
            pass
        raise RuntimeError(message) from exc


@runtime_checkable
class EnvironmentConnector(Protocol):
    """Protocol implemented by external environment backends (e.g. CodinGame, Git/CI)."""

    def whoami(self) -> dict[str, Any]: ...

    def get_env(self, product_id: str) -> dict[str, Any]: ...

    def get_progress(self, product_id: str) -> dict[str, Any]: ...

    def get_limits(self, product_id: str) -> dict[str, Any]: ...

    def list_targets(self, product_id: str) -> list[dict[str, Any]]: ...

    def run_eval(self, product_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...

    def poll_eval(self, eval_id: int | str) -> dict[str, Any]: ...

    def list_releases(self, product_id: str) -> list[dict[str, Any]]: ...

    def submit_artifact(self, product_id: str, artifact: dict[str, Any]) -> dict[str, Any]: ...

    def readback_artifact(self, product_id: str, release_id: int | str) -> dict[str, Any]: ...

    def list_outcomes(
        self,
        product_id: str,
        cursor: int | str | None = None,
        *,
        limit: int = 100,
        submission_id: int | None = None,
    ) -> dict[str, Any]: ...

    def fetch_outcome(self, outcome_id: int | str) -> dict[str, Any]: ...


class CodinGameConnector:
    """EnvironmentConnector implementation backed by the official CodinGame v1 API."""

    def __init__(self, *, request_fn=None, submit_fn=None):
        self._request = request_fn or replay.request
        self._submit = submit_fn or request_fn or submit_request

    def whoami(self) -> dict[str, Any]:
        me = self._submit("/me")
        if not isinstance(me, dict):
            raise RuntimeError("Malformed /me response")
        return me

    def get_env(self, product_id: str) -> dict[str, Any]:
        puzzle = self._request(f"/puzzles/{product_id}")
        league = puzzle["league"]
        statement = puzzle["statement"]
        env_fp = f"{league}:{digest(statement.encode('utf-8'))}"
        return {
            "env_fingerprint": env_fp,
            "tier": league,
            "statement": statement,
            "limits": puzzle.get("limits"),
            "raw": puzzle,
        }

    def get_progress(self, product_id: str) -> dict[str, Any]:
        progress = self._request(f"/puzzles/{product_id}/progress")
        boss = progress.get("league_boss")
        return {
            "release_id": progress.get("submission_id"),
            "tier": progress.get("league"),
            "in_progress": progress.get("in_progress"),
            "percentage": progress.get("percentage"),
            "score": progress.get("score"),
            "rank": progress.get("rank"),
            "total": progress.get("total"),
            "tier_rank": progress.get("league_rank"),
            "tier_total": progress.get("league_total"),
            "boss_score": boss.get("score") if isinstance(boss, dict) else None,
            "limits": progress.get("limits"),
            "raw": progress,
        }

    def get_limits(self, product_id: str) -> dict[str, Any]:
        return self._request(f"/limits?puzzle={product_id}")

    def list_targets(self, product_id: str) -> list[dict[str, Any]]:
        resp = self._request(f"/puzzles/{product_id}/opponents")
        if isinstance(resp, list):
            return resp
        if isinstance(resp, dict) and isinstance(resp.get("opponents"), list):
            return resp["opponents"]
        return []

    def run_eval(self, product_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return replay.test_game(SimpleNamespace(ID=product_id), payload, send=self._request)

    def poll_eval(self, eval_id: int | str) -> dict[str, Any]:
        return self._request(f"/test-games/{int(eval_id)}")

    def list_releases(self, product_id: str) -> list[dict[str, Any]]:
        resp = self._submit(f"/puzzles/{product_id}/submissions")
        if isinstance(resp, list):
            return resp
        if isinstance(resp, dict) and isinstance(resp.get("submissions"), list):
            return resp["submissions"]
        return []

    def submit_artifact(self, product_id: str, artifact: dict[str, Any]) -> dict[str, Any]:
        posted = self._submit(f"/puzzles/{product_id}/submissions", artifact)
        return {"release_id": int(posted["submission_id"]), "raw": posted}

    def readback_artifact(self, product_id: str, release_id: int | str) -> dict[str, Any]:
        rid = int(release_id)
        readback = self._submit(f"/puzzles/{product_id}/submissions/{rid}")
        code = readback["code"]
        return {
            "release_id": rid,
            "code": code,
            "sha256": digest(code.encode("utf-8")),
            "raw": readback,
        }

    def list_outcomes(
        self,
        product_id: str,
        cursor: int | str | None = None,
        *,
        limit: int = 100,
        submission_id: int | None = None,
    ) -> dict[str, Any]:
        sub_q = f"&submission={int(submission_id)}" if submission_id is not None else ""
        before_q = f"&before={int(cursor)}" if cursor is not None else ""
        return self._request(f"/puzzles/{product_id}/battles?limit={int(limit)}{sub_q}{before_q}")

    def fetch_outcome(self, outcome_id: int | str) -> dict[str, Any]:
        return self._request(f"/games/{int(outcome_id)}?format=json")


def make_connector(kind: str = "codingame", **kwargs) -> EnvironmentConnector:
    """Construct a concrete EnvironmentConnector by backend identifier."""
    if kind == "codingame":
        return CodinGameConnector(**kwargs)
    raise ValueError(f"Unknown connector kind: {kind!r}")

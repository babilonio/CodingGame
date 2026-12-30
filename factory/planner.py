"""Domain-agnostic evidence-to-ticket synthesizer and lesson store (M6, Phases 4.2 & 5.1)."""

import json
from pathlib import Path
import re
from typing import Any

from factory import tickets

VALID_FINDING_KINDS = frozenset({"bootstrap", "improvement", "migration", "remediation"})
FINDING_MARKER_RE = re.compile(r"\[finding:([^\]]+)\]")
TICKET_NUM_RE = re.compile(r"^([A-Z][A-Z0-9]*)-([0-9]+)$")


class PlannerError(ValueError):
    """Invalid finding, lesson or synthesis input."""


def validate_finding(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise PlannerError("Finding must be a dict")
    fid = tickets.field(raw.get("finding_id"), "finding_id", 64)
    category = tickets.field(raw.get("category"), "category", 64)
    severity = raw.get("severity")
    if type(severity) is not int or severity not in (1, 2, 3):
        raise PlannerError(f"Finding {fid!r} severity must be 1, 2 or 3")
    freq = raw.get("frequency")
    if type(freq) not in (int, float) or freq < 0:
        raise PlannerError(f"Finding {fid!r} frequency must be a non-negative number")
    summary = tickets.field(raw.get("summary"), "summary", 120)
    acceptance = tickets.field(raw.get("suggested_acceptance"), "suggested_acceptance", 2000)
    kind = raw.get("kind", "improvement")
    if kind not in VALID_FINDING_KINDS:
        raise PlannerError(f"Finding {fid!r} kind must be one of {sorted(VALID_FINDING_KINDS)}")
    sample_ids = raw.get("sample_ids", [])
    if (
        not isinstance(sample_ids, list)
        or len(sample_ids) > 10
        or any(type(i) is not int or not 0 < i < 2**53 for i in sample_ids)
    ):
        raise PlannerError(f"Finding {fid!r} sample_ids must contain up to 10 positive integers")
    evidence = raw.get("evidence")
    if evidence is None:
        evidence = f"category={category}; frequency={freq}; {summary}"
    evidence = tickets.field(evidence, "evidence", 1600)
    return {
        "finding_id": fid,
        "category": category,
        "severity": severity,
        "frequency": float(freq),
        "summary": summary,
        "suggested_acceptance": acceptance,
        "evidence": evidence,
        "sample_ids": list(sample_ids),
        "kind": kind,
    }


class LessonStore:
    """Scoped, environment-versioned reviewed lesson store (Phase 5.1)."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else None
        self._lessons: dict[str, dict[str, Any]] = {}
        if self.path is not None and self.path.is_file():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("lessons"), dict):
                self._lessons = dict(data["lessons"])

    def _save(self):
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"lessons": self._lessons}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def add(
        self,
        lesson_id: str,
        *,
        scope: str,
        category: str,
        summary: str,
        env_fingerprint: str | None = None,
        active: bool = True,
    ) -> dict[str, Any]:
        lid = tickets.field(lesson_id, "lesson_id", 64)
        sc = tickets.field(scope, "scope", 64)
        cat = tickets.field(category, "category", 64)
        text = tickets.field(summary, "summary", 400)
        entry = {
            "lesson_id": lid,
            "scope": sc,
            "category": cat,
            "summary": text,
            "env_fingerprint": env_fingerprint,
            "active": bool(active),
        }
        self._lessons[lid] = entry
        self._save()
        return dict(entry)

    def retire(self, lesson_id: str) -> None:
        if lesson_id not in self._lessons:
            raise PlannerError(f"Unknown lesson {lesson_id!r}")
        self._lessons[lesson_id]["active"] = False
        self._save()

    def retrieve(
        self,
        *,
        product: str,
        category: str | None = None,
        env_fingerprint: str | None = None,
    ) -> list[dict[str, Any]]:
        matches = []
        for entry in self._lessons.values():
            if not entry.get("active"):
                continue
            if entry["scope"] not in ("global", product):
                continue
            if category is not None and entry["category"] not in ("*", category):
                continue
            lesson_env = entry.get("env_fingerprint")
            if lesson_env is not None and lesson_env != env_fingerprint:
                continue
            matches.append(dict(entry))
        return sorted(matches, key=lambda r: r["lesson_id"])


def _default_prefix(product_name: str) -> str:
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", product_name) if p]
    if not parts:
        return "TK"
    if len(parts) == 1:
        raw = parts[0][:3].upper()
    else:
        raw = "".join(p[0] for p in parts)[:4].upper()
    if not raw[0].isalpha():
        raw = "T" + raw[:3]
    return raw


def _next_ticket_id(prefix: str, existing_ids: set[str]) -> str:
    highest = 0
    for key in existing_ids:
        match = TICKET_NUM_RE.fullmatch(key)
        if match and match.group(1) == prefix:
            highest = max(highest, int(match.group(2)))
    return f"{prefix}-{highest + 1:03d}"


class TicketPlanner:
    """Synthesizes prioritized, deduplicated tickets from structured domain findings."""

    def synthesize(
        self,
        product_name: str,
        *,
        product_mod=None,
        telemetry_slice: dict[str, Any] | None = None,
        recent_tickets=None,
        findings=None,
        env_fingerprint: str | None = None,
        queue: tickets.Queue | None = None,
        actor: str = "planner",
        prefix: str | None = None,
        lesson_store: LessonStore | None = None,
        exhausted_finding_ids=(),
    ) -> dict[str, Any]:
        if recent_tickets is None and queue is not None:
            recent = queue.snapshot(product_name)
        else:
            recent = list(recent_tickets or ())

        if findings is not None:
            raw_findings = list(findings)
        elif product_mod is not None and callable(getattr(product_mod, "diagnose", None)):
            raw_findings = list(product_mod.diagnose(telemetry_slice, recent))
        else:
            raw_findings = []

        validated = [validate_finding(f) for f in raw_findings]
        open_states = {"queued", "active", "review", "blocked"}
        open_finding_ids = set()
        open_titles = set()
        all_ids = set()
        for t in recent:
            if isinstance(t, dict) and t.get("id"):
                all_ids.add(t["id"])
            if isinstance(t, dict) and t.get("state") in open_states:
                for match in FINDING_MARKER_RE.findall(t.get("evidence", "")):
                    open_finding_ids.add(match.strip())
                if isinstance(t.get("title"), str):
                    open_titles.add(t["title"].strip().lower())
        if queue is not None:
            for t in queue.snapshot():
                all_ids.add(t["id"])

        exhausted = {str(fid).strip() for fid in exhausted_finding_ids}
        eligible = []
        skipped = []
        for f in validated:
            if (
                f["finding_id"] in open_finding_ids
                or f["finding_id"] in exhausted
                or f["summary"].strip().lower() in open_titles
            ):
                skipped.append(f["finding_id"])
            else:
                eligible.append(f)

        eligible.sort(key=lambda f: (f["severity"], -f["frequency"], f["finding_id"]))
        if not eligible:
            return {
                "action": "stagnant",
                "ticket": None,
                "finding": None,
                "skipped_duplicates": skipped,
                "attached_lessons": [],
            }

        top = eligible[0]
        attached = (
            lesson_store.retrieve(
                product=product_name,
                category=top["category"],
                env_fingerprint=env_fingerprint,
            )
            if lesson_store is not None
            else []
        )
        ev_parts = [f"[finding:{top['finding_id']}]", top["evidence"]]
        if attached:
            lesson_text = "; ".join(f"{l['lesson_id']}: {l['summary']}" for l in attached)
            ev_parts.append(f"Lessons: {lesson_text}")
        evidence = " ".join(ev_parts)[:2000].strip()

        pfx = (prefix or _default_prefix(product_name)).upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9]*", pfx):
            raise PlannerError(f"Invalid ticket prefix: {pfx!r}")
        tid = _next_ticket_id(pfx, all_ids)
        item = tickets.validate(
            {
                "id": tid,
                "priority": top["severity"],
                "title": top["summary"],
                "evidence": evidence,
                "criteria": top["suggested_acceptance"],
                "replays": top["sample_ids"],
            }
        )
        if queue is not None:
            queue.create(product_name, item, actor)
        return {
            "action": "created",
            "ticket": item,
            "finding": top,
            "skipped_duplicates": skipped,
            "attached_lessons": attached,
        }

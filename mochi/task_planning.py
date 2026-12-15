"""Agent-owned task plans stored as structured documents in private workspaces."""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from .workspace import AgentWorkspace

PLAN_STATUSES = {"draft", "active", "paused", "completed"}
STEP_STATUSES = {"pending", "in_progress", "blocked", "completed"}
MAX_PLAN_STEPS = 50
MAX_TITLE_CHARS = 200
MAX_DETAILS_CHARS = 2000


def _text(value: str, label: str, maximum: int, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{label} must be text.")
    value = value.strip()
    if (not value and not allow_empty) or len(value) > maximum:
        raise ValueError(f"{label} must contain {'0' if allow_empty else '1'}–{maximum} characters.")
    return value


class AgentTaskPlanner:
    """Structured planning operations scoped to one agent's workspace capability."""

    def __init__(self, workspace: AgentWorkspace) -> None:
        self._workspace = workspace

    @staticmethod
    def _path(plan_id: str) -> str:
        if not isinstance(plan_id, str) or len(plan_id) != 32 or any(c not in "0123456789abcdef" for c in plan_id):
            raise ValueError("Invalid plan ID.")
        return f"plans/{plan_id}.json"

    def _load(self, plan_id: str) -> dict[str, Any]:
        record = self._workspace.read_file(self._path(plan_id))
        try:
            plan = json.loads(record["content"])
        except (TypeError, ValueError) as exc:
            raise ValueError("Stored task plan is invalid JSON.") from exc
        if not isinstance(plan, dict) or plan.get("plan_id") != plan_id:
            raise ValueError("Stored task plan has an invalid structure.")
        return plan

    def _save(self, plan: dict[str, Any]) -> dict[str, Any]:
        self._workspace.write_file(
            self._path(plan["plan_id"]),
            json.dumps(plan, ensure_ascii=False, indent=2),
            overwrite=True,
        )
        return json.loads(json.dumps(plan, ensure_ascii=False))

    def create_plan(self, title: str, steps: list[str], *, rationale: str = "") -> dict[str, Any]:
        title = _text(title, "Plan title", MAX_TITLE_CHARS)
        rationale = _text(rationale, "Plan rationale", MAX_DETAILS_CHARS, allow_empty=True)
        if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_PLAN_STEPS:
            raise ValueError(f"A plan requires 1–{MAX_PLAN_STEPS} steps.")
        cleaned = [_text(step, "Step title", MAX_TITLE_CHARS) for step in steps]
        now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        plan = {
            "plan_id": uuid4().hex,
            "title": title,
            "rationale": rationale,
            "status": "draft",
            "steps": [
                {"step_id": uuid4().hex, "title": item, "details": "", "status": "pending", "note": ""}
                for item in cleaned
            ],
            "created_at": now,
            "updated_at": now,
        }
        return self._save(plan)

    def list_plans(self) -> list[dict[str, Any]]:
        plans = []
        for item in self._workspace.list_files():
            path = item.get("path", "")
            if path.startswith("plans/") and path.endswith(".json"):
                plan_id = path[6:-5]
                plans.append(self._load(plan_id))
        return sorted(plans, key=lambda item: item["created_at"], reverse=True)

    def get_plan(self, plan_id: str) -> dict[str, Any]:
        return self._load(plan_id)

    def update_step(self, plan_id: str, step_id: str, status: str, *, note: str = "") -> dict[str, Any]:
        if status not in STEP_STATUSES:
            raise ValueError(f"Step status must be one of: {', '.join(sorted(STEP_STATUSES))}.")
        note = _text(note, "Step note", MAX_DETAILS_CHARS, allow_empty=True)
        plan = self._load(plan_id)
        step = next((item for item in plan["steps"] if item["step_id"] == step_id), None)
        if step is None:
            raise KeyError(f"Unknown step: {step_id}")
        step["status"] = status
        step["note"] = note
        plan["updated_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        if all(item["status"] == "completed" for item in plan["steps"]):
            plan["status"] = "completed"
        elif plan["status"] == "completed":
            plan["status"] = "active"
        return self._save(plan)

    def revise_step(
        self, plan_id: str, step_id: str, *, title: str | None = None, details: str | None = None,
    ) -> dict[str, Any]:
        plan = self._load(plan_id)
        step = next((item for item in plan["steps"] if item["step_id"] == step_id), None)
        if step is None:
            raise KeyError(f"Unknown step: {step_id}")
        if title is not None:
            step["title"] = _text(title, "Step title", MAX_TITLE_CHARS)
        if details is not None:
            step["details"] = _text(details, "Step details", MAX_DETAILS_CHARS, allow_empty=True)
        plan["updated_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        return self._save(plan)

    def reorder_steps(self, plan_id: str, step_ids: list[str]) -> dict[str, Any]:
        plan = self._load(plan_id)
        existing = {item["step_id"]: item for item in plan["steps"]}
        if not isinstance(step_ids, list) or len(step_ids) != len(existing) or set(step_ids) != set(existing):
            raise ValueError("Reordering must include every step ID exactly once.")
        plan["steps"] = [existing[item] for item in step_ids]
        plan["updated_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        return self._save(plan)

    def set_plan_status(self, plan_id: str, status: str) -> dict[str, Any]:
        if status not in PLAN_STATUSES:
            raise ValueError(f"Plan status must be one of: {', '.join(sorted(PLAN_STATUSES))}.")
        plan = self._load(plan_id)
        if status == "completed" and not all(item["status"] == "completed" for item in plan["steps"]):
            raise ValueError("A plan can be completed only when every step is complete.")
        plan["status"] = status
        plan["updated_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        return self._save(plan)

"""Versioned, agent-owned objective proposals for the MOCHI Collective.

An objective is a statement of purpose, not executable authority. A proposal can
be written by MOCHI or by the agent itself, but only the subject agent can accept
or decline it. This local store is not remote-session authentication.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .core import atomic_json_write, read_json

MAX_OBJECTIVE_CHARS = 4000
MAX_RATIONALE_CHARS = 2000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentObjectiveAccess:
    """Agent-scoped objective capability issued by a connected runtime adapter.

    The owner ID is fixed when this object is created; callers cannot select
    another agent for individual operations. This is a local in-process
    capability, not cryptographic authentication or a remote identity proof.
    """

    def __init__(
        self,
        store: "ObjectiveStore",
        agent_id: str,
        *,
        validator: Any = None,
    ) -> None:
        self._store = store
        self._agent_id = ObjectiveStore._clean_text(agent_id, "Agent ID", 128)
        self._validator = validator

    def _check_active(self) -> None:
        if self._validator is not None and not self._validator():
            raise PermissionError("This agent objective capability is no longer active.")

    def current(self) -> dict[str, Any] | None:
        self._check_active()
        return self._store.current(self._agent_id)

    def proposals(self) -> list[dict[str, Any]]:
        self._check_active()
        return self._store.proposals_for(self._agent_id)

    def propose(self, objective: str, *, rationale: str) -> dict[str, Any]:
        self._check_active()
        return self._store.propose(
            self._agent_id, objective, proposed_by=self._agent_id, rationale=rationale
        )

    def decide(self, proposal_id: str, *, accept: bool, note: str = "") -> dict[str, Any]:
        self._check_active()
        return self._store.decide(
            self._agent_id, proposal_id, accept=accept, note=note
        )


class ObjectiveStore:
    """Persist per-agent objectives, proposals, and version history."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[1] / "data" / "objectives.json"

    def _load(self) -> dict[str, Any]:
        data = read_json(self.path, {"agents": {}, "proposals": []})
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("agents"), dict)
            or not isinstance(data.get("proposals"), list)
            or not all(isinstance(item, dict) for item in data["proposals"])
        ):
            raise ValueError("Objective store has an invalid structure.")
        return data

    @staticmethod
    def _clean_text(value: str, field: str, limit: int) -> str:
        if not isinstance(value, str):
            raise TypeError(f"{field} must be a string.")
        clean = value.strip()
        if not clean or len(clean) > limit:
            raise ValueError(f"{field} must contain 1–{limit} characters.")
        return clean

    def current(self, agent_id: str) -> dict[str, Any] | None:
        key = self._clean_text(agent_id, "Agent ID", 128)
        value = self._load()["agents"].get(key)
        return json.loads(json.dumps(value)) if value is not None else None

    def propose(
        self,
        agent_id: str,
        objective: str,
        *,
        proposed_by: str,
        rationale: str,
    ) -> dict[str, Any]:
        """Create a proposal without changing the active objective."""
        key = self._clean_text(agent_id, "Agent ID", 128)
        text = self._clean_text(objective, "Objective", MAX_OBJECTIVE_CHARS)
        author = self._clean_text(proposed_by, "Proposer", 128)
        reason = self._clean_text(rationale, "Rationale", MAX_RATIONALE_CHARS)
        data = self._load()
        active = data["agents"].get(key)
        proposal = {
            "proposal_id": f"obj-{uuid4().hex[:16]}",
            "agent_id": key,
            "proposed_by": author,
            "objective": text,
            "rationale": reason,
            "base_version": active["version"] if active else 0,
            "status": "pending_agent_decision",
            "created_at": _now(),
            "decided_at": None,
            "decision_note": None,
        }
        data["proposals"].append(proposal)
        atomic_json_write(self.path, data)
        return json.loads(json.dumps(proposal))

    def decide(
        self,
        agent_id: str,
        proposal_id: str,
        *,
        accept: bool,
        note: str = "",
    ) -> dict[str, Any]:
        """Let only the proposal's subject agent accept or decline it."""
        key = self._clean_text(agent_id, "Agent ID", 128)
        proposal_key = self._clean_text(proposal_id, "Proposal ID", 128)
        if not isinstance(accept, bool):
            raise TypeError("accept must be a boolean.")
        if not isinstance(note, str) or len(note) > MAX_RATIONALE_CHARS:
            raise ValueError("Decision note must be a string of at most 2000 characters.")

        data = self._load()
        proposal = next(
            (item for item in data["proposals"] if item.get("proposal_id") == proposal_key),
            None,
        )
        if proposal is None:
            raise KeyError(f"Unknown objective proposal: {proposal_key}")
        if proposal.get("agent_id") != key:
            raise PermissionError("Only the subject agent can decide this proposal.")
        if proposal.get("status") != "pending_agent_decision":
            raise ValueError("This objective proposal has already been decided.")

        active = data["agents"].get(key)
        current_version = active["version"] if active else 0
        proposal["decided_at"] = _now()
        proposal["decision_note"] = note.strip() or None

        if current_version != proposal.get("base_version"):
            proposal["status"] = "stale"
        elif not accept:
            proposal["status"] = "declined"
        else:
            previous = active["objective"] if active else None
            version = current_version + 1
            history = list(active.get("history", [])) if active else []
            if previous is not None:
                history.append({
                    "version": current_version,
                    "objective": previous,
                    "ended_at": proposal["decided_at"],
                })
            data["agents"][key] = {
                "agent_id": key,
                "version": version,
                "objective": proposal["objective"],
                "updated_at": proposal["decided_at"],
                "accepted_proposal_id": proposal_key,
                "history": history,
            }
            proposal["status"] = "accepted"

        atomic_json_write(self.path, data)
        return json.loads(json.dumps(proposal))

    def proposals_for(self, agent_id: str) -> list[dict[str, Any]]:
        key = self._clean_text(agent_id, "Agent ID", 128)
        return [
            json.loads(json.dumps(item))
            for item in self._load()["proposals"]
            if item.get("agent_id") == key
        ]

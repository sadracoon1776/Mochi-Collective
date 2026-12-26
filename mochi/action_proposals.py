"""Bounded agent action proposals; proposals are reviewed, never executed here."""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from .core import atomic_json_write, read_json, utc_now

ACTION_TYPES = {
    "inspect_repository",
    "read_workspace_document",
    "revise_plan",
    "request_code_change",
    "request_external_information",
}
PERMISSION_SCOPES = {
    "workspace.read",
    "workspace.write",
    "repository.read",
    "repository.propose_change",
    "network.read",
    "camera.observe",
}
MAX_PROPOSALS = 500
MAX_PAYLOAD_BYTES = 16_000
MAX_TEXT = 2_000


def _required_text(value: str, label: str, maximum: int = MAX_TEXT) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValueError(f"{label} must contain 1–{maximum} characters.")
    return value.strip()


class ActionProposalStore:
    """Persistent operator-review queue for agent-requested actions and scopes."""

    def __init__(self, path=None) -> None:
        from pathlib import Path
        self.path = path or Path(__file__).resolve().parents[1] / "data" / "action_proposals.json"

    def _load(self) -> list[dict[str, Any]]:
        records = read_json(self.path, [])
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            raise ValueError("Action proposal store must be a JSON list of objects.")
        return records

    def propose(
        self, agent_id: str, action_type: str, summary: str, rationale: str,
        requested_permissions: list[str], payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        owner = _required_text(agent_id, "Agent ID", 128)
        if not isinstance(action_type, str) or action_type not in ACTION_TYPES:
            raise ValueError(f"Action type must be one of: {', '.join(sorted(ACTION_TYPES))}.")
        summary = _required_text(summary, "Action summary")
        rationale = _required_text(rationale, "Action rationale")
        if not isinstance(requested_permissions, list) or len(requested_permissions) > len(PERMISSION_SCOPES):
            raise ValueError("Requested permissions must be a bounded list of known scopes.")
        scopes = []
        for scope in requested_permissions:
            if not isinstance(scope, str) or scope not in PERMISSION_SCOPES:
                raise ValueError(f"Unknown permission scope: {scope!r}")
            if scope not in scopes:
                scopes.append(scope)
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            raise TypeError("Action payload must be a JSON object.")
        try:
            encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            if len(encoded.encode("utf-8")) > MAX_PAYLOAD_BYTES:
                raise ValueError(f"Action payload exceeds {MAX_PAYLOAD_BYTES} bytes.")
            safe_payload = json.loads(encoded)
        except (TypeError, ValueError) as exc:
            raise ValueError("Action payload must be bounded, finite JSON data.") from exc
        records = self._load()
        if len(records) >= MAX_PROPOSALS:
            raise ValueError(f"Action proposal store is limited to {MAX_PROPOSALS} records.")
        item = {
            "proposal_id": uuid4().hex,
            "agent_id": owner,
            "action_type": action_type,
            "summary": summary,
            "rationale": rationale,
            "requested_permissions": scopes,
            "payload": safe_payload,
            "status": "pending_review",
            "created_at": utc_now(),
            "reviewed_at": None,
            "review_reason": None,
        }
        records.append(item)
        atomic_json_write(self.path, records)
        return json.loads(json.dumps(item, ensure_ascii=False))

    def list_for_agent(self, agent_id: str) -> list[dict[str, Any]]:
        owner = _required_text(agent_id, "Agent ID", 128)
        return json.loads(json.dumps(
            [item for item in self._load() if item.get("agent_id") == owner],
            ensure_ascii=False,
        ))

    def withdraw(self, agent_id: str, proposal_id: str) -> bool:
        owner = _required_text(agent_id, "Agent ID", 128)
        records = self._load()
        for item in records:
            if item.get("proposal_id") == proposal_id and item.get("agent_id") == owner:
                if item.get("status") != "pending_review":
                    raise ValueError("Only pending action proposals can be withdrawn.")
                item["status"] = "withdrawn"
                item["reviewed_at"] = utc_now()
                atomic_json_write(self.path, records)
                return True
        return False

    def review(
        self, agent_id: str, proposal_id: str, *, accept: bool, reason: str,
        operator_authorized: bool,
    ) -> dict[str, Any]:
        if operator_authorized is not True:
            raise PermissionError("Operator authorization is required to review action proposals.")
        if not isinstance(accept, bool):
            raise TypeError("accept must be a boolean.")
        note = _required_text(reason, "Review reason")
        owner = _required_text(agent_id, "Agent ID", 128)
        records = self._load()
        for item in records:
            if item.get("proposal_id") == proposal_id and item.get("agent_id") == owner:
                if item.get("status") != "pending_review":
                    raise ValueError("Only pending action proposals can be reviewed.")
                item["status"] = "accepted_for_follow_up" if accept else "rejected"
                item["reviewed_at"] = utc_now()
                item["review_reason"] = note
                atomic_json_write(self.path, records)
                return json.loads(json.dumps(item, ensure_ascii=False))
        raise KeyError(f"Unknown action proposal: {proposal_id!r}")


class AgentActionProposalAccess:
    """Revocable agent-scoped interface for proposing and withdrawing actions."""

    def __init__(self, store: ActionProposalStore, agent_id: str, *, validator: Any = None, audit_callback: Any = None) -> None:
        self._store = store
        self.agent_id = _required_text(agent_id, "Agent ID", 128)
        self._validator = validator
        self._audit_callback = audit_callback

    def _check_active(self) -> None:
        if self._validator is not None and not self._validator():
            raise PermissionError("This action-proposal capability is no longer active.")

    def propose(
        self, action_type: str, summary: str, rationale: str,
        requested_permissions: list[str], payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._check_active()
        item = self._store.propose(
            self.agent_id, action_type, summary, rationale, requested_permissions, payload,
        )
        if self._audit_callback is not None:
            self._audit_callback("agent_action_proposed", {"agent_id": self.agent_id, "proposal_id": item["proposal_id"], "action_type": item["action_type"]})
        return item

    def list_proposals(self) -> list[dict[str, Any]]:
        self._check_active()
        return self._store.list_for_agent(self.agent_id)

    def withdraw(self, proposal_id: str) -> bool:
        self._check_active()
        withdrawn = self._store.withdraw(self.agent_id, proposal_id)
        if withdrawn and self._audit_callback is not None:
            self._audit_callback("agent_action_proposal_withdrawn", {"agent_id": self.agent_id, "proposal_id": proposal_id})
        return withdrawn

"""One-shot executor for explicitly approved, allowlisted agent actions.

Only read_workspace_document is implemented. This module never evaluates code,
runs commands, accesses arbitrary host paths, or performs network operations.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .action_proposals import ActionProposalStore
from .core import atomic_json_write, read_json, utc_now
from .workspace import AgentWorkspaceStore

SUPPORTED_ACTIONS = {"read_workspace_document"}
ACTION_SCOPES = {"read_workspace_document": {"workspace.read"}}
MAX_APPROVAL_SECONDS = 3600
MAX_AUDIT_RECORDS = 5000
MAX_RESULT_BYTES = 100_000


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamp must include a timezone.")
    return parsed.astimezone(timezone.utc)


class ExecutionApprovalStore:
    """Private operator-issued, expiring, proposal-bound execution approvals."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[1] / "data" / "execution_approvals.json"
        self._lock = threading.RLock()

    def _load(self) -> list[dict[str, Any]]:
        records = read_json(self.path, [])
        if not isinstance(records, list) or not all(isinstance(x, dict) for x in records):
            raise ValueError("Execution approval store is invalid.")
        return records

    def issue(
        self, proposal: dict[str, Any], *, approved_scopes: list[str],
        reason: str, operator_authorized: bool, expires_in_seconds: int = 900,
    ) -> dict[str, Any]:
        if operator_authorized is not True:
            raise PermissionError("Explicit operator authorization is required.")
        if proposal.get("status") != "accepted_for_follow_up":
            raise PermissionError("Proposal must first be accepted for follow-up.")
        action = proposal.get("action_type")
        if action not in SUPPORTED_ACTIONS:
            raise PermissionError("This action type has no supported executor.")
        if not isinstance(approved_scopes, list) or not approved_scopes:
            raise ValueError("At least one explicit permission scope is required.")
        allowed = ACTION_SCOPES[action]
        requested = proposal.get("requested_permissions")
        if not isinstance(requested, list) or not set(requested).issubset(allowed):
            raise PermissionError("Proposal requests scopes outside this operation's allowlist.")
        if len(set(approved_scopes)) != len(approved_scopes) or not set(approved_scopes).issubset(set(requested)):
            raise PermissionError("Approved scopes must be a unique subset of the requested scopes.")
        if not allowed.issubset(set(approved_scopes)):
            raise PermissionError("The operation's required scope was not approved.")
        if not isinstance(expires_in_seconds, int) or isinstance(expires_in_seconds, bool) or not 1 <= expires_in_seconds <= MAX_APPROVAL_SECONDS:
            raise ValueError("Approval lifetime must be between 1 and 3600 seconds.")
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 2000:
            raise ValueError("An approval reason of 1–2000 characters is required.")

        now = datetime.now(timezone.utc)
        record = {
            "approval_id": uuid4().hex,
            "proposal_id": proposal["proposal_id"],
            "agent_id": proposal["agent_id"],
            "action_type": action,
            "proposal_digest": _digest(proposal),
            "approved_scopes": sorted(approved_scopes),
            "reason": reason.strip(),
            "issued_at": now.isoformat(),
            "expires_at": (now + timedelta(seconds=expires_in_seconds)).isoformat(),
            "status": "active",
        }
        with self._lock:
            records = self._load()
            if len(records) >= MAX_AUDIT_RECORDS:
                # Only known terminal states are safe to prune. Preserve active,
                # malformed, and unknown-status records for accountability.
                terminal = {"consumed", "expired", "revoked"}
                excess = len(records) - MAX_AUDIT_RECORDS + 1
                kept = []
                for existing in records:
                    if excess > 0 and existing.get("status") in terminal:
                        excess -= 1
                        continue
                    kept.append(existing)
                if excess > 0:
                    raise ValueError(
                        "Execution approval store is full of active or unrecognized records."
                    )
                records = kept
            records.append(record)
            atomic_json_write(self.path, records)
        return dict(record)


class BoundedActionExecutor:
    """Executes one approved action from a strict allowlist and records every attempt."""

    def __init__(
        self, proposals: ActionProposalStore, workspaces: AgentWorkspaceStore,
        approvals: ExecutionApprovalStore, *, audit_path: Path | None = None,
        audit_callback: Any = None,
    ) -> None:
        self.proposals = proposals
        self.workspaces = workspaces
        self.approvals = approvals
        self.audit_path = audit_path or Path(__file__).resolve().parents[1] / "data" / "action_executions.json"
        self.audit_callback = audit_callback
        self._lock = threading.RLock()

    def _record(self, event: dict[str, Any]) -> None:
        records = read_json(self.audit_path, [])
        if not isinstance(records, list) or len(records) >= MAX_AUDIT_RECORDS:
            raise ValueError("Execution audit store is invalid or full.")
        records.append({"recorded_at": utc_now(), **event})
        atomic_json_write(self.audit_path, records)
        if self.audit_callback is not None:
            self.audit_callback("bounded_action_execution", event)

    def _reject(self, proposal_id: str, approval_id: str, reason: str) -> None:
        self._record({
            "proposal_id": str(proposal_id)[:128],
            "approval_id": str(approval_id)[:128],
            "status": "rejected",
            "reason": reason[:500],
        })
        raise PermissionError(reason)

    def execute(self, proposal_id: str, approval_id: str) -> dict[str, Any]:
        if not isinstance(proposal_id, str) or not proposal_id or not isinstance(approval_id, str) or not approval_id:
            raise ValueError("Proposal and approval identifiers are required.")

        # issue() rewrites the same approval file under this lock. Holding it
        # across the read-modify-write prevents a concurrent issue from being lost.
        # Lock order is always executor lock, then approval-store lock.
        with self._lock, self.approvals._lock:
            proposals = self.proposals._load()
            proposal = next((x for x in proposals if x.get("proposal_id") == proposal_id), None)
            if proposal is None:
                self._reject(proposal_id, approval_id, "Unknown proposal.")
            if proposal.get("status") != "accepted_for_follow_up":
                self._reject(proposal_id, approval_id, "Proposal is not accepted for follow-up.")
            action = proposal.get("action_type")
            required = ACTION_SCOPES.get(action)
            if required is None or action not in SUPPORTED_ACTIONS:
                self._reject(proposal_id, approval_id, "Unsupported action type.")

            approval_records = self.approvals._load()
            approval = next((x for x in approval_records if x.get("approval_id") == approval_id), None)
            if approval is None:
                self._reject(proposal_id, approval_id, "Unknown execution approval.")
            if approval.get("status") != "active":
                self._reject(proposal_id, approval_id, "Approval is expired, consumed, or revoked.")
            if approval.get("proposal_id") != proposal_id or approval.get("agent_id") != proposal.get("agent_id"):
                self._reject(proposal_id, approval_id, "Approval is bound to a different proposal or agent.")
            if approval.get("action_type") != action or approval.get("proposal_digest") != _digest(proposal):
                self._reject(proposal_id, approval_id, "Proposal contents changed after approval.")
            if not required.issubset(set(approval.get("approved_scopes", []))):
                self._reject(proposal_id, approval_id, "Approval does not cover the operation's required scope.")
            try:
                if _parse_time(approval["expires_at"]) <= datetime.now(timezone.utc):
                    approval["status"] = "expired"
                    atomic_json_write(self.approvals.path, approval_records)
                    self._reject(proposal_id, approval_id, "Execution approval has expired.")
            except (KeyError, TypeError, ValueError):
                self._reject(proposal_id, approval_id, "Execution approval has an invalid expiry.")

            # Reserve space for both the started record and one terminal record
            # before consuming the one-shot approval.
            audit_records = read_json(self.audit_path, [])
            if not isinstance(audit_records, list) or len(audit_records) + 2 > MAX_AUDIT_RECORDS:
                raise ValueError("Execution audit store is invalid or full; rotate it before executing.")

            # Consume before performing the operation. A crash cannot make the
            # same approval reusable; interrupted executions require new review.
            approval["status"] = "consumed"
            approval["consumed_at"] = utc_now()
            atomic_json_write(self.approvals.path, approval_records)
            self._record({
                "proposal_id": proposal_id, "approval_id": approval_id,
                "agent_id": proposal["agent_id"], "action_type": action,
                "status": "started", "proposal_digest": _digest(proposal),
            })

            try:
                payload = proposal.get("payload")
                if not isinstance(payload, dict) or set(payload) != {"path"}:
                    raise ValueError("read_workspace_document accepts exactly one 'path' field.")
                result = self.workspaces.read_file(proposal["agent_id"], payload["path"])
                content = result.get("content")
                if not isinstance(content, str) or len(content.encode("utf-8")) > MAX_RESULT_BYTES:
                    raise ValueError("Workspace result exceeds the executor's output limit.")
                safe_result = {
                    "path": result["path"],
                    "content": content,
                    "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                    "size_bytes": len(content.encode("utf-8")),
                }
                self._record({
                    "proposal_id": proposal_id, "approval_id": approval_id,
                    "agent_id": proposal["agent_id"], "action_type": action,
                    "status": "completed", "result_digest": _digest({
                        "path": safe_result["path"],
                        "content_sha256": safe_result["content_sha256"],
                    }),
                    "size_bytes": safe_result["size_bytes"],
                })
                return {"status": "completed", "proposal_id": proposal_id, "result": safe_result}
            except Exception as exc:
                self._record({
                    "proposal_id": proposal_id, "approval_id": approval_id,
                    "agent_id": proposal["agent_id"], "action_type": action,
                    "status": "failed", "error": f"{type(exc).__name__}: {str(exc)[:400]}",
                })
                raise

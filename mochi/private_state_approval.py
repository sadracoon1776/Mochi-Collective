"""Ed25519-authenticated, narrowly scoped quarantine approval gateway.

A valid approval can only copy a quarantined lesson into the existing
pending-review ledger. It cannot accept a lesson, activate an objective,
change identity, or grant permissions.
"""
from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .core import atomic_json_write, read_json
from .private_state_quarantine import PrivateStateQuarantine

ACTION = "quarantine.lesson.stage_for_review"
MAX_CLOCK_SKEW = timedelta(minutes=5)
MAX_NONCES = 10000


def canonical_approval_payload(payload: dict[str, Any]) -> bytes:
    """Return canonical bytes to sign; payload must contain only documented fields."""
    required = {
        "reviewer_id", "quarantine_id", "action", "nonce",
        "issued_at", "expires_at", "note",
    }
    if not isinstance(payload, dict) or set(payload) != required:
        raise ValueError("Approval payload has an invalid shape.")
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _decode_b64(value: str, *, expected_length: int) -> bytes:
    if not isinstance(value, str):
        raise ValueError("Approval cryptographic material is invalid.")
    try:
        decoded = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Approval cryptographic material is invalid.") from exc
    if len(decoded) != expected_length:
        raise ValueError("Approval cryptographic material is invalid.")
    return decoded


class PrivateStateApprovalGateway:
    """Verify signed operator approvals and stage eligible lessons for review."""

    def __init__(
        self,
        *,
        quarantine: PrivateStateQuarantine,
        lesson_ledger: Any,
        reviewer_public_keys: dict[str, str],
        reviewer_permissions: dict[str, list[str]],
        nonce_path: Path,
    ) -> None:
        self.quarantine = quarantine
        self.lesson_ledger = lesson_ledger
        self.reviewer_public_keys = dict(reviewer_public_keys)
        self.reviewer_permissions = {
            key: list(value) for key, value in reviewer_permissions.items()
        }
        self.nonce_path = nonce_path

    def _verify(self, payload: dict[str, Any], signature: str, now: datetime) -> str:
        canonical = canonical_approval_payload(payload)
        reviewer = payload["reviewer_id"]
        if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 128:
            raise PermissionError("Approval reviewer is not authorized.")
        if payload["action"] != ACTION:
            raise PermissionError("Approval action is not permitted.")
        if ACTION not in self.reviewer_permissions.get(reviewer, []):
            raise PermissionError("Reviewer lacks the required permission.")
        encoded_key = self.reviewer_public_keys.get(reviewer)
        if encoded_key is None:
            raise PermissionError("Approval reviewer is not authorized.")
        key_bytes = _decode_b64(encoded_key, expected_length=32)
        signature_bytes = _decode_b64(signature, expected_length=64)
        try:
            Ed25519PublicKey.from_public_bytes(key_bytes).verify(signature_bytes, canonical)
        except (InvalidSignature, ValueError) as exc:
            raise PermissionError("Approval signature verification failed.") from exc

        if not isinstance(payload["quarantine_id"], str) or not payload["quarantine_id"].strip() or len(payload["quarantine_id"]) > 256:
            raise ValueError("Approval quarantine ID is invalid.")
        nonce = payload["nonce"]
        if not isinstance(nonce, str) or len(nonce) < 16 or len(nonce) > 128:
            raise ValueError("Approval nonce is invalid.")
        if not isinstance(payload["note"], str) or len(payload["note"]) > 4000:
            raise ValueError("Approval note is invalid.")
        try:
            issued = datetime.fromisoformat(payload["issued_at"].replace("Z", "+00:00"))
            expires = datetime.fromisoformat(payload["expires_at"].replace("Z", "+00:00"))
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("Approval timestamps are invalid.") from exc
        if issued.tzinfo is None or expires.tzinfo is None:
            raise ValueError("Approval timestamps must include a timezone.")
        if issued > now + MAX_CLOCK_SKEW or now > expires or expires <= issued:
            raise PermissionError("Approval is expired or not yet valid.")
        if expires - issued > MAX_CLOCK_SKEW:
            raise PermissionError("Approval validity window is too long.")
        return nonce

    def stage_lesson_for_review(
        self,
        payload: dict[str, Any],
        signature: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Authenticate operator approval; stage a lesson as pending_review only."""
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("Current time must include a timezone.")
        nonce = self._verify(payload, signature, current)
        used = read_json(self.nonce_path, [])
        if not isinstance(used, list) or len(used) > MAX_NONCES:
            raise ValueError("Approval replay store is invalid or full.")
        if nonce in used:
            raise PermissionError("Approval has already been used.")

        matches = [
            item for item in self.quarantine.list()
            if item.get("quarantine_id") == payload["quarantine_id"]
        ]
        if len(matches) != 1:
            raise KeyError("Quarantined candidate was not found uniquely.")
        candidate = matches[0]
        if candidate.get("record_type") != "lesson":
            raise PermissionError("Only quarantined lessons can be staged.")
        if candidate.get("status") != "untrusted_quarantined" or candidate.get("trust") != "untrusted":
            raise PermissionError("Candidate is not eligible for review staging.")

        source = f"private_state_quarantine:{candidate['quarantine_id']}"
        existing = self.lesson_ledger.list()
        if any(item.get("source") == source for item in existing):
            raise ValueError("This quarantined lesson has already been staged.")

        staged = self.lesson_ledger.record(
            candidate["content"],
            category="restored_private_state",
            source=source,
            evidence=(
                f"Authenticated reviewer {payload['reviewer_id']} authorized staging; "
                f"note: {payload['note']}"
            ),
        )
        if staged.get("status") != "pending_review":
            raise RuntimeError("Lesson ledger did not preserve pending-review status.")

        used.append(nonce)
        if len(used) > MAX_NONCES:
            raise ValueError("Approval replay store record limit exceeded.")
        atomic_json_write(self.nonce_path, used)
        return {
            "lesson_id": staged["lesson_id"],
            "status": "pending_review",
            "quarantine_id": candidate["quarantine_id"],
            "approval_authenticated": True,
            "lesson_accepted": False,
            "objective_activated": False,
        }

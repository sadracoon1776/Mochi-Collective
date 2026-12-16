"""Ed25519-authenticated, narrowly scoped quarantine approval gateway."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .private_state_quarantine import PrivateStateQuarantine
from .transactional_approval_store import TransactionalApprovalStore

ACTION = "quarantine.lesson.stage_for_review"
MAX_CLOCK_SKEW = timedelta(minutes=5)


def canonical_approval_payload(payload: dict[str, Any]) -> bytes:
    """Return canonical bytes to sign; payload must contain only documented fields."""
    required = {
        "reviewer_id", "quarantine_id", "action", "nonce",
        "issued_at", "expires_at", "note", "candidate_sha256",
    }
    if not isinstance(payload, dict) or set(payload) != required:
        raise ValueError("Approval payload has an invalid shape.")
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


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
    """Verify signed approvals and atomically stage lessons for human review."""

    def __init__(
        self,
        *,
        quarantine: PrivateStateQuarantine,
        approval_store: TransactionalApprovalStore,
        reviewer_public_keys: dict[str, str],
        reviewer_permissions: dict[str, list[str]],
    ) -> None:
        self.quarantine = quarantine
        self.approval_store = approval_store
        self.reviewer_public_keys = dict(reviewer_public_keys)
        self.reviewer_permissions = {key: list(value) for key, value in reviewer_permissions.items()}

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

        quarantine_id = payload["quarantine_id"]
        if not isinstance(quarantine_id, str) or not quarantine_id.strip() or len(quarantine_id) > 256:
            raise ValueError("Approval quarantine ID is invalid.")
        nonce = payload["nonce"]
        if not isinstance(nonce, str) or len(nonce) < 16 or len(nonce) > 128:
            raise ValueError("Approval nonce is invalid.")
        note = payload["note"]
        if not isinstance(note, str) or len(note) > 4000:
            raise ValueError("Approval note is invalid.")
        digest = payload["candidate_sha256"]
        if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError("Approval candidate hash is invalid.")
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
        """Authenticate approval; atomically consume it and stage a pending lesson."""
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("Current time must include a timezone.")
        nonce = self._verify(payload, signature, current)
        matches = [item for item in self.quarantine.list() if item.get("quarantine_id") == payload["quarantine_id"]]
        if len(matches) != 1:
            raise KeyError("Quarantined candidate was not found uniquely.")
        candidate = matches[0]
        if candidate.get("record_type") != "lesson":
            raise PermissionError("Only quarantined lessons can be staged.")
        if candidate.get("status") != "untrusted_quarantined" or candidate.get("trust") != "untrusted":
            raise PermissionError("Candidate is not eligible for review staging.")
        candidate_hash = hashlib.sha256(candidate["content"].encode("utf-8")).hexdigest()
        if payload["candidate_sha256"] != candidate_hash:
            raise PermissionError("Approval does not match the quarantined lesson content.")

        staged = self.approval_store.stage_once(
            nonce=nonce,
            reviewer_id=payload["reviewer_id"],
            quarantine_id=candidate["quarantine_id"],
            lesson=candidate["content"],
            evidence=f"Authenticated reviewer {payload['reviewer_id']} authorized staging; note: {payload['note']}",
        )
        return {
            "lesson_id": staged["lesson_id"],
            "status": "pending_review",
            "quarantine_id": candidate["quarantine_id"],
            "approval_authenticated": True,
            "lesson_accepted": False,
            "objective_activated": False,
        }

    def review_lesson(self, payload: dict[str, Any], signature: str, *, now: datetime | None = None) -> dict[str, Any]:
        """Apply a signed human accept/reject decision to one pending lesson."""
        required = {"reviewer_id", "lesson_id", "action", "nonce", "issued_at", "expires_at", "note", "lesson_sha256"}
        if not isinstance(payload, dict) or set(payload) != required:
            raise ValueError("Decision payload has an invalid shape.")
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None: raise ValueError("Current time must include a timezone.")
        actions = {"quarantine.lesson.accept": "accepted", "quarantine.lesson.reject": "rejected"}
        action = payload["action"]
        if not isinstance(action, str):
            raise PermissionError("Decision action is not permitted.")
        decision = actions.get(action)
        if decision is None: raise PermissionError("Decision action is not permitted.")
        reviewer, lesson_id, nonce, note, digest = (payload[k] for k in ("reviewer_id", "lesson_id", "nonce", "note", "lesson_sha256"))
        if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 128:
            raise PermissionError("Decision reviewer is not authorized.")
        if payload["action"] not in self.reviewer_permissions.get(reviewer, []):
            raise PermissionError("Reviewer lacks the required decision permission.")
        if not isinstance(lesson_id, str) or not lesson_id.strip() or len(lesson_id) > 128:
            raise ValueError("Decision lesson ID is invalid.")
        if not isinstance(nonce, str) or len(nonce) < 16 or len(nonce) > 128:
            raise ValueError("Decision nonce is invalid.")
        if not isinstance(note, str) or len(note) > 4000:
            raise ValueError("Decision note is invalid.")
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Decision lesson hash is invalid.")
        try:
            issued = datetime.fromisoformat(payload["issued_at"].replace("Z", "+00:00"))
            expires = datetime.fromisoformat(payload["expires_at"].replace("Z", "+00:00"))
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("Decision timestamps are invalid.") from exc
        if issued.tzinfo is None or expires.tzinfo is None:
            raise ValueError("Decision timestamps must include a timezone.")
        if issued > current + MAX_CLOCK_SKEW or current > expires or expires <= issued or expires - issued > MAX_CLOCK_SKEW:
            raise PermissionError("Decision is expired or not yet valid.")
        encoded_key = self.reviewer_public_keys.get(reviewer)
        if encoded_key is None: raise PermissionError("Decision reviewer is not authorized.")
        key_bytes = _decode_b64(encoded_key, expected_length=32)
        signature_bytes = _decode_b64(signature, expected_length=64)
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        try:
            Ed25519PublicKey.from_public_bytes(key_bytes).verify(signature_bytes, canonical)
        except (InvalidSignature, ValueError) as exc:
            raise PermissionError("Decision signature verification failed.") from exc
        lesson = self.approval_store.get(lesson_id)
        if lesson is None or lesson["status"] != "pending_review":
            raise PermissionError("Only a pending lesson can receive a decision.")
        if hashlib.sha256(lesson["lesson"].encode("utf-8")).hexdigest() != digest:
            raise PermissionError("Decision does not match the pending lesson content.")
        result = self.approval_store.review_once(nonce=nonce, reviewer_id=reviewer, lesson_id=lesson_id, decision=decision, note=note)
        return {"lesson_id": lesson_id, "status": result["status"], "decision_authenticated": True, "reviewer_id": reviewer}

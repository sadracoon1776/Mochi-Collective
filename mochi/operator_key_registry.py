"""Offline-root-signed operator key registry.

The registry is a complete signed snapshot. MOCHI can verify and consume it,
but this module exposes no API for an agent to grant or modify permissions.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .private_state_approval import ACTION, _decode_b64

REGISTRY_VERSION = 1
ALLOWED_PERMISSIONS = frozenset({ACTION, "quarantine.lesson.accept", "quarantine.lesson.reject"})
MAX_OPERATORS = 1000


def canonical_registry_payload(payload: dict[str, Any]) -> bytes:
    """Serialize a registry snapshot into the exact bytes covered by its signature."""
    if not isinstance(payload, dict) or set(payload) != {"version", "revision", "operators"}:
        raise ValueError("Operator registry has an invalid shape.")
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


class OperatorKeyRegistry:
    """Verify a complete operator registry against an externally pinned root key."""

    def __init__(self, *, root_public_key: str, minimum_revision: int = 0) -> None:
        self.root_public_key = root_public_key
        self.minimum_revision = minimum_revision

    def verify(
        self, payload: dict[str, Any], signature: str
    ) -> dict[str, Any]:
        canonical = canonical_registry_payload(payload)
        root_bytes = _decode_b64(self.root_public_key, expected_length=32)
        signature_bytes = _decode_b64(signature, expected_length=64)
        try:
            Ed25519PublicKey.from_public_bytes(root_bytes).verify(
                signature_bytes, canonical
            )
        except (InvalidSignature, ValueError) as exc:
            raise PermissionError("Operator registry signature verification failed.") from exc

        if isinstance(payload["version"], bool) or payload["version"] != REGISTRY_VERSION:
            raise ValueError("Unsupported operator registry version.")
        revision = payload["revision"]
        if isinstance(revision, bool) or not isinstance(revision, int) or revision <= self.minimum_revision:
            raise PermissionError("Operator registry revision is stale or invalid.")
        operators = payload["operators"]
        if not isinstance(operators, list) or len(operators) > MAX_OPERATORS:
            raise ValueError("Operator registry entries are invalid or exceed the limit.")

        public_keys: dict[str, str] = {}
        permissions: dict[str, list[str]] = {}
        seen_reviewers: set[str] = set()
        seen_keys: set[str] = set()
        for entry in operators:
            if not isinstance(entry, dict) or set(entry) != {
                "reviewer_id", "public_key", "permissions", "status"
            }:
                raise ValueError("Operator registry entry has an invalid shape.")
            reviewer = entry["reviewer_id"]
            if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 128:
                raise ValueError("Operator registry reviewer ID is invalid.")
            if reviewer in seen_reviewers:
                raise ValueError("Operator registry contains duplicate reviewer IDs.")
            seen_reviewers.add(reviewer)
            key_bytes = _decode_b64(entry["public_key"], expected_length=32)
            fingerprint = hashlib.sha256(key_bytes).hexdigest()
            if fingerprint in seen_keys:
                raise ValueError("Operator public keys must not be shared between reviewers.")
            seen_keys.add(fingerprint)
            status = entry["status"]
            grants = entry["permissions"]
            if status not in {"active", "revoked"}:
                raise ValueError("Operator registry status is invalid.")
            if not isinstance(grants, list) or any(not isinstance(item, str) for item in grants):
                raise ValueError("Operator permissions must be a list of strings.")
            if len(grants) != len(set(grants)):
                raise ValueError("Operator permissions must be a unique list.")
            if any(item not in ALLOWED_PERMISSIONS for item in grants):
                raise ValueError("Operator registry contains an unsupported permission.")
            if status == "revoked" and grants:
                raise ValueError("Revoked operators cannot retain permissions.")
            if status == "active":
                public_keys[reviewer] = entry["public_key"]
                permissions[reviewer] = list(grants)

        return {
            "revision": revision,
            "reviewer_public_keys": public_keys,
            "reviewer_permissions": permissions,
            "operator_count": len(operators),
        }

    @staticmethod
    def key_fingerprint(public_key: str) -> str:
        """Return a non-secret SHA-256 fingerprint for operator key identification."""
        raw = _decode_b64(public_key, expected_length=32)
        return hashlib.sha256(raw).hexdigest()


def load_signed_operator_registry(
    path: Path,
    *,
    signature_path: Path,
    registry: OperatorKeyRegistry,
) -> dict[str, Any]:
    """Load a JSON registry snapshot and detached base64 signature from host files."""
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    signature = signature_path.read_text(encoding="ascii").strip()
    return registry.verify(payload, signature)

"""Authenticated encryption codec for MOCHI's opt-in private state snapshots.

This module handles bytes and schema validation only. It does not retrieve GitHub
artifacts, read environment variables, or decide which runtime records to persist.
"""
from __future__ import annotations

import base64
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


FORMAT = "MOCHI-PRIVATE-STATE"
SCHEMA_VERSION = 2
MAX_PLAINTEXT_BYTES = 1_048_576
MAX_ENVELOPE_BYTES = 2_097_152
MAX_AGE = timedelta(days=30)
MAX_RECORDS = 500
MAX_OBJECTIVES = 100
MAX_TEXT_CHARS = 20_000
KEY_BYTES = 32
NONCE_BYTES = 12
KEY_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MEMORY_FIELDS = {"record_id", "source", "created_at", "content", "trust"}
LESSON_FIELDS = {"record_id", "source", "created_at", "content", "status"}
OBJECTIVE_FIELDS = {"record_id", "source", "created_at", "content", "status"}
PROPOSAL_FIELDS = {"proposal_id", "proposed_by", "lesson", "category", "evidence", "created_at"}


class PrivateStateError(ValueError):
    """Private state is invalid, expired, or could not be authenticated."""


def _utc_datetime(value: str) -> datetime:
    if not isinstance(value, str) or len(value) > 40:
        raise PrivateStateError("Invalid private-state timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise PrivateStateError("Invalid private-state timestamp.") from None
    if parsed.tzinfo is None:
        raise PrivateStateError("Private-state timestamps must include a timezone.")
    return parsed.astimezone(timezone.utc)


def _validate_records(
    value: Any, fields: set[str], name: str, *, max_records: int = MAX_RECORDS
) -> list[dict[str, str]]:
    if not isinstance(value, list) or len(value) > max_records:
        raise PrivateStateError(f"Invalid {name} collection.")
    clean: list[dict[str, str]] = []
    seen: set[str] = set()
    for record in value:
        if not isinstance(record, dict) or set(record) != fields:
            raise PrivateStateError(f"Invalid {name} record fields.")
        if not all(isinstance(v, str) for v in record.values()):
            raise PrivateStateError(f"Invalid {name} record values.")
        if any(len(v) > MAX_TEXT_CHARS for v in record.values()):
            raise PrivateStateError(f"{name} record field exceeds the size limit.")
        record_id = record["record_id"].strip()
        if not record_id or record_id in seen:
            raise PrivateStateError(f"Invalid or duplicate {name} record ID.")
        if not record["content"].strip() or not record["source"].strip():
            raise PrivateStateError(f"Empty {name} content or source.")
        _utc_datetime(record["created_at"])
        if name == "memory" and record["trust"] != "untrusted":
            raise PrivateStateError("Restored memories must remain untrusted.")
        seen.add(record_id)
        clean.append(dict(record))
    return clean


def _validate_proposals(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list) or len(value) > MAX_RECORDS:
        raise PrivateStateError("Invalid pending proposal collection.")
    clean: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in value:
        if not isinstance(item, dict) or set(item) != PROPOSAL_FIELDS:
            raise PrivateStateError("Invalid pending proposal fields.")
        if not all(isinstance(v, str) for v in item.values()):
            raise PrivateStateError("Invalid pending proposal values.")
        if any(len(v) > MAX_TEXT_CHARS for v in item.values()):
            raise PrivateStateError("Pending proposal field exceeds the size limit.")
        proposal_id = item["proposal_id"].strip()
        author = item["proposed_by"].strip()
        if not proposal_id or not author or not item["lesson"].strip() or not item["category"].strip():
            raise PrivateStateError("Pending proposal identity and content are required.")
        identity = (author, proposal_id)
        if identity in seen:
            raise PrivateStateError("Duplicate pending proposal identity.")
        _utc_datetime(item["created_at"])
        seen.add(identity)
        clean.append(dict(item))
    return clean


def validate_state(state: Any) -> dict[str, Any]:
    """Validate the exact v1 allowlist; reject unknown fields."""
    required = {"schema_version", "owner_id", "generation", "memories", "lessons", "objectives", "pending_proposals"}
    if not isinstance(state, dict) or set(state) != required:
        raise PrivateStateError("Private-state schema fields are invalid.")
    owner_id = state["owner_id"]
    generation = state["generation"]
    if not isinstance(owner_id, str) or not owner_id.strip() or len(owner_id.strip()) > 128:
        raise PrivateStateError("Invalid private-state owner ID.")
    if not isinstance(state["schema_version"], int) or isinstance(state["schema_version"], bool):
        raise PrivateStateError("Unsupported private-state schema.")
    if state["schema_version"] != SCHEMA_VERSION:
        raise PrivateStateError("Unsupported private-state schema.")
    if not isinstance(generation, int) or isinstance(generation, bool) or generation < 0:
        raise PrivateStateError("Invalid private-state generation.")
    return {
        "schema_version": SCHEMA_VERSION,
        "owner_id": owner_id.strip(),
        "generation": generation,
        "memories": _validate_records(state["memories"], MEMORY_FIELDS, "memory"),
        "lessons": _validate_records(state["lessons"], LESSON_FIELDS, "lesson"),
        "objectives": _validate_records(
            state["objectives"], OBJECTIVE_FIELDS, "objective", max_records=MAX_OBJECTIVES
        ),
        "pending_proposals": _validate_proposals(state["pending_proposals"]),
    }


def _key_bytes(key: bytes) -> bytes:
    if not isinstance(key, bytes) or len(key) != KEY_BYTES:
        raise PrivateStateError("Encryption key must be exactly 32 bytes.")
    return key


def encrypt_state(
    state: dict[str, Any],
    *,
    key: bytes,
    key_id: str,
    now: datetime | None = None,
) -> bytes:
    """Return a bounded authenticated envelope; the caller must protect the key."""
    secret = _key_bytes(key)
    if not isinstance(key_id, str) or not KEY_ID_PATTERN.fullmatch(key_id):
        raise PrivateStateError("Invalid encryption key identifier.")
    clean = validate_state(state)
    timestamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    created_at = timestamp.isoformat()
    plaintext = json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(plaintext) > MAX_PLAINTEXT_BYTES:
        raise PrivateStateError("Private-state payload exceeds the size limit.")
    import os
    nonce = os.urandom(NONCE_BYTES)
    header = {
        "format": FORMAT,
        "schema_version": SCHEMA_VERSION,
        "created_at": created_at,
        "key_id": key_id,
        "nonce": base64.b64encode(nonce).decode("ascii"),
    }
    aad = json.dumps(
        {k: header[k] for k in ("format", "schema_version", "created_at", "key_id")},
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    ciphertext = AESGCM(secret).encrypt(nonce, plaintext, aad)
    envelope = {**header, "ciphertext": base64.b64encode(ciphertext).decode("ascii")}
    encoded = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_ENVELOPE_BYTES:
        raise PrivateStateError("Encrypted private-state envelope exceeds the size limit.")
    return encoded


def decrypt_state(
    envelope_bytes: bytes,
    *,
    key: bytes,
    expected_key_id: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Authenticate, check age and bounds, then validate before returning state."""
    secret = _key_bytes(key)
    if not isinstance(expected_key_id, str) or not KEY_ID_PATTERN.fullmatch(expected_key_id):
        raise PrivateStateError("Invalid expected key identifier.")
    if not isinstance(envelope_bytes, bytes) or not envelope_bytes or len(envelope_bytes) > MAX_ENVELOPE_BYTES:
        raise PrivateStateError("Invalid private-state envelope size.")
    try:
        envelope = json.loads(envelope_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise PrivateStateError("Invalid private-state envelope.") from None
    required = {"format", "schema_version", "created_at", "key_id", "nonce", "ciphertext"}
    if not isinstance(envelope, dict) or set(envelope) != required:
        raise PrivateStateError("Invalid private-state envelope fields.")
    if envelope["format"] != FORMAT or envelope["schema_version"] != SCHEMA_VERSION:
        raise PrivateStateError("Unsupported private-state envelope.")
    if envelope["key_id"] != expected_key_id:
        raise PrivateStateError("Private-state key identifier mismatch.")
    created = _utc_datetime(envelope["created_at"])
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if created > current + timedelta(minutes=5) or current - created > MAX_AGE:
        raise PrivateStateError("Private-state envelope is outside the allowed age window.")
    try:
        nonce = base64.b64decode(envelope["nonce"], validate=True)
        ciphertext = base64.b64decode(envelope["ciphertext"], validate=True)
    except (ValueError, TypeError):
        raise PrivateStateError("Invalid private-state encoding.") from None
    if len(nonce) != NONCE_BYTES or not ciphertext or len(ciphertext) > MAX_PLAINTEXT_BYTES + 16:
        raise PrivateStateError("Invalid private-state cryptographic data.")
    aad = json.dumps(
        {k: envelope[k] for k in ("format", "schema_version", "created_at", "key_id")},
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    try:
        plaintext = AESGCM(secret).decrypt(nonce, ciphertext, aad)
    except (InvalidTag, ValueError):
        raise PrivateStateError("Private-state authentication failed.") from None
    if len(plaintext) > MAX_PLAINTEXT_BYTES:
        raise PrivateStateError("Private-state payload exceeds the size limit.")
    try:
        state = json.loads(plaintext.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise PrivateStateError("Invalid decrypted private-state payload.") from None
    return validate_state(state)

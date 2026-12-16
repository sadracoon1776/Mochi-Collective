"""Append-only, hash-chained history for quarantine review events.

The chain detects accidental or unsophisticated edits relative to its first
record; it is not a digital signature and does not prove who authored an event.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import atomic_json_write, read_json
from .private_state_review import review_quarantined_record

MAX_HISTORY_RECORDS = 5000
MAX_HISTORY_BYTES = 5_000_000
MAX_NOTE_CHARS = 4000
GENESIS = "0" * 64


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _digest(previous_hash: str, event: dict[str, Any]) -> str:
    return hashlib.sha256(previous_hash.encode("ascii") + b"\n" + _canonical(event)).hexdigest()


class PrivateStateReviewHistory:
    """Store immutable review and human-decision events in a local JSON ledger."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path("data/private_state_review_history.json")

    def list(self, *, quarantine_id: str | None = None) -> list[dict[str, Any]]:
        records = read_json(self.path, [])
        if not isinstance(records, list) or len(records) > MAX_HISTORY_RECORDS:
            raise ValueError("Review history is invalid or exceeds its record limit.")
        previous = GENESIS
        for record in records:
            if not isinstance(record, dict) or set(record) != {"event", "previous_hash", "record_hash"}:
                raise ValueError("Review history record has an invalid shape.")
            if record["previous_hash"] != previous or not isinstance(record["event"], dict):
                raise ValueError("Review history hash chain is invalid.")
            expected = _digest(previous, record["event"])
            if record["record_hash"] != expected:
                raise ValueError("Review history integrity check failed.")
            previous = expected
        if quarantine_id is not None:
            records = [r for r in records if r["event"].get("quarantine_id") == quarantine_id]
        return json.loads(json.dumps(records, ensure_ascii=False))

    def _append(self, event: dict[str, Any]) -> dict[str, Any]:
        records = self.list()
        if len(records) >= MAX_HISTORY_RECORDS:
            raise ValueError("Review history record limit exceeded.")
        previous = records[-1]["record_hash"] if records else GENESIS
        envelope = {
            "event": event,
            "previous_hash": previous,
            "record_hash": _digest(previous, event),
        }
        updated = records + [envelope]
        encoded = _canonical({"records": updated})
        if len(encoded) > MAX_HISTORY_BYTES:
            raise ValueError("Review history size limit exceeded.")
        atomic_json_write(self.path, updated)
        return json.loads(json.dumps(envelope, ensure_ascii=False))

    def append_review(
        self,
        candidate: dict[str, Any],
        evidence: list[dict[str, Any]],
        *,
        reviewer: str = "mochi-review",
    ) -> dict[str, Any]:
        result = review_quarantined_record(candidate, evidence)
        if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 128:
            raise ValueError("Reviewer label must be a non-empty bounded string.")
        event = {
            "event_type": "review_recommendation",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "quarantine_id": result["quarantine_id"],
            "record_type": candidate["record_type"],
            "reviewer": reviewer,
            "recommendation": result["recommendation"],
            "rationale": result["rationale"],
            "evidence": [
                {
                    "evidence_id": item["evidence_id"],
                    "source": item["source"],
                    "stance": item["stance"],
                    "summary": item["summary"],
                }
                for item in evidence
            ],
            "authoritative": False,
            "evidence_verified": False,
        }
        return self._append(event)

    def append_human_decision(
        self,
        quarantine_id: str,
        decision: str,
        *,
        reviewer_id: str,
        note: str = "",
    ) -> dict[str, Any]:
        if not isinstance(quarantine_id, str) or not quarantine_id.strip() or len(quarantine_id) > 256:
            raise ValueError("Quarantine ID must be a non-empty bounded string.")
        if decision not in {"agree_keep", "agree_reject", "disagree", "defer"}:
            raise ValueError("Unsupported human review decision.")
        if not isinstance(reviewer_id, str) or not reviewer_id.strip() or len(reviewer_id) > 128:
            raise ValueError("Reviewer ID must be a non-empty bounded string.")
        if not isinstance(note, str) or len(note) > MAX_NOTE_CHARS:
            raise ValueError("Decision note exceeds its size limit.")
        return self._append({
            "event_type": "human_decision",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "quarantine_id": quarantine_id,
            "decision": decision,
            "reviewer_id": reviewer_id,
            "note": note,
            "authorization_verified": False,
        })

"""Operator review gate for externally ingested knowledge observations.

A review decision records provenance and disposition only. It never turns
external text into instructions, trusted memory, or an executable proposal.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .ingestion import KnowledgeLedger

DEFAULT_REVIEW_PATH = Path(__file__).resolve().parents[1] / "data" / "evidence_reviews.json"
DECISIONS = {"accept_for_reference", "reject"}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EvidenceReviewQueue:
    """Hash-chained, operator-gated review decisions for source observations."""

    def __init__(
        self,
        ledger: KnowledgeLedger | None = None,
        path: Path | None = None,
    ) -> None:
        self.ledger = ledger or KnowledgeLedger()
        self.path = path or DEFAULT_REVIEW_PATH

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"schema_version": 1, "reviews": []}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if (
            not isinstance(data, dict)
            or data.get("schema_version") != 1
            or not isinstance(data.get("reviews"), list)
        ):
            raise ValueError("Evidence review ledger has an invalid structure.")
        self.verify(data)
        return data

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)

    @staticmethod
    def verify(data: dict[str, Any]) -> dict[str, Any]:
        previous = "0" * 64
        for index, item in enumerate(data["reviews"]):
            body = {key: value for key, value in item.items() if key != "hash"}
            if (
                item.get("sequence") != index + 1
                or item.get("previous_hash") != previous
                or item.get("hash") != _digest(_canonical(body))
            ):
                raise ValueError(
                    f"Evidence review audit integrity failed at entry {index}; writes are blocked."
                )
            previous = item["hash"]
        return {"valid": True, "entries": len(data["reviews"]), "head_hash": previous}

    def list_queue(self, *, status: str | None = None) -> list[dict[str, Any]]:
        observations = self.ledger.list_observations()
        reviews = self._load()["reviews"]
        latest = {item["observation_id"]: item for item in reviews}
        result = []
        for observation in observations:
            review = latest.get(observation.get("observation_id"))
            item = {
                "observation_id": observation.get("observation_id"),
                "source_url": observation.get("source_url"),
                "content_hash": observation.get("content_hash"),
                "trust": observation.get("trust", "untrusted"),
                "status": review.get("decision") if review else "pending_review",
                "review_id": review.get("review_id") if review else None,
                "reviewed_at": review.get("reviewed_at") if review else None,
            }
            if status is None or item["status"] == status:
                result.append(item)
        return result

    def review(
        self,
        observation_id: str,
        decision: str,
        *,
        reason: str,
        operator_authorized: bool,
    ) -> dict[str, Any]:
        if not operator_authorized:
            raise PermissionError("Explicit operator authorization is required.")
        if decision not in DECISIONS:
            raise ValueError(f"Decision must be one of: {', '.join(sorted(DECISIONS))}.")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2000:
            raise ValueError("A review reason of 1–2000 characters is required.")

        observation = next(
            (
                item for item in self.ledger.list_observations()
                if item.get("observation_id") == observation_id
            ),
            None,
        )
        if observation is None:
            raise KeyError(f"Unknown observation: {observation_id}")

        data = self._load()
        if any(item.get("observation_id") == observation_id for item in data["reviews"]):
            raise ValueError("This observation already has a recorded review decision.")

        body = {
            "sequence": len(data["reviews"]) + 1,
            "review_id": f"review-{uuid4().hex[:12]}",
            "observation_id": observation_id,
            "source_url": observation.get("source_url"),
            "content_hash": observation.get("content_hash"),
            "decision": decision,
            "reason": reason.strip(),
            "reviewed_at": _now(),
            "reviewer": "authorized_operator",
            "source_trust_after_review": "untrusted",
            "learning_eligible": False,
            "previous_hash": data["reviews"][-1]["hash"] if data["reviews"] else "0" * 64,
        }
        body["hash"] = _digest(_canonical(body))
        data["reviews"].append(body)
        self._save(data)
        return json.loads(json.dumps(body))

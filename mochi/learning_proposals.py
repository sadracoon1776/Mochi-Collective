"""Evidence-backed learning proposals with an explicit operator approval gate.

This module records proposed knowledge for later manual integration. Approval
never writes memory, changes identity, modifies prompts, or trains model weights.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .evidence_review import EvidenceReviewQueue
from .ingestion import KnowledgeLedger

DEFAULT_PROPOSAL_PATH = Path(__file__).resolve().parents[1] / "data" / "learning_proposals.json"
MAX_PROPOSAL_CHARS = 4000
MAX_RATIONALE_CHARS = 2000
DECISIONS = {"approve_for_manual_use", "reject"}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LearningProposalStore:
    """Append-only proposal and decision log tied to accepted evidence hashes."""

    def __init__(
        self,
        ledger: KnowledgeLedger | None = None,
        reviews: EvidenceReviewQueue | None = None,
        path: Path | None = None,
    ) -> None:
        self.ledger = ledger or KnowledgeLedger()
        self.reviews = reviews or EvidenceReviewQueue(self.ledger)
        self.path = path or DEFAULT_PROPOSAL_PATH

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"schema_version": 1, "events": []}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if (
            not isinstance(data, dict)
            or data.get("schema_version") != 1
            or not isinstance(data.get("events"), list)
        ):
            raise ValueError("Learning proposal log has an invalid structure.")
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
        for index, event in enumerate(data["events"]):
            body = {key: value for key, value in event.items() if key != "hash"}
            if (
                event.get("sequence") != index + 1
                or event.get("previous_hash") != previous
                or event.get("hash") != _hash(_canonical(body))
            ):
                raise ValueError(
                    f"Learning proposal audit integrity failed at event {index}; writes are blocked."
                )
            previous = event["hash"]
        return {"valid": True, "events": len(data["events"]), "head_hash": previous}

    @staticmethod
    def _append(data: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
        body["sequence"] = len(data["events"]) + 1
        body["previous_hash"] = data["events"][-1]["hash"] if data["events"] else "0" * 64
        body["hash"] = _hash(_canonical(body))
        data["events"].append(body)
        return body

    def _current_observation(self, observation_id: str) -> dict[str, Any]:
        observation = next(
            (item for item in self.ledger.list_observations()
             if item.get("observation_id") == observation_id),
            None,
        )
        if observation is None:
            raise KeyError(f"Unknown observation: {observation_id}")
        # A source URL may have newer observations after this one was reviewed.
        # Never create or approve a proposal against a superseded revision.
        latest = [
            item for item in self.ledger.list_observations()
            if item.get("source_url") == observation.get("source_url")
        ]
        if latest and latest[-1].get("observation_id") != observation_id:
            raise ValueError(
                "Evidence has a newer source revision; a fresh review is required."
            )
        return observation

    def create(
        self,
        observation_id: str,
        proposed_knowledge: str,
        *,
        rationale: str,
        operator_authorized: bool,
    ) -> dict[str, Any]:
        if not operator_authorized:
            raise PermissionError("Explicit operator authorization is required.")
        if not isinstance(proposed_knowledge, str) or not proposed_knowledge.strip() or len(proposed_knowledge) > MAX_PROPOSAL_CHARS:
            raise ValueError(f"Proposed knowledge must contain 1–{MAX_PROPOSAL_CHARS} characters.")
        if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > MAX_RATIONALE_CHARS:
            raise ValueError(f"Rationale must contain 1–{MAX_RATIONALE_CHARS} characters.")

        observation = self._current_observation(observation_id)
        review = next(
            (item for item in self.reviews._load()["reviews"]
             if item.get("observation_id") == observation_id),
            None,
        )
        if not review or review.get("decision") != "accept_for_reference":
            raise PermissionError("Only evidence explicitly accepted for reference can support a learning proposal.")
        if review.get("content_hash") != observation.get("content_hash"):
            raise ValueError("Evidence changed after review; a fresh review is required.")
        if observation.get("trust") != "untrusted":
            raise ValueError("Evidence trust state is invalid; proposal creation is blocked.")

        data = self._load()
        proposal_id = f"learn-{uuid4().hex[:12]}"
        event = self._append(data, {
            "event_type": "proposal_created",
            "proposal_id": proposal_id,
            "observation_id": observation_id,
            "source_url": observation.get("source_url"),
            "content_hash": observation.get("content_hash"),
            "review_id": review.get("review_id"),
            "proposed_knowledge": proposed_knowledge.strip(),
            "rationale": rationale.strip(),
            "created_at": _now(),
            "created_by": "authorized_operator",
            "status": "pending_operator_decision",
            "effect": "proposal_only_no_memory_or_model_change",
        })
        self._save(data)
        return json.loads(json.dumps(event))

    def decide(
        self,
        proposal_id: str,
        decision: str,
        *,
        reason: str,
        operator_authorized: bool,
    ) -> dict[str, Any]:
        if not operator_authorized:
            raise PermissionError("Explicit operator authorization is required.")
        if decision not in DECISIONS:
            raise ValueError(f"Decision must be one of: {', '.join(sorted(DECISIONS))}.")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > MAX_RATIONALE_CHARS:
            raise ValueError(f"Decision reason must contain 1–{MAX_RATIONALE_CHARS} characters.")

        data = self._load()
        events = data["events"]
        created = next(
            (item for item in events
             if item.get("event_type") == "proposal_created"
             and item.get("proposal_id") == proposal_id),
            None,
        )
        if created is None:
            raise KeyError(f"Unknown learning proposal: {proposal_id}")
        if any(
            item.get("event_type") == "proposal_decided"
            and item.get("proposal_id") == proposal_id
            for item in events
        ):
            raise ValueError("This learning proposal already has a decision.")

        observation = self._current_observation(created["observation_id"])
        if observation.get("content_hash") != created.get("content_hash"):
            raise ValueError("Evidence changed after proposal creation; decision is blocked.")
        review = next(
            (item for item in self.reviews._load()["reviews"]
             if item.get("review_id") == created.get("review_id")),
            None,
        )
        if not review or review.get("decision") != "accept_for_reference" or review.get("content_hash") != created.get("content_hash"):
            raise ValueError("The proposal's evidence review is no longer valid.")

        event = self._append(data, {
            "event_type": "proposal_decided",
            "proposal_id": proposal_id,
            "decision": decision,
            "reason": reason.strip(),
            "decided_at": _now(),
            "decided_by": "authorized_operator",
            "resulting_status": (
                "approved_for_manual_use" if decision == "approve_for_manual_use"
                else "rejected"
            ),
            "effect": "no_automatic_memory_identity_prompt_or_model_change",
        })
        self._save(data)
        return json.loads(json.dumps(event))

    def list_proposals(self, *, status: str | None = None) -> list[dict[str, Any]]:
        events = self._load()["events"]
        created = {
            item["proposal_id"]: item for item in events
            if item.get("event_type") == "proposal_created"
        }
        decisions = {
            item["proposal_id"]: item for item in events
            if item.get("event_type") == "proposal_decided"
        }
        results = []
        for proposal_id, proposal in created.items():
            decision = decisions.get(proposal_id)
            current_status = (
                decision["resulting_status"] if decision
                else "pending_operator_decision"
            )
            item = dict(proposal)
            item["status"] = current_status
            if decision:
                item["decision"] = decision["decision"]
                item["decision_reason"] = decision["reason"]
                item["decided_at"] = decision["decided_at"]
            if status is None or current_status == status:
                results.append(item)
        return results

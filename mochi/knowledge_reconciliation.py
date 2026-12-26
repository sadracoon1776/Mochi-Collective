"""Operator-curated knowledge claims with evidence provenance.

Only proposals explicitly approved for manual use can be admitted. Reconciliation
reports possible conflicts; it never chooses a winner or silently edits a claim.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data" / "curated_knowledge.json"
NEGATIONS = {"no", "not", "never", "none", "without", "cannot", "can't", "isn't", "aren't", "doesn't", "don't"}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _tokens(value: str) -> set[str]:
    return {
        token.casefold()
        for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9_'-]{2,}", value)
    }


def _possible_conflict(left: str, right: str) -> bool:
    a, b = _tokens(left), _tokens(right)
    a_negated, b_negated = bool(a & NEGATIONS), bool(b & NEGATIONS)
    a -= NEGATIONS
    b -= NEGATIONS
    if len(a) < 3 or len(b) < 3 or a_negated == b_negated:
        return False
    overlap = len(a & b) / min(len(a), len(b))
    return overlap >= 0.6


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class KnowledgeReconciliation:
    """Append-only, provenance-linked store of manually admitted knowledge claims."""

    def __init__(self, proposals: Any, path: Path | None = None) -> None:
        self.proposals = proposals
        self.path = path or DEFAULT_PATH

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"schema_version": 1, "events": []}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if (
            not isinstance(data, dict)
            or data.get("schema_version") != 1
            or not isinstance(data.get("events"), list)
        ):
            raise ValueError("Curated knowledge ledger has an invalid structure.")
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
                or event.get("hash") != _digest(_canonical(body))
            ):
                raise ValueError(
                    f"Curated knowledge integrity failed at event {index}; writes are blocked."
                )
            previous = event["hash"]
        return {"valid": True, "events": len(data["events"]), "head_hash": previous}

    @staticmethod
    def _append(data: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
        body["sequence"] = len(data["events"]) + 1
        body["previous_hash"] = data["events"][-1]["hash"] if data["events"] else "0" * 64
        body["hash"] = _digest(_canonical(body))
        data["events"].append(body)
        return body

    def admit_approved_proposal(
        self, proposal_id: str, *, operator_authorized: bool,
    ) -> dict[str, Any]:
        if not operator_authorized:
            raise PermissionError("Explicit operator authorization is required.")
        proposal = next(
            (item for item in self.proposals.list_proposals()
             if item.get("proposal_id") == proposal_id),
            None,
        )
        if proposal is None:
            raise KeyError(f"Unknown learning proposal: {proposal_id}")
        if proposal.get("status") != "approved_for_manual_use":
            raise PermissionError("Only proposals approved for manual use can be admitted.")
        observation = self.proposals._current_observation(proposal["observation_id"])
        if observation.get("content_hash") != proposal.get("content_hash"):
            raise ValueError("Proposal evidence is no longer current.")
        if observation.get("trust") != "untrusted":
            raise ValueError("Source trust state is invalid; admission is blocked.")
        review = next(
            (item for item in self.proposals.reviews._load()["reviews"]
             if item.get("review_id") == proposal.get("review_id")),
            None,
        )
        if (
            not review
            or review.get("decision") != "accept_for_reference"
            or review.get("content_hash") != proposal.get("content_hash")
        ):
            raise ValueError("Proposal evidence review is no longer valid.")

        data = self._load()
        if any(
            item.get("event_type") == "claim_admitted"
            and item.get("proposal_id") == proposal_id
            for item in data["events"]
        ):
            raise ValueError("This proposal has already been admitted.")
        event = self._append(data, {
            "event_type": "claim_admitted",
            "claim_id": f"claim-{_digest(proposal_id)[:12]}",
            "proposal_id": proposal_id,
            "statement": proposal["proposed_knowledge"],
            "source_url": proposal.get("source_url"),
            "observation_id": proposal.get("observation_id"),
            "content_hash": proposal.get("content_hash"),
            "review_id": proposal.get("review_id"),
            "admitted_at": _now(),
            "admitted_by": "authorized_operator",
            "status": "curated_unverified",
            "effect": "curated_reference_only_no_memory_or_model_change",
        })
        self._save(data)
        return json.loads(json.dumps(event))

    def list_claims(self) -> list[dict[str, Any]]:
        events = self._load()["events"]
        return [
            json.loads(json.dumps(item))
            for item in events if item.get("event_type") == "claim_admitted"
        ]

    def reconcile(self) -> dict[str, Any]:
        """Return possible pairwise conflicts; never modify claim status."""
        claims = self.list_claims()
        conflicts = []
        for index, left in enumerate(claims):
            for right in claims[index + 1:]:
                if _possible_conflict(left["statement"], right["statement"]):
                    conflicts.append({
                        "left_claim_id": left["claim_id"],
                        "right_claim_id": right["claim_id"],
                        "left_statement": left["statement"],
                        "right_statement": right["statement"],
                        "status": "possible_conflict_requires_human_review",
                        "resolution": None,
                    })
        return {
            "claims_reviewed": len(claims),
            "possible_conflicts": conflicts,
            "automatic_resolutions": 0,
        }

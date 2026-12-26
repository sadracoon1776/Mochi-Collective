"""Explainable, provenance-based confidence assessments for curated claims.

This module reports evidence coverage, source independence, conflicts and age.
It does not assign truth, infer publisher reputation, or change stored knowledge.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

from .knowledge_reconciliation import _possible_conflict

DEFAULT_MAX_AGE_DAYS = 365


def _parse_time(value: str | None) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _source_origin(url: str | None) -> str | None:
    if not isinstance(url, str):
        return None
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").casefold().rstrip(".")
        if parsed.scheme not in {"http", "https"} or not host:
            return None
        # Conservative independence rule: exact hostname only. Related
        # subdomains are not assumed independent or merged automatically.
        return host
    except ValueError:
        return None


class KnowledgeConfidence:
    """Read-only assessment of curated claims against current reviewed sources."""

    def __init__(
        self, reconciliation: Any, ledger: Any, reviews: Any,
        *, max_age_days: int = DEFAULT_MAX_AGE_DAYS,
        clock: Any | None = None,
    ) -> None:
        if not isinstance(max_age_days, int) or isinstance(max_age_days, bool) or max_age_days < 1:
            raise ValueError("max_age_days must be a positive integer.")
        self.reconciliation = reconciliation
        self.ledger = ledger
        self.reviews = reviews
        self.max_age_days = max_age_days
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def _evidence(self, claim: dict[str, Any]) -> dict[str, Any]:
        observation_id = claim.get("observation_id")
        observation = next(
            (item for item in self.ledger.list_observations()
             if item.get("observation_id") == observation_id),
            None,
        )
        if observation is None:
            return {"valid": False, "reason": "source_observation_missing"}
        if observation.get("content_hash") != claim.get("content_hash"):
            return {"valid": False, "reason": "source_content_changed"}
        observations = self.ledger.list_observations(source_url=claim.get("source_url"))
        if not observations or observations[-1].get("observation_id") != observation_id:
            return {"valid": False, "reason": "source_revision_superseded"}
        review = next(
            (item for item in self.reviews.list_queue(status="accept_for_reference")
             if item.get("observation_id") == observation_id
             and item.get("content_hash") == claim.get("content_hash")),
            None,
        )
        if review is None:
            return {"valid": False, "reason": "no_current_accepted_review"}
        return {
            "valid": True,
            "source_url": observation.get("source_url"),
            "source_origin": _source_origin(observation.get("source_url")),
            "fetched_at": observation.get("fetched_at"),
            "review_id": review.get("review_id"),
            "reviewed_at": review.get("reviewed_at"),
        }

    def assess(self, claim_id: str) -> dict[str, Any]:
        claims = self.reconciliation.list_claims()
        claim = next((item for item in claims if item.get("claim_id") == claim_id), None)
        if claim is None:
            raise KeyError(f"Unknown curated claim: {claim_id}")
        return self._assess_claim(claim, claims)

    def assess_all(self) -> list[dict[str, Any]]:
        claims = self.reconciliation.list_claims()
        return [self._assess_claim(claim, claims) for claim in claims]

    def _assess_claim(
        self, claim: dict[str, Any], claims: list[dict[str, Any]],
    ) -> dict[str, Any]:
        now = self.clock()
        evidence = self._evidence(claim)
        if not evidence["valid"]:
            return {
                "claim_id": claim["claim_id"],
                "statement": claim["statement"],
                "confidence_status": "never_verified",
                "source_count": 0,
                "independent_source_count": 0,
                "sources": [],
                "conflicts_with": [],
                "reason": evidence["reason"],
                "reliability_note": "No current, hash-matched, accepted source review is available.",
                "effect": "assessment_only_no_knowledge_or_memory_change",
            }

        # A claim may acquire additional independent support when separately
        # admitted claims have the exact same normalized statement.
        def normalize(value: str) -> str:
            return " ".join(value.casefold().split()).strip(" .!?")
        related = [
            item for item in claims
            if normalize(item.get("statement", "")) == normalize(claim.get("statement", ""))
        ]
        sources = []
        seen_observations = set()
        for item in related:
            if item.get("observation_id") in seen_observations:
                continue
            seen_observations.add(item.get("observation_id"))
            detail = self._evidence(item)
            if detail["valid"]:
                sources.append({
                    "source_url": detail["source_url"],
                    "origin": detail["source_origin"],
                    "observation_id": item.get("observation_id"),
                    "fetched_at": detail["fetched_at"],
                    "review_id": detail["review_id"],
                })
        origins = {item["origin"] for item in sources if item.get("origin")}
        fetched_dates = [_parse_time(item.get("fetched_at")) for item in sources]
        valid_dates = [item for item in fetched_dates if item is not None]
        newest = max(valid_dates) if valid_dates else None
        age_days = max(0, int((now - newest).total_seconds() // 86400)) if newest else None
        outdated = age_days is None or now - newest > timedelta(days=self.max_age_days)

        conflicts = []
        for other in claims:
            if other["claim_id"] == claim["claim_id"]:
                continue
            # Stale or otherwise invalid evidence must not be presented as an
            # active conflicting source.
            if not self._evidence(other)["valid"]:
                continue
            if _possible_conflict(claim["statement"], other["statement"]):
                conflicts.append(other["claim_id"])

        if conflicts:
            status = "conflicting_sources"
            reason = "A separately curated claim may contradict this statement; the heuristic requires human review."
        elif outdated:
            status = "outdated"
            reason = f"Newest usable source is older than {self.max_age_days} days or has no valid fetch date."
        elif len(origins) >= 2:
            status = "multiple_independent_sources"
            reason = "Exact matching claims have current accepted evidence from multiple distinct hostnames."
        else:
            status = "single_source"
            reason = "One distinct hostname currently supports this curated statement."

        return {
            "claim_id": claim["claim_id"],
            "statement": claim["statement"],
            "confidence_status": status,
            "source_count": len(sources),
            "independent_source_count": len(origins),
            "sources": sources,
            "conflicts_with": conflicts,
            "has_conflicts": bool(conflicts),
            "is_outdated": outdated,
            "newest_source_age_days": age_days,
            "max_age_days": self.max_age_days,
            "reason": reason,
            "reliability_note": (
                "Source review confirms suitability as reference material, not factual truth. "
                "Hostname diversity is a limited independence signal, not a publisher reputation score."
            ),
            "effect": "assessment_only_no_knowledge_or_memory_change",
        }

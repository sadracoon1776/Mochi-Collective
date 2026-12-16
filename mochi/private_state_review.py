"""Evidence-based, non-authoritative review of quarantined private-state records.

This module produces recommendations only. It never edits the quarantine inbox,
accepts lessons, or activates objectives. Evidence assessments are supplied by
the caller and are not independently verified here.
"""
from __future__ import annotations

from typing import Any

MAX_EVIDENCE_ITEMS = 100
MAX_EVIDENCE_TEXT = 2000


def review_quarantined_record(
    candidate: dict[str, Any],
    evidence: list[dict[str, Any]],
) -> dict[str, Any]:
    """Recommend a review disposition without changing candidate state.

    Evidence entries require: evidence_id, source, stance (support/contradict),
    and summary. The caller is responsible for verifying evidence provenance.
    """
    if not isinstance(candidate, dict):
        raise TypeError("Candidate must be an object.")
    if candidate.get("status") != "untrusted_quarantined":
        raise ValueError("Only quarantined candidates can be reviewed.")
    if candidate.get("trust") != "untrusted":
        raise ValueError("Candidate must remain untrusted.")
    if candidate.get("record_type") not in {"lesson", "objective"}:
        raise ValueError("Unsupported quarantine record type.")
    quarantine_id = candidate.get("quarantine_id")
    if not isinstance(quarantine_id, str) or not quarantine_id.strip():
        raise ValueError("Candidate quarantine ID is required.")
    if not isinstance(evidence, list) or len(evidence) > MAX_EVIDENCE_ITEMS:
        raise ValueError("Evidence must be a bounded list.")

    seen: set[str] = set()
    support: list[str] = []
    contradict: list[str] = []
    for item in evidence:
        if not isinstance(item, dict):
            raise TypeError("Each evidence item must be an object.")
        evidence_id = item.get("evidence_id")
        source = item.get("source")
        summary = item.get("summary")
        stance = item.get("stance")
        for value, label, limit in (
            (evidence_id, "Evidence ID", 128),
            (source, "Evidence source", 256),
            (summary, "Evidence summary", MAX_EVIDENCE_TEXT),
        ):
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError(f"{label} must be a non-empty bounded string.")
        if evidence_id in seen:
            raise ValueError("Evidence IDs must be unique.")
        seen.add(evidence_id)
        if stance not in {"support", "contradict"}:
            raise ValueError("Evidence stance must be support or contradict.")
        (support if stance == "support" else contradict).append(evidence_id)

    if support and contradict:
        recommendation = "conflicting_evidence"
        rationale = "Supplied evidence points in both directions; obtain independent review."
    elif support:
        recommendation = "keep_candidate"
        rationale = "Supplied evidence supports retaining this candidate for human review."
    elif contradict:
        recommendation = "reject_candidate"
        rationale = "Supplied evidence contradicts this candidate; request human review before rejection."
    else:
        recommendation = "needs_more_evidence"
        rationale = "No supporting or contradicting evidence was supplied."

    return {
        "quarantine_id": quarantine_id,
        "recommendation": recommendation,
        "supporting_evidence_ids": support,
        "contradicting_evidence_ids": contradict,
        "rationale": rationale,
        "candidate_status_unchanged": True,
        "candidate_trust_unchanged": "untrusted",
        "authoritative": False,
        "evidence_verified": False,
    }

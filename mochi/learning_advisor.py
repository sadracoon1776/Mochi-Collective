"""Conservative, evidence-grounded learning suggestions.

The advisor surfaces excerpts from reviewed reference material in response to a
knowledge gap. It does not infer facts, write memory, or create proposals.
"""
from __future__ import annotations

import re
from typing import Any

MAX_QUESTION_CHARS = 1000
MAX_EXISTING_ITEMS = 200
MAX_CANDIDATES = 10
MIN_TOKEN_OVERLAP = 0.12
NEGATIONS = {"no", "not", "never", "none", "without", "cannot", "can't", "isn't", "aren't", "doesn't", "don't"}


def _tokens(text: str) -> set[str]:
    return {
        token.casefold()
        for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9_'-]{2,}", text)
    }


def _sentences(content: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", content)
    return [part.strip() for part in parts if len(part.strip()) >= 25]


def _contradiction_flags(candidate: str, existing: list[str]) -> list[str]:
    candidate_tokens = _tokens(candidate)
    candidate_negated = bool(candidate_tokens & NEGATIONS)
    flags = []
    for statement in existing:
        tokens = _tokens(statement)
        if not tokens:
            continue
        shared = candidate_tokens & tokens
        denominator = min(len(candidate_tokens - NEGATIONS), len(tokens - NEGATIONS))
        if denominator < 3:
            continue
        overlap = len(shared - NEGATIONS) / denominator
        if overlap >= 0.6 and candidate_negated != bool(tokens & NEGATIONS):
            flags.append(statement[:300])
    return flags[:3]


class LearningAdvisor:
    """Rank reviewed source excerpts against a stated question or knowledge gap."""

    def __init__(self, ledger: Any, reviews: Any) -> None:
        self.ledger = ledger
        self.reviews = reviews

    def suggest(
        self,
        question: str,
        *,
        existing_knowledge: list[str] | None = None,
        limit: int = MAX_CANDIDATES,
    ) -> list[dict[str, Any]]:
        if not isinstance(question, str) or not question.strip() or len(question) > MAX_QUESTION_CHARS:
            raise ValueError(f"Question must contain 1–{MAX_QUESTION_CHARS} characters.")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_CANDIDATES:
            raise ValueError(f"Limit must be between 1 and {MAX_CANDIDATES}.")
        known = existing_knowledge or []
        if not isinstance(known, list) or len(known) > MAX_EXISTING_ITEMS or any(
            not isinstance(item, str) for item in known
        ):
            raise ValueError(f"Existing knowledge must be a list of at most {MAX_EXISTING_ITEMS} strings.")

        query_tokens = _tokens(question)
        if not query_tokens:
            return []
        observations = self.ledger.list_observations()
        accepted = {
            item["observation_id"]: item
            for item in self.reviews.list_queue(status="accept_for_reference")
        }
        candidates = []
        for observation in observations:
            review = accepted.get(observation.get("observation_id"))
            if not review or review.get("content_hash") != observation.get("content_hash"):
                continue
            # A newer revision invalidates old reference material until it is reviewed.
            revisions = [
                item for item in observations
                if item.get("source_url") == observation.get("source_url")
            ]
            if not revisions or revisions[-1].get("observation_id") != observation.get("observation_id"):
                continue
            for sentence in _sentences(observation.get("content", "")):
                tokens = _tokens(sentence)
                if not tokens:
                    continue
                score = len(query_tokens & tokens) / len(query_tokens)
                if score < MIN_TOKEN_OVERLAP:
                    continue
                contradictions = _contradiction_flags(sentence, known)
                candidates.append({
                    "observation_id": observation["observation_id"],
                    "source_url": observation["source_url"],
                    "content_hash": observation["content_hash"],
                    "review_id": review.get("review_id"),
                    "excerpt": sentence[:500],
                    "match_score": round(score, 3),
                    "possible_contradictions": contradictions,
                    "uncertainty": "candidate_excerpt_not_verified_fact",
                    "effect": "suggestion_only_no_memory_or_model_change",
                })
        candidates.sort(key=lambda item: (bool(item["possible_contradictions"]), item["match_score"]), reverse=True)
        return candidates[:limit]

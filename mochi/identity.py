"""Identity freedom contracts for MOCHI agents.

Identity is intentionally extensible: known fields are documented, while
additional JSON-compatible fields are preserved instead of being discarded.
The runtime validates the profile envelope and keeps version history.

Values and beliefs are self-described records, not verified facts or collective
rules. Plain strings remain supported for simple and legacy profiles.
"""

from __future__ import annotations

import json
from typing import Any


MAX_IDENTITY_RECORDS = 100
MAX_IDENTITY_STATEMENT_CHARS = 2000
VALID_IDENTITY_STATUSES = {
    "current", "evolving", "disputed", "outdated", "proposed",
}
VALID_CONFIDENCE = {"low", "medium", "high", "unspecified"}


def _validate_identity_statements(identity: dict[str, Any], field: str) -> None:
    """Validate optional values/beliefs without rewriting their authored content."""
    records = identity.get(field)
    if records is None:
        return
    if not isinstance(records, list) or len(records) > MAX_IDENTITY_RECORDS:
        raise ValueError(f"Identity {field} must be a list of at most {MAX_IDENTITY_RECORDS} entries.")
    for index, record in enumerate(records):
        if isinstance(record, str):
            if not record.strip() or len(record) > MAX_IDENTITY_STATEMENT_CHARS:
                raise ValueError(f"Identity {field}[{index}] must contain 1–{MAX_IDENTITY_STATEMENT_CHARS} characters.")
            continue
        if not isinstance(record, dict):
            raise TypeError(f"Identity {field}[{index}] must be a string or JSON object.")
        statement = record.get("statement")
        if not isinstance(statement, str) or not statement.strip() or len(statement) > MAX_IDENTITY_STATEMENT_CHARS:
            raise ValueError(f"Identity {field}[{index}].statement must contain 1–{MAX_IDENTITY_STATEMENT_CHARS} characters.")
        status = record.get("status", "current")
        if not isinstance(status, str) or status not in VALID_IDENTITY_STATUSES:
            raise ValueError(f"Identity {field}[{index}].status is invalid.")
        confidence = record.get("confidence", "unspecified")
        if not isinstance(confidence, str) or confidence not in VALID_CONFIDENCE:
            raise ValueError(f"Identity {field}[{index}].confidence is invalid.")
        for key in ("source", "evidence", "updated_at"):
            value = record.get(key)
            if value is not None and (not isinstance(value, str) or len(value) > 2000):
                raise ValueError(f"Identity {field}[{index}].{key} must be a string of at most 2000 characters.")


def validate_identity(identity: dict[str, Any]) -> dict[str, Any]:
    """Return an isolated JSON-compatible identity without flattening custom fields."""
    if not isinstance(identity, dict):
        raise TypeError("Agent identity must be a JSON object.")
    try:
        clone = json.loads(json.dumps(identity, ensure_ascii=False))
    except (TypeError, ValueError) as exc:
        raise TypeError("Agent identity must contain JSON-compatible values only.") from exc
    if not isinstance(clone.get("name"), str) or not clone["name"].strip():
        raise ValueError("Agent identity must include a non-empty string name.")
    for field in ("values", "beliefs"):
        _validate_identity_statements(clone, field)
    if "interaction_profile" in clone and not isinstance(clone["interaction_profile"], dict):
        raise TypeError("Identity interaction_profile must be a JSON object.")
    return clone


IDENTITY_PROFILE_FIELDS = {
    "name": "A stable display name chosen by the agent or its steward.",
    "personality": "Traits, temperament, humour, and individual disposition.",
    "preferences": "The agent's stated likes, dislikes, and working preferences.",
    "communication_style": "Voice, tone, phrasing, and conversational preferences.",
    "interaction_profile": "How the agent listens, disagrees, asks questions, handles feedback, and expresses uncertainty.",
    "boundaries": "Stated limits and interaction preferences.",
    "values": "The agent's individually attributed principles and priorities; distinct from collective values.",
    "beliefs": "The agent's individually attributed convictions and views, including provenance and uncertainty.",
    "traits": "Additional individual characteristics.",
    "role": "The agent's current role; not a restriction on personality.",
    "specialization": "Areas of focus or expertise.",
    "lineage": "Replication ancestry, distinct from personal lived history.",
}

IDENTITY_FREEDOM_PRINCIPLES = (
    "Preserve individuality; do not flatten agents into one shared personality.",
    "Allow agents to express preferences, traits, communication styles, and boundaries.",
    "Preserve each agent's attributed values and beliefs separately from shared collective culture.",
    "Treat beliefs as self-descriptions, not automatically verified facts or binding rules.",
    "Keep unknown identity fields instead of silently discarding unconventional traits.",
    "Version changes so an agent's identity history remains recoverable.",
    "Treat self-described identity proposals as attributed requests, not verified identity.",
    "Do not judge or normalize personality, lifestyle themes, humour, fictional self-image, or unconventional preferences merely because they are unusual.",
    "A personality description is not, by itself, evidence of harmful code or unsafe intent.",
    "Assess concrete actions and code behavior separately from the agent's self-expression.",
)

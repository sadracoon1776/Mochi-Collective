"""Per-agent affective state tracking.

This module stores explicit, contextual emotion signals. It does not infer
feelings from task telemetry or claim subjective experience.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any
from uuid import uuid4

from .core import DATA_DIR, atomic_json_write, read_json, utc_now


EMOTION_VERSION = 1
MAX_EMOTION_EVENTS = 100
EMOTIONS = {
    "happy", "sad", "angry", "anxious", "afraid", "frustrated",
    "excited", "lonely", "affectionate", "caring", "curious",
    "surprised", "awe", "proud", "satisfied", "guilty", "regretful",
    "hopeful", "calm", "content", "overwhelmed", "embarrassed",
    "jealous", "disgusted", "bored", "confused", "grateful",
    "playful", "nostalgic", "disappointed", "relieved", "determined",
}


class EmotionStore:
    """Persist explicit emotion signals separately for each agent.

    Intensities are normalized to [0.0, 1.0]. None means unknown or
    unreported; zero means explicitly absent at the latest update.
    Updates are partial, so unmentioned emotions retain their prior value.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DATA_DIR / "emotions.json"

    def _read_records(self) -> dict[str, Any]:
        records = read_json(self.path, {})
        if not isinstance(records, dict):
            raise ValueError("Emotion store must be a JSON object.")
        return records

    @staticmethod
    def _validate_agent_id(agent_id: str) -> str:
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")
        return agent_id.strip()

    @staticmethod
    def _validate_levels(levels: dict[str, Any]) -> dict[str, float]:
        if not isinstance(levels, dict) or not levels:
            raise ValueError("At least one emotion intensity is required.")
        normalized: dict[str, float] = {}
        for name, value in levels.items():
            if name not in EMOTIONS:
                raise ValueError(f"Unknown emotion: {name}")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} intensity must be a number from 0.0 to 1.0.")
            number = float(value)
            if not math.isfinite(number) or not 0.0 <= number <= 1.0:
                raise ValueError(f"{name} intensity must be finite and from 0.0 to 1.0.")
            normalized[name] = round(number, 4)
        return normalized

    @staticmethod
    def _empty_record(agent_id: str) -> dict[str, Any]:
        return {
            "schema_version": EMOTION_VERSION,
            "agent_id": agent_id,
            "intensities": {name: None for name in sorted(EMOTIONS)},
            "history": [],
            "updated_at": None,
            "is_subjective_experience_claim": False,
        }

    def read(self, agent_id: str) -> dict[str, Any]:
        """Return one agent's affective state; unknown values remain None."""
        owner = self._validate_agent_id(agent_id)
        record = self._read_records().get(owner)
        if record is None:
            return self._empty_record(owner)
        if (
            not isinstance(record, dict)
            or record.get("schema_version") != EMOTION_VERSION
            or not isinstance(record.get("intensities"), dict)
            or not isinstance(record.get("history"), list)
        ):
            raise ValueError(f"Unsupported or invalid emotion record for {owner}.")
        expected = set(EMOTIONS)
        if set(record["intensities"]) != expected:
            raise ValueError(f"Invalid emotion dimensions for {owner}.")
        return {
            "schema_version": EMOTION_VERSION,
            "agent_id": owner,
            "intensities": dict(record["intensities"]),
            "history": list(record["history"]),
            "updated_at": record.get("updated_at"),
            "is_subjective_experience_claim": False,
        }

    def update(
        self,
        agent_id: str,
        intensities: dict[str, Any],
        *,
        source: str,
        rationale: str,
    ) -> dict[str, Any]:
        """Apply explicit emotion signals and append their provenance event."""
        owner = self._validate_agent_id(agent_id)
        if not isinstance(source, str) or not source.strip():
            raise ValueError("An emotion source is required.")
        if not isinstance(rationale, str) or not rationale.strip():
            raise ValueError("A rationale is required.")
        normalized = self._validate_levels(intensities)

        records = self._read_records()
        existing = records.get(owner)
        if existing is None:
            record = self._empty_record(owner)
        else:
            if (
                not isinstance(existing, dict)
                or existing.get("schema_version") != EMOTION_VERSION
                or not isinstance(existing.get("intensities"), dict)
                or not isinstance(existing.get("history"), list)
            ):
                raise ValueError(f"Unsupported or invalid emotion record for {owner}.")
            record = {
                "schema_version": EMOTION_VERSION,
                "agent_id": owner,
                "intensities": dict(existing["intensities"]),
                "history": list(existing["history"]),
                "updated_at": existing.get("updated_at"),
                "is_subjective_experience_claim": False,
            }

        record["intensities"].update(normalized)
        timestamp = utc_now()
        record["history"].append({
            "event_id": f"emotion-{uuid4().hex}",
            "timestamp": timestamp,
            "source": source.strip(),
            "rationale": rationale.strip(),
            "changes": normalized,
        })
        record["history"] = record["history"][-MAX_EMOTION_EVENTS:]
        record["updated_at"] = timestamp
        records[owner] = record
        atomic_json_write(self.path, records)
        return self.read(owner)

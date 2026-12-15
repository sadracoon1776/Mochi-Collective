"""Per-agent functional state tracking.

These values describe operational estimates, not emotions or subjective experience.
All measurements are normalized to [0.0, 1.0]. Unknown values remain None.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from .core import DATA_DIR, atomic_json_write, read_json, utc_now


STATE_VERSION = 1
STATE_DIMENSIONS = {
    "curiosity": "priority for seeking relevant information or exploring a question",
    "uncertainty": "amount of unresolved ambiguity or missing evidence",
    "confidence": "support available for the current working conclusion",
    "cognitive_load": "estimated demand placed on available processing resources",
    "focus": "degree to which attention is aligned with the current task",
    "readiness": "estimated readiness to proceed with the next bounded step",
}


class InternalStateStore:
    """Persist functional state estimates independently for each agent."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DATA_DIR / "internal_state.json"

    def _read_records(self) -> dict[str, Any]:
        records = read_json(self.path, {})
        if not isinstance(records, dict):
            raise ValueError("Internal state store must be a JSON object.")
        return records

    @staticmethod
    def _validate_agent_id(agent_id: str) -> str:
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")
        return agent_id.strip()

    @staticmethod
    def _validate_measurements(measurements: dict[str, Any]) -> dict[str, float]:
        if not measurements:
            raise ValueError("At least one state measurement is required.")

        normalized: dict[str, float] = {}
        for name, value in measurements.items():
            if name not in STATE_DIMENSIONS:
                raise ValueError(f"Unknown internal state dimension: {name}")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be a number between 0.0 and 1.0.")
            number = float(value)
            if not math.isfinite(number) or not 0.0 <= number <= 1.0:
                raise ValueError(f"{name} must be finite and between 0.0 and 1.0.")
            normalized[name] = number
        return normalized

    def read(self, agent_id: str) -> dict[str, Any]:
        """Return one agent's current state; absent measurements stay unknown."""
        owner = self._validate_agent_id(agent_id)
        records = self._read_records()
        record = records.get(owner)
        if record is None:
            return {
                "schema_version": STATE_VERSION,
                "agent_id": owner,
                "dimensions": dict(STATE_DIMENSIONS),
                "values": {name: None for name in STATE_DIMENSIONS},
                "source": None,
                "rationale": "",
                "updated_at": None,
            }
        if not isinstance(record, dict) or record.get("schema_version") != STATE_VERSION:
            raise ValueError(f"Unsupported or invalid internal state record for {owner}.")
        return {
            "schema_version": STATE_VERSION,
            "agent_id": owner,
            "dimensions": dict(STATE_DIMENSIONS),
            "values": dict(record["values"]),
            "source": record.get("source"),
            "rationale": record.get("rationale", ""),
            "updated_at": record.get("updated_at"),
        }

    def update(
        self,
        agent_id: str,
        measurements: dict[str, Any],
        *,
        source: str,
        rationale: str = "",
    ) -> dict[str, Any]:
        """Update selected dimensions while preserving all other measurements."""
        owner = self._validate_agent_id(agent_id)
        if not isinstance(source, str) or not source.strip():
            raise ValueError("A measurement source is required.")
        if not isinstance(rationale, str):
            raise TypeError("Rationale must be text.")

        normalized = self._validate_measurements(measurements)
        records = self._read_records()
        existing = records.get(owner)
        if existing is None:
            values = {name: None for name in STATE_DIMENSIONS}
        else:
            if not isinstance(existing, dict) or existing.get("schema_version") != STATE_VERSION:
                raise ValueError(f"Unsupported or invalid internal state record for {owner}.")
            values = dict(existing["values"])

        values.update(normalized)
        record = {
            "schema_version": STATE_VERSION,
            "values": values,
            "source": source.strip(),
            "rationale": rationale.strip(),
            "updated_at": utc_now(),
        }
        records[owner] = record
        atomic_json_write(self.path, records)
        return self.read(owner)

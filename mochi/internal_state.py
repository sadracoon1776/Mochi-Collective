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


class InternalStateEstimator:
    """Derive transparent state estimates from explicit task telemetry.

    This estimator does not inspect model thoughts or infer subjective feelings.
    Callers must supply every input so missing telemetry is never silently
    replaced with an invented default.
    """

    SOURCE = "task_telemetry_v1"
    REQUIRED_INPUTS = {
        "unanswered_questions",
        "missing_evidence",
        "conflicting_evidence",
        "evidence_quality",
        "active_tasks",
        "pending_subtasks",
        "context_load",
        "objective_alignment",
        "blocked_dependencies",
    }

    @staticmethod
    def _count(name: str, value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer.")
        return value

    @staticmethod
    def _ratio(name: str, value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a number between 0.0 and 1.0.")
        result = float(value)
        if not math.isfinite(result) or not 0.0 <= result <= 1.0:
            raise ValueError(f"{name} must be finite and between 0.0 and 1.0.")
        return result

    @staticmethod
    def _clamp(value: float) -> float:
        return round(max(0.0, min(1.0, value)), 4)

    def estimate(self, telemetry: dict[str, Any]) -> dict[str, Any]:
        """Return state values and their explicit, inspectable derivation."""
        if not isinstance(telemetry, dict):
            raise TypeError("Telemetry must be a JSON object.")
        missing = self.REQUIRED_INPUTS.difference(telemetry)
        extra = set(telemetry).difference(self.REQUIRED_INPUTS)
        if missing:
            raise ValueError(f"Missing telemetry inputs: {sorted(missing)}")
        if extra:
            raise ValueError(f"Unknown telemetry inputs: {sorted(extra)}")

        unanswered = self._count("unanswered_questions", telemetry["unanswered_questions"])
        missing_evidence = self._count("missing_evidence", telemetry["missing_evidence"])
        conflicts = self._count("conflicting_evidence", telemetry["conflicting_evidence"])
        active_tasks = self._count("active_tasks", telemetry["active_tasks"])
        pending_subtasks = self._count("pending_subtasks", telemetry["pending_subtasks"])
        blocked = self._count("blocked_dependencies", telemetry["blocked_dependencies"])
        evidence_quality = self._ratio("evidence_quality", telemetry["evidence_quality"])
        context_load = self._ratio("context_load", telemetry["context_load"])
        alignment = self._ratio("objective_alignment", telemetry["objective_alignment"])

        question_pressure = min(1.0, unanswered / 5.0)
        missing_pressure = min(1.0, missing_evidence / 5.0)
        conflict_pressure = min(1.0, conflicts / 3.0)
        uncertainty = self._clamp(
            0.45 * missing_pressure
            + 0.35 * conflict_pressure
            + 0.20 * (1.0 - evidence_quality)
        )
        confidence = self._clamp(evidence_quality * (1.0 - 0.6 * uncertainty))
        cognitive_load = self._clamp(
            0.40 * min(1.0, active_tasks / 5.0)
            + 0.30 * min(1.0, pending_subtasks / 10.0)
            + 0.30 * context_load
        )
        readiness = self._clamp(
            (0.40 * confidence + 0.30 * alignment + 0.30 * (1.0 - cognitive_load))
            * (0.5 if blocked else 1.0)
        )

        values = {
            "curiosity": self._clamp(question_pressure),
            "uncertainty": uncertainty,
            "confidence": confidence,
            "cognitive_load": cognitive_load,
            "focus": self._clamp(alignment),
            "readiness": readiness,
        }
        rationale = {
            "curiosity": "Based on unanswered question count, capped at five.",
            "uncertainty": "Weighted from missing evidence, conflicting evidence, and inverse evidence quality.",
            "confidence": "Evidence quality reduced by the estimated uncertainty.",
            "cognitive_load": "Weighted from active tasks, pending subtasks, and context load.",
            "focus": "Uses the supplied objective-alignment estimate directly.",
            "readiness": "Combines confidence, objective alignment, and available capacity; blocked dependencies halve readiness.",
        }
        return {
            "source": self.SOURCE,
            "values": values,
            "rationale": rationale,
            "telemetry": dict(telemetry),
            "is_subjective_experience_claim": False,
        }


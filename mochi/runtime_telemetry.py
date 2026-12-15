"""In-memory, privacy-minimal telemetry for runtime task lifecycle events.

Only counts and input lengths are retained; task content is never stored.
These observations are operational telemetry, not evidence of subjective experience.
"""

from __future__ import annotations

from datetime import datetime, timezone
from threading import RLock
from typing import Any


class RuntimeTelemetryCollector:
    """Track task lifecycle counters independently for each agent."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._agents: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _agent_id(agent_id: str) -> str:
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")
        return agent_id.strip()

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _record(self, agent_id: str) -> dict[str, Any]:
        return self._agents.setdefault(agent_id, {
            "active_tasks": 0,
            "started_tasks": 0,
            "completed_tasks": 0,
            "failed_tasks": 0,
            "total_input_characters": 0,
            "last_input_characters": None,
            "max_concurrent_tasks": 0,
            "last_event_at": None,
        })

    def task_started(self, agent_id: str, input_characters: int) -> dict[str, Any]:
        owner = self._agent_id(agent_id)
        if isinstance(input_characters, bool) or not isinstance(input_characters, int) or input_characters < 0:
            raise ValueError("Input character count must be a non-negative integer.")
        with self._lock:
            record = self._record(owner)
            record["active_tasks"] += 1
            record["started_tasks"] += 1
            record["total_input_characters"] += input_characters
            record["last_input_characters"] = input_characters
            record["max_concurrent_tasks"] = max(
                record["max_concurrent_tasks"], record["active_tasks"]
            )
            record["last_event_at"] = self._timestamp()
            return dict(record)

    def task_finished(self, agent_id: str, *, outcome: str) -> dict[str, Any]:
        owner = self._agent_id(agent_id)
        if outcome not in {"completed", "failed"}:
            raise ValueError("Outcome must be 'completed' or 'failed'.")
        with self._lock:
            record = self._record(owner)
            if record["active_tasks"] <= 0:
                raise ValueError("No active task exists for this agent.")
            record["active_tasks"] -= 1
            record[f"{outcome}_tasks"] += 1
            record["last_event_at"] = self._timestamp()
            return dict(record)

    def snapshot(self, agent_id: str) -> dict[str, Any]:
        owner = self._agent_id(agent_id)
        with self._lock:
            record = self._agents.get(owner)
            if record is None:
                return {
                    "active_tasks": 0,
                    "started_tasks": 0,
                    "completed_tasks": 0,
                    "failed_tasks": 0,
                    "total_input_characters": 0,
                    "last_input_characters": None,
                    "max_concurrent_tasks": 0,
                    "last_event_at": None,
                }
            return dict(record)

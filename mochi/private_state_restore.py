"""Fail-closed, owner-bound restore for MOCHI private-state snapshots.

Only memories are imported in this slice. MemoryStore forces imported records
to remain untrusted; lessons and objectives are deferred, never activated.
"""
from __future__ import annotations

from typing import Any

from .private_state import validate_state


def restore_private_state_snapshot(
    snapshot: dict[str, Any],
    *,
    memory_store: Any,
    agent_id: str,
    current_generation: int,
) -> dict[str, int]:
    """Restore one agent's memories; reject owner mismatch and stale generations."""
    if not isinstance(agent_id, str) or not agent_id.strip() or len(agent_id.strip()) > 128:
        raise ValueError("A valid restore agent ID is required.")
    owner = agent_id.strip()
    if (
        not isinstance(current_generation, int)
        or isinstance(current_generation, bool)
        or current_generation < 0
    ):
        raise ValueError("Current generation must be a non-negative integer.")

    clean = validate_state(snapshot)
    if clean["owner_id"] != owner:
        raise ValueError("Private-state snapshot owner does not match restore target.")
    if clean["generation"] < current_generation:
        raise ValueError("Private-state snapshot generation is stale.")

    archive = [
        {
            "memory_id": item["record_id"],
            "content": item["content"],
            "agent_id": owner,
            "source": item["source"],
            "category": "restored_private_state",
            "tags": ["private_state_restore"],
            "created_at": item["created_at"],
        }
        for item in clean["memories"]
    ]
    imported = memory_store.import_archive(archive) if archive else 0
    return {
        "memories_imported": imported,
        "lessons_deferred": len(clean["lessons"]),
        "objectives_deferred": len(clean["objectives"]),
    }

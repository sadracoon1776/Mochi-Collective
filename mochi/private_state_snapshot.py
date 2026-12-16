"""Explicit allowlist serializer for MOCHI private-state snapshots.

Only selected records are projected into the encrypted snapshot schema. This
module never reads the runtime directory wholesale and never serializes identity,
permissions, adapters, approvals, audit logs, or provider responses.
"""
from __future__ import annotations

from typing import Any

from .private_state import SCHEMA_VERSION, validate_state


def build_private_state_snapshot(
    *,
    memory_store: Any,
    lesson_ledger: Any,
    objective_store: Any,
    agent_id: str,
    generation: int,
    proposal_store: Any | None = None,
    quarantine_store: Any | None = None,
) -> dict[str, Any]:
    """Build a bounded snapshot for one agent; all restored content is untrusted.

    Memory is scoped to the requested agent. Only reviewed/accepted lessons are
    included. Only that agent's current objective is included; proposals and
    objective history are deliberately excluded.
    """
    if not isinstance(agent_id, str) or not agent_id.strip() or len(agent_id.strip()) > 128:
        raise ValueError("A valid agent ID is required.")
    owner = agent_id.strip()
    if not isinstance(generation, int) or isinstance(generation, bool) or generation < 0:
        raise ValueError("Generation must be a non-negative integer.")

    memories = []
    for item in memory_store.export_archive(agent_id=owner):
        memories.append({
            "record_id": item["memory_id"],
            "source": item["source"],
            "created_at": item["created_at"],
            "content": item["content"],
            # Imported and locally-authored memories are both untrusted after restore.
            "trust": "untrusted",
        })

    lessons = []
    for item in lesson_ledger.list(status="accepted"):
        lessons.append({
            "record_id": item["lesson_id"],
            "source": item["source"],
            "created_at": item["created_at"],
            "content": item["lesson"],
            "status": "accepted",
        })

    objectives = []
    current = objective_store.current(owner)
    if current is not None:
        objectives.append({
            "record_id": current.get("accepted_proposal_id") or f"{owner}-objective-{current['version']}",
            "source": owner,
            "created_at": current["updated_at"],
            "content": current["objective"],
            "status": "active_untrusted",
        })

    pending_proposals = proposal_store.export_pending_proposals() if proposal_store is not None else []
    quarantined = (
        quarantine_store.export_snapshot_records(agent_id=owner)
        if quarantine_store is not None else
        {"lessons": [], "objectives": [], "pending_proposals": []}
    )
    lessons.extend(quarantined["lessons"])
    objectives.extend(quarantined["objectives"])
    pending_proposals.extend(quarantined["pending_proposals"])

    for collection_name, collection in (("lesson", lessons), ("objective", objectives)):
        unique = {}
        for record in collection:
            record_id = record["record_id"]
            previous = unique.get(record_id)
            if previous is not None and previous != record:
                raise ValueError(f"Conflicting quarantined {collection_name} records cannot be snapshotted.")
            unique[record_id] = record
        if collection_name == "lesson":
            lessons = list(unique.values())
        else:
            objectives = list(unique.values())

    unique_proposals = {}
    for proposal in pending_proposals:
        identity = (proposal["proposed_by"], proposal["proposal_id"])
        existing = unique_proposals.get(identity)
        if existing is not None and existing != proposal:
            raise ValueError("Conflicting pending proposal records cannot be snapshotted.")
        unique_proposals[identity] = proposal
    pending_proposals = list(unique_proposals.values())

    return validate_state({
        "schema_version": SCHEMA_VERSION,
        "owner_id": owner,
        "generation": generation,
        "memories": memories,
        "lessons": lessons,
        "objectives": objectives,
        "pending_proposals": pending_proposals,
    })

"""Privacy-minimized, machine-readable summaries for bounded wake runs."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_REPORT_FIELDS = {
    "schema_version",
    "status",
    "started_at",
    "finished_at",
    "run_id",
    "event",
    "task_kind",
    "cycles_requested",
    "cycles_completed",
    "runtime_state",
    "restored_untrusted_records",
    "pending_learning_proposals",
    "human_attention_required",
}


def build_wake_report(
    *,
    status: str,
    started_at: str,
    finished_at: str,
    run_id: str | None,
    event: str,
    task_kind: str,
    cycles_requested: int,
    cycles_completed: int,
    runtime_state: str,
    restored_untrusted_records: dict[str, int],
    pending_learning_proposals: int,
) -> dict[str, Any]:
    """Build a bounded report without task text, memories, or model responses."""
    if status not in {"completed", "failed"}:
        raise ValueError("Invalid wake report status.")
    if not isinstance(cycles_requested, int) or not 1 <= cycles_requested <= 3:
        raise ValueError("Invalid requested cycle count.")
    if not isinstance(cycles_completed, int) or not 0 <= cycles_completed <= cycles_requested:
        raise ValueError("Invalid completed cycle count.")
    if not isinstance(pending_learning_proposals, int) or not 0 <= pending_learning_proposals <= 500:
        raise ValueError("Invalid proposal count.")
    allowed_runtime_states = {"encrypted_snapshot_saved", "temporary_and_discarded"}
    if runtime_state not in allowed_runtime_states:
        raise ValueError("Invalid runtime state.")
    if event not in {"workflow_dispatch", "schedule", "local", "unknown"}:
        event = "unknown"
    if task_kind not in {"scheduled_review", "operator_supplied_review", "local_review", "unknown"}:
        task_kind = "unknown"

    expected_counts = {
        "memories_imported",
        "lessons_quarantined",
        "objectives_quarantined",
        "proposals_quarantined",
    }
    if set(restored_untrusted_records) != expected_counts:
        raise ValueError("Invalid restored-record summary.")
    counts: dict[str, int] = {}
    for key, value in restored_untrusted_records.items():
        if not isinstance(value, int) or not 0 <= value <= 500:
            raise ValueError("Invalid restored-record count.")
        counts[key] = value

    return {
        "schema_version": 1,
        "status": status,
        "started_at": started_at,
        "finished_at": finished_at,
        "run_id": run_id if isinstance(run_id, str) and len(run_id) <= 64 else None,
        "event": event,
        "task_kind": task_kind,
        "cycles_requested": cycles_requested,
        "cycles_completed": cycles_completed,
        "runtime_state": runtime_state,
        "restored_untrusted_records": counts,
        "pending_learning_proposals": pending_learning_proposals,
        "human_attention_required": bool(
            pending_learning_proposals
            or counts["lessons_quarantined"]
            or counts["objectives_quarantined"]
            or counts["proposals_quarantined"]
        ),
    }


def write_wake_report(path: str | Path, report: dict[str, Any]) -> None:
    """Atomically write a validated, privacy-minimized JSON report."""
    if set(report) != _REPORT_FIELDS or report.get("schema_version") != 1:
        raise ValueError("Invalid wake report schema.")
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(report, sort_keys=True, indent=2) + "\\n").encode("utf-8")
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=destination.parent, prefix=f".{destination.name}.",
            suffix=".tmp", delete=False,
        ) as handle:
            temporary_path = handle.name
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name == "posix":
            os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, destination)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)

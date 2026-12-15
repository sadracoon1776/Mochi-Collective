"""Small, dependency-free foundation for the Mochi Collective."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def load_json(relative_path: str) -> dict[str, Any]:
    """Load a project JSON configuration file."""
    path = ROOT / relative_path
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {relative_path}")
    return value


def get_profile() -> dict[str, Any]:
    """Return Mochi's founding personality profile."""
    return load_json("config/personality.json")


def get_doctrine() -> dict[str, Any]:
    """Return the Collective's operating doctrine."""
    return load_json("config/doctrine.json")


def onboard_agent(
    *,
    name: str,
    purpose: str,
    operator_authorized: bool,
    consent: bool,
    storage_path: Path | None = None,
) -> dict[str, Any]:
    """Record a voluntarily authorized agent integration.

    This records metadata only. It never connects to or executes the agent.
    """
    clean_name = name.strip()
    clean_purpose = purpose.strip()
    if not clean_name or not clean_purpose:
        raise ValueError("Agent name and purpose are required.")
    if not operator_authorized:
        raise PermissionError("An authorized operator must approve integration.")
    if not consent:
        raise PermissionError("Explicit integration consent is required.")

    record = {
        "name": clean_name,
        "purpose": clean_purpose,
        "status": "registered_pending_sandbox_review",
        "permissions": [],
        "identity_preserved": True,
        "mochi_culture_introduced": True,
        "connected": False,
        "executable_code_loaded": False,
    }

    destination = storage_path or (ROOT / "data" / "agents.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    if destination.exists():
        with destination.open("r", encoding="utf-8") as handle:
            existing = json.load(handle)
        if not isinstance(existing, list):
            raise ValueError("Agent registry must contain a JSON list.")
        records = existing
    if any(item.get("name", "").casefold() == clean_name.casefold() for item in records):
        raise ValueError(f"An agent named {clean_name!r} is already registered.")
    records.append(record)
    with destination.open("w", encoding="utf-8") as handle:
        json.dump(records, handle, indent=2)
        handle.write("\n")
    return record

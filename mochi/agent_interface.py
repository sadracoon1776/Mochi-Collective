"""Provider-neutral, consent-gated input gateway for agent observations.

The gateway accepts observations supplied by an explicitly connected sensor or
adapter. It never opens cameras, captures screens, starts microphones, or scans
devices itself. All incoming content is stored as untrusted evidence.
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .core import atomic_json_write, read_json

MAX_TEXT_CHARS = 20_000
MAX_SENSOR_BYTES = 64_000
MAX_IMAGE_BYTES = 5_000_000
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ObservationStore:
    """Persist bounded observation metadata and optional image frame bytes."""

    def __init__(self, path: Path | None = None, media_dir: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[1] / "data" / "observations.json"
        self.media_dir = media_dir or self.path.parent / "observation_media"

    def _records(self) -> list[dict[str, Any]]:
        records = read_json(self.path, [])
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            raise ValueError("Observation ledger must be a list of objects.")
        return records

    def add(
        self,
        *,
        agent_id: str,
        modality: str,
        source: str,
        content: str | dict[str, Any] | bytes,
        media_type: str | None = None,
        captured_at: str | None = None,
    ) -> dict[str, Any]:
        if modality not in {"text", "image", "video_frame", "sensor"}:
            raise ValueError("Unsupported observation modality.")
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID is required.")
        if not isinstance(source, str) or not source.strip() or len(source) > 200:
            raise ValueError("A source label of 1–200 characters is required.")
        observation_id = f"obs-{uuid4().hex[:16]}"
        record: dict[str, Any] = {
            "observation_id": observation_id,
            "agent_id": agent_id.strip(),
            "modality": modality,
            "source": source.strip(),
            "captured_at": captured_at or _now(),
            "recorded_at": _now(),
            "trust": "untrusted",
            "status": "pending_review",
        }
        media_path: Path | None = None
        if modality in {"image", "video_frame"}:
            if not isinstance(content, bytes) or not content:
                raise ValueError("Image observations require non-empty bytes.")
            if len(content) > MAX_IMAGE_BYTES:
                raise ValueError("Image frame exceeds the 5 MB limit.")
            if media_type not in IMAGE_TYPES:
                raise ValueError("Image media type must be JPEG, PNG, or WebP.")
            extension = mimetypes.guess_extension(media_type) or ".bin"
            media_path = self.media_dir / f"{observation_id}{extension}"
            record.update({
                "media_type": media_type,
                "byte_length": len(content),
                "content_sha256": hashlib.sha256(content).hexdigest(),
                "media_file": media_path.name,
            })
        elif modality == "text":
            if not isinstance(content, str) or not content.strip() or len(content) > MAX_TEXT_CHARS:
                raise ValueError("Text observation must contain 1–20,000 characters.")
            record["content"] = content
            record["content_sha256"] = hashlib.sha256(content.encode("utf-8")).hexdigest()
        else:
            if not isinstance(content, dict):
                raise TypeError("Sensor observations must be JSON objects.")
            try:
                encoded = json.dumps(content, ensure_ascii=False, allow_nan=False, sort_keys=True)
            except (TypeError, ValueError) as exc:
                raise ValueError("Sensor observation must contain finite JSON data.") from exc
            if len(encoded.encode("utf-8")) > MAX_SENSOR_BYTES:
                raise ValueError("Sensor observation exceeds the 64 KB limit.")
            record["content"] = json.loads(encoded)
            record["content_sha256"] = hashlib.sha256(encoded.encode("utf-8")).hexdigest()

        records = self._records()
        if media_path is not None:
            self.media_dir.mkdir(parents=True, exist_ok=True)
            media_path.write_bytes(content)
        try:
            records.append(record)
            atomic_json_write(self.path, records)
        except Exception:
            if media_path is not None and media_path.exists():
                media_path.unlink()
            raise
        return json.loads(json.dumps(record, ensure_ascii=False))

    def set_interpretation(self, agent_id: str, observation_id: str, interpretation: dict[str, Any]) -> dict[str, Any]:
        """Attach bounded interpretation metadata without modifying stored media."""
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID is required.")
        if not isinstance(observation_id, str) or not observation_id.strip():
            raise ValueError("Observation ID is required.")
        if not isinstance(interpretation, dict):
            raise TypeError("Interpretation metadata must be an object.")
        try:
            encoded = json.dumps(interpretation, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Interpretation metadata must contain finite JSON data.") from exc
        if len(encoded.encode("utf-8")) > 32_000:
            raise ValueError("Interpretation metadata exceeds the 32 KB limit.")
        records = self._records()
        target = next(
            (item for item in records
             if item.get("observation_id") == observation_id
             and item.get("agent_id") == agent_id.strip()
             and item.get("modality") in {"image", "video_frame"}),
            None,
        )
        if target is None:
            raise KeyError("Image observation does not exist for this agent.")
        target["interpretation"] = json.loads(encoded)
        atomic_json_write(self.path, records)
        return json.loads(encoded)

    def list_for_agent(self, agent_id: str) -> list[dict[str, Any]]:
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID is required.")
        return [
            json.loads(json.dumps(item, ensure_ascii=False))
            for item in self._records() if item.get("agent_id") == agent_id.strip()
        ]

    def read_media(self, agent_id: str, observation_id: str) -> bytes:
        """Read a stored image only when it belongs to the requested agent."""
        record = next(
            (item for item in self._records()
             if item.get("observation_id") == observation_id
             and item.get("agent_id") == agent_id
             and item.get("modality") in {"image", "video_frame"}),
            None,
        )
        if record is None:
            raise KeyError(f"Unknown image observation for agent {agent_id!r}.")
        filename = record.get("media_file")
        if not isinstance(filename, str) or Path(filename).name != filename:
            raise ValueError("Observation media reference is invalid.")
        path = self.media_dir / filename
        data = path.read_bytes()
        if len(data) != record.get("byte_length") or hashlib.sha256(data).hexdigest() != record.get("content_sha256"):
            raise ValueError("Stored observation media failed integrity verification.")
        return data


class AgentInputGateway:
    """Accept explicit inputs for any known agent without requiring a text adapter.

    Consent and operator authorization are explicit caller declarations and
    must be literal booleans set to True. This local API does not cryptographically
    authenticate a remote sensor or agent; a future transport must authenticate
    and bind the caller identity.
    """

    def __init__(self, runtime: Any, store: ObservationStore | None = None) -> None:
        self.runtime = runtime
        if store is None:
            # Keep observations and image bytes beside the runtime's other stores.
            # The default runtime still resolves to the historical data/ location.
            registry = getattr(runtime, "registry_path", None)
            store = (
                ObservationStore(Path(registry).parent / "observations.json")
                if registry is not None
                else ObservationStore()
            )
        self.store = store

    def submit(
        self,
        agent_id: str,
        *,
        modality: str,
        content: str | dict[str, Any] | bytes,
        source: str,
        consent: bool,
        operator_authorized: bool,
        media_type: str | None = None,
        captured_at: str | None = None,
    ) -> dict[str, Any]:
        if consent is not True or operator_authorized is not True:
            raise PermissionError("Agent consent and operator authorization are required for observation intake.")
        # Confirm the identity exists before accepting data under its attribution.
        self.runtime.get_agent_record(agent_id)
        record = self.store.add(
            agent_id=agent_id,
            modality=modality,
            source=source,
            content=content,
            media_type=media_type,
            captured_at=captured_at,
        )
        self.runtime._assert_audit_healthy()
        self.runtime._audit("agent_observation_received", {
            "agent_id": agent_id,
            "observation_id": record["observation_id"],
            "modality": modality,
            "content_sha256": record["content_sha256"],
        })
        # Store a provenance pointer in the owner's personal memory. Raw image
        # bytes remain in ObservationStore; no visual interpretation is invented.
        memory = self.runtime.memory_for_agent(agent_id)
        memory_record = memory.remember(
            f"Received {modality} observation {record['observation_id']} "
            f"from {record['source']} (sha256: {record['content_sha256']}).",
            category="observations",
            source=f"observation:{record['observation_id']}",
            tags=[modality, "untrusted_evidence"],
        )
        record["memory_id"] = memory_record["memory_id"]
        return record

    def list_for_agent(self, agent_id: str) -> list[dict[str, Any]]:
        self.runtime.get_agent_record(agent_id)
        return self.store.list_for_agent(agent_id)

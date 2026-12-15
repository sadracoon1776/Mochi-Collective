"""Private, persistent text workspaces for connected agents.

Workspace documents live in a dedicated JSON store, not in the host filesystem.
Agents receive only owner-scoped document operations; paths are logical names.
"""
from __future__ import annotations

import json
from pathlib import PurePosixPath
from pathlib import Path
from typing import Any

from .core import atomic_json_write, read_json, utc_now

MAX_WORKSPACE_FILES = 200
MAX_WORKSPACE_FILE_BYTES = 100_000
MAX_WORKSPACE_TOTAL_BYTES = 2_000_000
MAX_WORKSPACE_PATH_CHARS = 240


def _clean_agent_id(agent_id: str) -> str:
    if not isinstance(agent_id, str) or not agent_id.strip() or len(agent_id.strip()) > 128:
        raise ValueError("Agent ID must contain 1–128 characters.")
    return agent_id.strip()


def _clean_path(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_WORKSPACE_PATH_CHARS:
        raise ValueError("Workspace path must contain 1–240 characters.")
    normalized = value.replace("\\", "/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("Workspace paths must be safe relative paths without traversal.")
    if any(part.startswith(".") for part in path.parts):
        raise ValueError("Hidden workspace paths are not permitted.")
    return path.as_posix()


def _clean_content(content: str) -> str:
    if not isinstance(content, str):
        raise TypeError("Workspace content must be text.")
    if len(content.encode("utf-8")) > MAX_WORKSPACE_FILE_BYTES:
        raise ValueError(f"Workspace documents are limited to {MAX_WORKSPACE_FILE_BYTES} UTF-8 bytes.")
    return content


class AgentWorkspaceStore:
    """Persist bounded text documents by agent ID and logical relative path."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[1] / "data" / "workspaces.json"

    def _load(self) -> dict[str, Any]:
        data = read_json(self.path, {"agents": {}})
        if not isinstance(data, dict) or not isinstance(data.get("agents"), dict):
            raise ValueError("Workspace store must contain an agents object.")
        for agent_id, documents in data["agents"].items():
            _clean_agent_id(agent_id)
            if not isinstance(documents, dict):
                raise ValueError("Agent workspace documents must be an object.")
            if len(documents) > MAX_WORKSPACE_FILES:
                raise ValueError("Agent workspace exceeds its document-count limit.")
            total = 0
            for name, record in documents.items():
                if _clean_path(name) != name or not isinstance(record, dict):
                    raise ValueError("Workspace contains an invalid document record.")
                content = _clean_content(record.get("content"))
                total += len(content.encode("utf-8"))
                if not isinstance(record.get("created_at"), str) or not isinstance(record.get("updated_at"), str):
                    raise ValueError("Workspace document timestamps are invalid.")
            if total > MAX_WORKSPACE_TOTAL_BYTES:
                raise ValueError("Agent workspace exceeds its total size limit.")
        return data

    def _save(self, data: dict[str, Any]) -> None:
        atomic_json_write(self.path, data)

    def list_files(self, agent_id: str) -> list[dict[str, Any]]:
        key = _clean_agent_id(agent_id)
        documents = self._load()["agents"].get(key, {})
        return [
            {
                "path": name,
                "size_bytes": len(record["content"].encode("utf-8")),
                "created_at": record["created_at"],
                "updated_at": record["updated_at"],
            }
            for name, record in sorted(documents.items())
        ]

    def read_file(self, agent_id: str, path: str) -> dict[str, Any]:
        key, name = _clean_agent_id(agent_id), _clean_path(path)
        record = self._load()["agents"].get(key, {}).get(name)
        if record is None:
            raise KeyError(f"Workspace document not found: {name}")
        return {"path": name, **record}

    def write_file(self, agent_id: str, path: str, content: str, *, overwrite: bool = False) -> dict[str, Any]:
        key, name = _clean_agent_id(agent_id), _clean_path(path)
        text = _clean_content(content)
        if not isinstance(overwrite, bool):
            raise TypeError("overwrite must be a boolean.")
        data = self._load()
        documents = data["agents"].setdefault(key, {})
        existing = documents.get(name)
        if existing is not None and not overwrite:
            raise FileExistsError(f"Workspace document already exists: {name}")
        if existing is None and len(documents) >= MAX_WORKSPACE_FILES:
            raise ValueError(f"Workspace is limited to {MAX_WORKSPACE_FILES} documents per agent.")
        total = sum(len(item["content"].encode("utf-8")) for item in documents.values())
        prior_size = len(existing["content"].encode("utf-8")) if existing else 0
        if total - prior_size + len(text.encode("utf-8")) > MAX_WORKSPACE_TOTAL_BYTES:
            raise ValueError(f"Workspace is limited to {MAX_WORKSPACE_TOTAL_BYTES} UTF-8 bytes per agent.")
        timestamp = utc_now()
        record = {
            "content": text,
            "created_at": existing["created_at"] if existing else timestamp,
            "updated_at": timestamp,
        }
        documents[name] = record
        self._save(data)
        return {"path": name, **record}

    def delete_file(self, agent_id: str, path: str) -> bool:
        key, name = _clean_agent_id(agent_id), _clean_path(path)
        data = self._load()
        documents = data["agents"].get(key, {})
        if name not in documents:
            return False
        del documents[name]
        if not documents:
            data["agents"].pop(key, None)
        self._save(data)
        return True


class AgentWorkspace:
    """Revocable, owner-scoped workspace capability for one connected adapter."""

    def __init__(self, store: AgentWorkspaceStore, agent_id: str, *, validator: Any = None) -> None:
        self._store = store
        self.agent_id = _clean_agent_id(agent_id)
        self._validator = validator

    def _check_active(self) -> None:
        if self._validator is not None and not self._validator():
            raise PermissionError("This agent workspace capability is no longer active.")

    def list_files(self) -> list[dict[str, Any]]:
        self._check_active()
        return self._store.list_files(self.agent_id)

    def read_file(self, path: str) -> dict[str, Any]:
        self._check_active()
        return self._store.read_file(self.agent_id, path)

    def write_file(self, path: str, content: str, *, overwrite: bool = False) -> dict[str, Any]:
        self._check_active()
        return self._store.write_file(self.agent_id, path, content, overwrite=overwrite)

    def delete_file(self, path: str) -> bool:
        self._check_active()
        return self._store.delete_file(self.agent_id, path)

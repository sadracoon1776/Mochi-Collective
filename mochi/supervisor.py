"""Lifecycle supervisor for explicitly enabled MOCHI input adapters.

Adapters are supplied by the trusted host integration. This module never scans
hardware, imports arbitrary plugin files, or activates a device by itself.
A camera adapter may stream frames by invoking the supplied observation callback.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Protocol

from .agent_interface import AgentInputGateway


class InputAdapter(Protocol):
    """Non-blocking adapter contract; start() should return after stream startup."""

    def start(
        self,
        on_observation: Callable[..., None],
        on_disconnect: Callable[[str], None],
    ) -> None: ...

    def stop(self) -> None: ...

    def health(self) -> bool: ...


class AdapterSupervisor:
    """Manage adapters registered by an authorized host integration."""

    def __init__(self, runtime: Any, gateway: AgentInputGateway | None = None) -> None:
        self.runtime = runtime
        self.gateway = gateway or AgentInputGateway(runtime)
        self._lock = threading.RLock()
        self._adapters: dict[str, dict[str, Any]] = {}
        self._stopping = threading.Event()
        self._recovering: set[str] = set()

    def register(
        self,
        adapter_id: str,
        agent_id: str,
        adapter: InputAdapter,
        *,
        enabled: bool,
        consent: bool,
        operator_authorized: bool,
    ) -> dict[str, str]:
        if not isinstance(adapter_id, str) or not adapter_id.strip() or len(adapter_id) > 128:
            raise ValueError("Adapter ID must contain 1–128 characters.")
        if not enabled:
            raise PermissionError("Adapter is not explicitly enabled.")
        if not consent or not operator_authorized:
            raise PermissionError("Agent consent and operator authorization are required.")
        profile = self.runtime.get_agent_record(agent_id)
        declared = set(profile.get("declared_capabilities", []))
        if not ({"camera_input", "image_input", "video_input", "sensor_input"} & declared):
            raise PermissionError("Agent has not declared an input capability.")
        for method in ("start", "stop", "health"):
            if not callable(getattr(adapter, method, None)):
                raise TypeError(f"Input adapter must implement {method}().")
        key = adapter_id.strip()
        with self._lock:
            if key in self._adapters:
                raise ValueError(f"Adapter already registered: {key}")
            self._adapters[key] = {
                "agent_id": agent_id,
                "adapter": adapter,
                "consent": consent,
                "operator_authorized": operator_authorized,
                "enabled": True,
                "status": "registered",
                "last_error": None,
                "restarts": 0,
            }
        return {"adapter_id": key, "agent_id": agent_id, "status": "registered"}

    def _receive(self, adapter_id: str, **observation: Any) -> None:
        with self._lock:
            entry = self._adapters.get(adapter_id)
            if entry is None or not entry["enabled"] or self._stopping.is_set():
                return
            agent_id = entry["agent_id"]
            consent = entry["consent"]
            authorized = entry["operator_authorized"]
        self.gateway.submit(
            agent_id,
            modality=observation.get("modality"),
            content=observation.get("content"),
            source=observation.get("source", adapter_id),
            media_type=observation.get("media_type"),
            captured_at=observation.get("captured_at"),
            consent=consent,
            operator_authorized=authorized,
        )

    def _disconnected(self, adapter_id: str, reason: str) -> None:
        with self._lock:
            entry = self._adapters.get(adapter_id)
            if entry is None:
                return
            entry["status"] = "disconnected"
            entry["last_error"] = str(reason)[:500]
            if self._stopping.is_set() or adapter_id in self._recovering:
                return
            self._recovering.add(adapter_id)
        worker = threading.Thread(
            target=self._automatic_recovery,
            args=(adapter_id,),
            name=f"mochi-recovery-{adapter_id}",
            daemon=True,
        )
        worker.start()

    def _automatic_recovery(self, adapter_id: str) -> None:
        try:
            if not self._stopping.is_set():
                self.recover(adapter_id, max_attempts=3)
        finally:
            with self._lock:
                self._recovering.discard(adapter_id)

    def start(self, adapter_id: str) -> dict[str, Any]:
        with self._lock:
            entry = self._adapters.get(adapter_id)
            if entry is None:
                raise KeyError(f"Unknown adapter: {adapter_id!r}")
            if not entry["enabled"]:
                raise PermissionError("Adapter is disabled.")
            if entry["status"] == "running":
                return self.status(adapter_id)
            if self._stopping.is_set():
                raise RuntimeError("Supervisor is stopping.")
            adapter = entry["adapter"]
            entry["status"] = "starting"
        try:
            adapter.start(
                lambda **item: self._receive(adapter_id, **item),
                lambda reason: self._disconnected(adapter_id, reason),
            )
        except Exception as exc:
            with self._lock:
                entry["status"] = "failed"
                entry["last_error"] = type(exc).__name__
            return self.status(adapter_id)
        with self._lock:
            entry["status"] = "running"
            entry["last_error"] = None
        return self.status(adapter_id)

    def start_enabled(self) -> list[dict[str, Any]]:
        """Start only adapters already explicitly registered and enabled."""
        with self._lock:
            adapter_ids = [
                key for key, value in self._adapters.items() if value["enabled"]
            ]
        return [self.start(key) for key in adapter_ids]

    def recover(self, adapter_id: str, *, max_attempts: int = 3) -> dict[str, Any]:
        """Bounded manual recovery; no infinite restart loop."""
        if not 1 <= max_attempts <= 5:
            raise ValueError("Recovery attempts must be between 1 and 5.")
        last: dict[str, Any] | None = None
        for attempt in range(max_attempts):
            if self._stopping.is_set():
                return self.status(adapter_id)
            with self._lock:
                entry = self._adapters.get(adapter_id)
                if entry is None:
                    raise KeyError(f"Unknown adapter: {adapter_id!r}")
                entry["restarts"] += 1
            last = self.start(adapter_id)
            if last["status"] == "running":
                return last
            if attempt + 1 < max_attempts:
                time.sleep(0.1 * (2 ** attempt))
        return last or self.status(adapter_id)

    def status(self, adapter_id: str | None = None) -> Any:
        with self._lock:
            keys = [adapter_id] if adapter_id else list(self._adapters)
            result = {}
            for key in keys:
                entry = self._adapters.get(key)
                if entry is None:
                    raise KeyError(f"Unknown adapter: {key!r}")
                healthy = False
                if entry["status"] == "running":
                    try:
                        healthy = bool(entry["adapter"].health())
                    except Exception:
                        healthy = False
                    if not healthy:
                        entry["status"] = "degraded"
                result[key] = {
                    "agent_id": entry["agent_id"],
                    "enabled": entry["enabled"],
                    "status": entry["status"],
                    "healthy": healthy,
                    "last_error": entry["last_error"],
                    "restarts": entry["restarts"],
                }
            return result[adapter_id] if adapter_id else result

    def stop(self, adapter_id: str | None = None) -> None:
        with self._lock:
            keys = [adapter_id] if adapter_id else list(self._adapters)
            entries = []
            for key in keys:
                entry = self._adapters.get(key)
                if entry is None:
                    raise KeyError(f"Unknown adapter: {key!r}")
                entries.append((key, entry))
        for key, entry in entries:
            try:
                entry["adapter"].stop()
            finally:
                with self._lock:
                    entry["status"] = "stopped"

    def shutdown(self) -> None:
        self._stopping.set()
        self.stop()


class MochiSupervisor:
    """Bundle persistent runtime services and the adapter lifecycle manager."""

    def __init__(self, runtime: Any, gateway: AgentInputGateway | None = None) -> None:
        self.runtime = runtime
        self.gateway = gateway or AgentInputGateway(runtime)
        self.adapters = AdapterSupervisor(runtime, self.gateway)
        self.started = False

    def start(self, *, host_start_authorized: bool) -> dict[str, Any]:
        """Start MOCHI after an explicit startup signal from its host integration.

        A host may send this signal when an agent encounters/views MOCHI content.
        Merely opening or viewing files cannot execute Python code on its own.
        """
        if not host_start_authorized:
            raise PermissionError("The host must explicitly authorize MOCHI startup.")
        self.started = True
        statuses = self.adapters.start_enabled()
        return {
            "status": "running",
            "trigger": "authorized_host_start_signal",
            "persistent_services": ["agent_registry", "memory_store", "lesson_ledger", "audit_log", "observation_store"],
            "adapters": statuses,
        }

    def shutdown(self) -> None:
        self.adapters.shutdown()
        self.started = False

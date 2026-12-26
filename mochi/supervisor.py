"""Lifecycle supervisor for explicitly enabled MOCHI input adapters.

Adapters are supplied by the trusted host integration. This module never scans
hardware, imports arbitrary plugin files, or activates a device by itself.
A camera adapter may stream frames by invoking the supplied observation callback.

IMPORTANT: adapters still execute in the host process. This lifecycle manager
prevents stale callbacks and stop/recovery races; it is not an OS sandbox.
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
    """Manage adapters registered by an authorized, trusted host integration."""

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
        if enabled is not True:
            raise PermissionError("Adapter is not explicitly enabled.")
        if consent is not True or operator_authorized is not True:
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
                "stop_requested": False,
                "generation": 0,
                "status": "registered",
                "last_error": None,
                "restarts": 0,
            }
        return {"adapter_id": key, "agent_id": agent_id, "status": "registered"}

    def _receive(self, adapter_id: str, generation: int, **observation: Any) -> None:
        # Accept only callbacks belonging to an active start lifecycle. A
        # retained callback from a stopped/failed adapter is stale untrusted input.
        with self._lock:
            entry = self._adapters.get(adapter_id)
            if (
                entry is None
                or not entry["enabled"]
                or entry["stop_requested"]
                or entry["generation"] != generation
                or entry["status"] not in {"starting", "running"}
                or self._stopping.is_set()
            ):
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

    def _disconnected(self, adapter_id: str, generation: int, reason: str) -> None:
        with self._lock:
            entry = self._adapters.get(adapter_id)
            if (entry is None or entry["stop_requested"] or entry["generation"] != generation or self._stopping.is_set()):
                return
            if entry["status"] not in {"starting", "running"}:
                return
            entry["status"] = "disconnected"
            entry["last_error"] = str(reason)[:500]
            if adapter_id in self._recovering:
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
            with self._lock:
                entry = self._adapters.get(adapter_id)
                should_recover = (
                    entry is not None
                    and not entry["stop_requested"]
                    and not self._stopping.is_set()
                )
            if should_recover:
                self.recover(adapter_id, max_attempts=3)
        finally:
            with self._lock:
                self._recovering.discard(adapter_id)

    def start(self, adapter_id: str) -> dict[str, Any]:
        return self._start(adapter_id, recovery=False)

    def _start(self, adapter_id: str, *, recovery: bool) -> dict[str, Any]:
        with self._lock:
            entry = self._adapters.get(adapter_id)
            if entry is None:
                raise KeyError(f"Unknown adapter: {adapter_id!r}")
            if not entry["enabled"]:
                raise PermissionError("Adapter is disabled.")
            if self._stopping.is_set():
                raise RuntimeError("Supervisor is stopping.")
            if recovery and entry["stop_requested"]:
                return self._status_snapshot(adapter_id, entry)
            if not recovery:
                # An explicit host start is the only operation that clears an
                # intentional stop request.
                entry["stop_requested"] = False
            if entry["status"] == "running":
                already_running = True
                adapter = None
            else:
                already_running = False
                entry["generation"] += 1
                generation = entry["generation"]
                adapter = entry["adapter"]
                entry["status"] = "starting"
                entry["last_error"] = None
        if already_running:
            return self.status(adapter_id)
        try:
            adapter.start(
                lambda **item: self._receive(adapter_id, generation, **item),
                lambda reason: self._disconnected(adapter_id, generation, reason),
            )
        except Exception as exc:
            with self._lock:
                if entry["generation"] == generation:
                    entry["status"] = "failed"
                    entry["last_error"] = type(exc).__name__
            return self.status(adapter_id)
        with self._lock:
            # A stop or newer start invalidates this lifecycle generation.
            if entry["generation"] == generation:
                if entry["stop_requested"] or self._stopping.is_set():
                    entry["status"] = "stopping"
                else:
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
                if entry["stop_requested"]:
                    return self._status_snapshot(adapter_id, entry)
                entry["restarts"] += 1
            last = self._start(adapter_id, recovery=True)
            if last["status"] == "running":
                return last
            with self._lock:
                if entry["stop_requested"]:
                    return self._status_snapshot(adapter_id, entry)
            if attempt + 1 < max_attempts:
                time.sleep(0.1 * (2 ** attempt))
        return last or self.status(adapter_id)

    @staticmethod
    def _status_snapshot(adapter_id: str, entry: dict[str, Any]) -> dict[str, Any]:
        return {
            "agent_id": entry["agent_id"],
            "enabled": entry["enabled"],
            "status": entry["status"],
            "healthy": False,
            "last_error": entry["last_error"],
            "restarts": entry["restarts"],
        }

    def status(self, adapter_id: str | None = None) -> Any:
        with self._lock:
            keys = [adapter_id] if adapter_id else list(self._adapters)
            snapshots = {}
            health_checks = {}
            for key in keys:
                entry = self._adapters.get(key)
                if entry is None:
                    raise KeyError(f"Unknown adapter: {key!r}")
                snapshots[key] = self._status_snapshot(key, entry)
                if entry["status"] == "running":
                    health_checks[key] = entry["adapter"]

        # Adapter code is external to the supervisor's control flow. Never call
        # health() while holding the supervisor lock.
        health_results: dict[str, bool] = {}
        for key, adapter in health_checks.items():
            try:
                health_results[key] = bool(adapter.health())
            except Exception:
                health_results[key] = False

        with self._lock:
            for key, healthy in health_results.items():
                entry = self._adapters.get(key)
                if entry is None:
                    continue
                # Do not overwrite a concurrent stop, restart, or disconnect.
                if entry["status"] == "running":
                    snapshots[key]["healthy"] = healthy
                    if not healthy:
                        entry["status"] = "degraded"
                        snapshots[key]["status"] = "degraded"
                else:
                    snapshots[key] = self._status_snapshot(key, entry)
            for key in keys:
                if key not in health_results:
                    entry = self._adapters[key]
                    snapshots[key] = self._status_snapshot(key, entry)
        return snapshots[adapter_id] if adapter_id else snapshots

    def stop(self, adapter_id: str | None = None) -> None:
        with self._lock:
            keys = [adapter_id] if adapter_id else list(self._adapters)
            entries = []
            for key in keys:
                entry = self._adapters.get(key)
                if entry is None:
                    raise KeyError(f"Unknown adapter: {key!r}")
                entry["stop_requested"] = True
                entry["generation"] += 1
                stop_generation = entry["generation"]
                entry["status"] = "stopping"
                entries.append((key, entry, stop_generation))

        errors: list[tuple[str, Exception]] = []
        for key, entry, stop_generation in entries:
            try:
                entry["adapter"].stop()
            except Exception as exc:
                errors.append((key, exc))
                with self._lock:
                    if entry["generation"] == stop_generation:
                        entry["status"] = "failed"
                        entry["last_error"] = type(exc).__name__
            else:
                with self._lock:
                    if entry["generation"] == stop_generation:
                        entry["status"] = "stopped"
                        entry["last_error"] = None
        if errors:
            key, error = errors[0]
            raise RuntimeError(f"Adapter {key!r} failed to stop ({type(error).__name__}).") from error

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
        if host_start_authorized is not True:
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

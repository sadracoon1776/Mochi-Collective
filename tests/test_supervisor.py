"""Tests for authorized startup and input-adapter supervision."""
from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path

from mochi.core import LessonLedger, MemoryStore, MochiRuntime
from mochi.supervisor import MochiSupervisor


class FakeCameraAdapter:
    def __init__(self, *, fail_start: bool = False) -> None:
        self.fail_start = fail_start
        self.running = False
        self.on_observation = None
        self.on_disconnect = None

    def start(self, on_observation, on_disconnect) -> None:
        if self.fail_start:
            raise OSError("camera unavailable")
        self.on_observation = on_observation
        self.on_disconnect = on_disconnect
        self.running = True

    def stop(self) -> None:
        self.running = False

    def health(self) -> bool:
        return self.running

    def emit_frame(self, frame: bytes = b"camera-frame") -> None:
        self.on_observation(
            modality="video_frame",
            content=frame,
            media_type="image/jpeg",
            source="fake-camera",
        )


class SupervisorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="mochi-supervisor-")
        self.folder = Path(self.temp.name)
        runtime = MochiRuntime(
            memory=MemoryStore(self.folder / "memory.json"),
            lessons=LessonLedger(self.folder / "lessons.json"),
            audit_path=self.folder / "audit.json",
            registry_path=self.folder / "agents.json",
            rehabilitation_path=self.folder / "rehabilitation.json",
        )
        runtime.introduce_agent(
            agent_id="camera-agent",
            identity={"name": "Camera Agent"},
            declared_capabilities=["camera_input", "video_input"],
        )
        self.supervisor = MochiSupervisor(runtime)
        self.runtime = runtime

    def tearDown(self) -> None:
        self.supervisor.shutdown()
        self.temp.cleanup()

    def test_start_requires_host_authorization(self) -> None:
        with self.assertRaises(PermissionError):
            self.supervisor.start(host_start_authorized=False)
        self.assertFalse(self.supervisor.started)

    def test_start_runs_only_explicitly_registered_adapter(self) -> None:
        adapter = FakeCameraAdapter()
        self.supervisor.adapters.register(
            "camera-1", "camera-agent", adapter,
            enabled=True, consent=True, operator_authorized=True,
        )
        result = self.supervisor.start(host_start_authorized=True)
        self.assertEqual(result["status"], "running")
        self.assertEqual(result["adapters"][0]["status"], "running")
        self.assertTrue(adapter.running)

    def test_camera_frames_are_attributed_and_saved_to_agent_memory(self) -> None:
        adapter = FakeCameraAdapter()
        self.supervisor.adapters.register(
            "camera-1", "camera-agent", adapter,
            enabled=True, consent=True, operator_authorized=True,
        )
        self.supervisor.start(host_start_authorized=True)
        adapter.emit_frame()
        observations = self.supervisor.gateway.list_for_agent("camera-agent")
        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0]["modality"], "video_frame")
        memories = self.runtime.memory_for_agent("camera-agent").recall(category="observations")
        self.assertEqual(len(memories), 1)
        self.assertIn(observations[0]["observation_id"], memories[0]["content"])

    def test_observations_are_stored_beside_the_runtime_not_in_global_data(self) -> None:
        """The gateway must honor the runtime's configured data folder."""
        store_path = Path(self.supervisor.gateway.store.path).resolve()
        media_path = Path(self.supervisor.gateway.store.media_dir).resolve()
        self.assertEqual(store_path.parent, self.folder.resolve())
        self.assertEqual(media_path.parent, self.folder.resolve())

    def test_adapter_registration_requires_consent_and_explicit_enablement(self) -> None:
        adapter = FakeCameraAdapter()
        with self.assertRaises(PermissionError):
            self.supervisor.adapters.register(
                "camera-1", "camera-agent", adapter,
                enabled=False, consent=True, operator_authorized=True,
            )
        with self.assertRaises(PermissionError):
            self.supervisor.adapters.register(
                "camera-1", "camera-agent", adapter,
                enabled=True, consent=False, operator_authorized=True,
            )

    def test_disconnect_is_recorded_and_recovery_is_bounded(self) -> None:
        adapter = FakeCameraAdapter()
        self.supervisor.adapters.register(
            "camera-1", "camera-agent", adapter,
            enabled=True, consent=True, operator_authorized=True,
        )
        self.supervisor.start(host_start_authorized=True)
        adapter.on_disconnect("USB connection lost")
        deadline = time.monotonic() + 2
        state = self.supervisor.adapters.status("camera-1")
        while state["status"] != "running" and time.monotonic() < deadline:
            time.sleep(0.02)
            state = self.supervisor.adapters.status("camera-1")
        self.assertEqual(state["status"], "running")
        self.assertGreaterEqual(state["restarts"], 1)


    def test_stale_callbacks_are_rejected_after_stop_and_restart(self) -> None:
        adapter = FakeCameraAdapter()
        self.supervisor.adapters.register(
            "camera-1", "camera-agent", adapter,
            enabled=True, consent=True, operator_authorized=True,
        )
        self.supervisor.start(host_start_authorized=True)
        old_observation = adapter.on_observation
        old_disconnect = adapter.on_disconnect

        self.supervisor.adapters.stop("camera-1")
        old_observation(
            modality="video_frame", content=b"stale-after-stop",
            media_type="image/jpeg", source="stale-adapter",
        )
        old_disconnect("late disconnect after intentional stop")
        self.assertEqual(self.supervisor.gateway.list_for_agent("camera-agent"), [])
        self.assertEqual(self.supervisor.adapters.status("camera-1")["status"], "stopped")

        # A callback retained from the previous start must remain invalid even
        # after the same adapter instance is explicitly started again.
        self.supervisor.adapters.start("camera-1")
        old_observation(
            modality="video_frame", content=b"stale-after-restart",
            media_type="image/jpeg", source="stale-adapter",
        )
        old_disconnect("stale disconnect after restart")
        adapter.emit_frame(b"current-frame")
        observations = self.supervisor.gateway.list_for_agent("camera-agent")
        self.assertEqual(len(observations), 1)
        self.assertEqual(self.supervisor.adapters.status("camera-1")["restarts"], 0)

    def test_adapter_health_check_does_not_hold_supervisor_lock(self) -> None:
        adapter = FakeCameraAdapter()
        self.supervisor.adapters.register(
            "camera-1", "camera-agent", adapter,
            enabled=True, consent=True, operator_authorized=True,
        )
        self.supervisor.start(host_start_authorized=True)

        def health_from_another_thread() -> bool:
            acquired = threading.Event()

            def acquire_supervisor_lock() -> None:
                with self.supervisor.adapters._lock:
                    acquired.set()

            worker = threading.Thread(target=acquire_supervisor_lock)
            worker.start()
            worker.join(timeout=1)
            return acquired.is_set()

        adapter.health = health_from_another_thread
        state = self.supervisor.adapters.status("camera-1")
        self.assertTrue(state["healthy"])

    def test_failed_adapter_start_does_not_stop_other_services(self) -> None:
        adapter = FakeCameraAdapter(fail_start=True)
        self.supervisor.adapters.register(
            "camera-1", "camera-agent", adapter,
            enabled=True, consent=True, operator_authorized=True,
        )
        result = self.supervisor.start(host_start_authorized=True)
        self.assertEqual(result["status"], "running")
        self.assertEqual(result["adapters"][0]["status"], "failed")


if __name__ == "__main__":
    unittest.main()

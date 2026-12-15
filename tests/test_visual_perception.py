"""Regression tests for continuous visual perception and provenance separation."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from threading import Event

from mochi.agent_interface import AgentInputGateway, ObservationStore
from mochi.core import LessonLedger, MemoryStore, MochiRuntime
from mochi.visual_perception import ImageDirectorySource, VisualFrame, VisualPerceptionService


class FakeVisionAgent:
    def describe_image(self, *, image: bytes, media_type: str, prompt: str) -> str:
        assert image == b"frame-one"
        assert media_type == "image/png"
        return "A test frame containing a blue square."


class OneFrameSource:
    def frames(self, stop_event: Event):
        if not stop_event.is_set():
            yield VisualFrame(b"frame-one", "image/png", "2026-12-15T00:00:00+00:00", "fixture")


class VisualPerceptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="mochi-vision-")
        self.folder = Path(self.temporary.name)
        runtime = MochiRuntime(
            memory=MemoryStore(self.folder / "memory.json"),
            lessons=LessonLedger(self.folder / "lessons.json"),
            audit_path=self.folder / "audit.json",
            registry_path=self.folder / "agents.json",
            rehabilitation_path=self.folder / "rehab.json",
        )
        runtime.introduce_agent(agent_id="visual-agent", identity={"name": "Visual Agent"})
        self.runtime = runtime
        self.store = ObservationStore(self.folder / "observations.json", self.folder / "media")
        self.gateway = AgentInputGateway(runtime, self.store)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def service(self, **kwargs):
        return VisualPerceptionService(
            self.gateway, "visual-agent", FakeVisionAgent(),
            consent=True, operator_authorized=True, **kwargs,
        )

    def test_frame_and_interpretation_are_separate_and_attributed(self):
        result = self.service().run(OneFrameSource())[0]
        observation = self.store.list_for_agent("visual-agent")[0]
        self.assertEqual(self.store.read_media("visual-agent", result["observation_id"]), b"frame-one")
        self.assertEqual(observation["content_sha256"], result["content_sha256"])
        self.assertNotIn("content", observation)
        self.assertEqual(observation["interpretation"]["content"], "A test frame containing a blue square.")
        self.assertEqual(observation["interpretation"]["trust"], "untrusted")
        memories = self.runtime.memory_for_agent("visual-agent").recall(category="visual_interpretations")
        self.assertEqual(len(memories), 1)
        self.assertEqual(memories[0]["source"], f"observation:{result['observation_id']}:interpretation")
        self.assertEqual(memories[0]["trust"], "untrusted")

    def test_failed_vision_analysis_is_recorded_without_losing_original(self):
        class BrokenVisionAgent:
            def describe_image(self, *, image: bytes, media_type: str, prompt: str) -> str:
                raise RuntimeError("provider temporarily unavailable")

        pipeline = VisualPerceptionService(
            self.gateway, "visual-agent", BrokenVisionAgent(),
            consent=True, operator_authorized=True,
        )
        with self.assertRaisesRegex(RuntimeError, "temporarily unavailable"):
            pipeline.run(OneFrameSource())

        observation = self.store.list_for_agent("visual-agent")[0]
        self.assertEqual(self.store.read_media("visual-agent", observation["observation_id"]), b"frame-one")
        self.assertEqual(observation["interpretation"]["status"], "failed")
        self.assertEqual(observation["interpretation"]["error_type"], "RuntimeError")
        self.assertEqual(observation["interpretation"]["trust"], "untrusted")
        self.assertEqual(
            self.runtime.memory_for_agent("visual-agent").recall(category="visual_interpretations"),
            [],
        )

    def test_consent_and_authorization_are_required(self):
        with self.assertRaises(PermissionError):
            VisualPerceptionService(
                self.gateway, "visual-agent", FakeVisionAgent(),
                consent=False, operator_authorized=True,
            )

    def test_image_directory_source_yields_repeated_frames(self):
        images = self.folder / "images"
        images.mkdir()
        (images / "one.png").write_bytes(b"image-data")
        source = ImageDirectorySource(images, interval_seconds=0, repeat=False)
        frames = list(source.frames(Event()))
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].data, b"image-data")
        self.assertEqual(frames[0].media_type, "image/png")


if __name__ == "__main__":
    unittest.main()

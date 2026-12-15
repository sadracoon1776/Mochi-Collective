"""Tests for provider-neutral, multimodal agent input."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.agent_interface import AgentInputGateway, ObservationStore
from mochi.core import MemoryStore, MochiRuntime, LessonLedger


class AgentInputGatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="mochi-input-")
        self.folder = Path(self.temporary.name)
        self.runtime = MochiRuntime(
            memory=MemoryStore(self.folder / "memory.json"),
            lessons=LessonLedger(self.folder / "lessons.json"),
            audit_path=self.folder / "audit.json",
            registry_path=self.folder / "agents.json",
            rehabilitation_path=self.folder / "rehabilitation.json",
        )
        self.runtime.introduce_agent(
            agent_id="visual-agent",
            identity={"name": "Visual Agent", "personality": {"style": "curious"}},
            declared_capabilities=["camera_input", "text_generation"],
        )
        self.gateway = AgentInputGateway(
            self.runtime,
            ObservationStore(self.folder / "observations.json", self.folder / "media"),
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def submit(self, **kwargs):
        return self.gateway.submit(
            "visual-agent", source="test-camera", consent=True,
            operator_authorized=True, **kwargs,
        )

    def test_text_image_video_and_sensor_inputs_share_one_gateway(self) -> None:
        text_record = self.submit(modality="text", content="I see a doorway.")
        image_record = self.submit(
            modality="image", content=b"fake-png-frame",
            media_type="image/png",
        )
        frame_record = self.submit(
            modality="video_frame", content=b"fake-webp-frame",
            media_type="image/webp",
        )
        sensor_record = self.submit(
            modality="sensor", content={"temperature_c": 21.5, "motion": True},
        )
        self.assertEqual(
            [item["modality"] for item in self.gateway.list_for_agent("visual-agent")],
            ["text", "image", "video_frame", "sensor"],
        )
        self.assertEqual(self.gateway.store.read_media("visual-agent", image_record["observation_id"]), b"fake-png-frame")
        self.assertEqual(frame_record["trust"], "untrusted")
        self.assertEqual(sensor_record["content"]["motion"], True)
        self.assertEqual(text_record["status"], "pending_review")

    def test_agent_observations_are_isolated(self) -> None:
        self.runtime.introduce_agent(agent_id="other", identity={"name": "Other"})
        record = self.submit(modality="image", content=b"frame", media_type="image/png")
        with self.assertRaises(KeyError):
            self.gateway.store.read_media("other", record["observation_id"])
        self.assertEqual(self.gateway.store.list_for_agent("other"), [])

    def test_consent_and_operator_authorization_are_required(self) -> None:
        with self.assertRaises(PermissionError):
            self.gateway.submit(
                "visual-agent", modality="text", content="no consent",
                source="test", consent=False, operator_authorized=True,
            )
        with self.assertRaises(PermissionError):
            self.gateway.submit(
                "visual-agent", modality="text", content="no authorization",
                source="test", consent=True, operator_authorized=False,
            )

    def test_unknown_agent_cannot_claim_an_observation(self) -> None:
        with self.assertRaises(KeyError):
            self.gateway.submit(
                "unknown", modality="text", content="hello", source="sensor",
                consent=True, operator_authorized=True,
            )

    def test_image_type_and_size_are_bounded(self) -> None:
        with self.assertRaises(ValueError):
            self.submit(modality="image", content=b"frame", media_type="application/octet-stream")
        with self.assertRaises(ValueError):
            self.submit(modality="image", content=b"x" * (5_000_001), media_type="image/png")

    def test_invalid_sensor_payload_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.submit(modality="sensor", content={"bad": float("nan")})
        with self.assertRaises(TypeError):
            self.submit(modality="sensor", content=["not", "an", "object"])


if __name__ == "__main__":
    unittest.main()

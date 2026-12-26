"""Strict type checks for consent and operator authorization declarations."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.action_proposals import ActionProposalStore
from mochi.agent_interface import AgentInputGateway, ObservationStore
from mochi.core import LessonLedger, MemoryStore, MochiRuntime
from mochi.supervisor import MochiSupervisor


class FakeAdapter:
    def start(self, on_observation, on_disconnect):
        self.on_observation = on_observation
        self.on_disconnect = on_disconnect

    def stop(self):
        pass

    def health(self):
        return True

    def generate(self, *, system_prompt, message):
        return "ok"


class AuthorizationTypeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="mochi-auth-types-")
        self.root = Path(self.temporary.name)
        self.runtime = MochiRuntime(
            memory=MemoryStore(self.root / "memory.json"),
            lessons=LessonLedger(self.root / "lessons.json"),
            audit_path=self.root / "audit.json",
            registry_path=self.root / "agents.json",
            rehabilitation_path=self.root / "rehabilitation.json",
        )
        self.runtime.introduce_agent(
            agent_id="agent-a",
            identity={"name": "Agent A"},
            declared_capabilities=["text_generation", "camera_input"],
        )
        self.gateway = AgentInputGateway(
            self.runtime,
            ObservationStore(self.root / "observations.json", self.root / "media"),
        )
        self.supervisor = MochiSupervisor(self.runtime)

    def tearDown(self):
        self.supervisor.shutdown()
        self.temporary.cleanup()

    def test_runtime_registration_rejects_truthy_non_boolean_authorization(self):
        with self.assertRaises(PermissionError):
            self.runtime.register_agent(
                agent_id="agent-a", identity={"name": "Agent A"},
                adapter=FakeAdapter(), consent=True, operator_authorized=1,
            )

    def test_runtime_enrollment_rejects_truthy_consent(self):
        with self.assertRaises(PermissionError):
            self.runtime.enroll_agent(
                agent_id="agent-a", identity={"name": "Agent A"},
                consent="yes", operator_authorized=True,
            )

    def test_runtime_replication_rejects_truthy_operator_flag(self):
        with self.assertRaises(PermissionError):
            self.runtime.replicate_agent(
                source_agent_id="agent-a", new_agent_id="agent-b",
                new_name="Agent B", operator_authorized="true",
            )

    def test_identity_update_rejects_truthy_operator_flag(self):
        with self.assertRaises(PermissionError):
            self.runtime.update_agent_identity(
                "agent-a", {"name": "Changed"},
                reason="test", operator_authorized=1,
            )

    def test_identity_proposal_review_rejects_truthy_operator_flag(self):
        with self.assertRaises(PermissionError):
            self.runtime.review_agent_identity_proposal(
                "agent-a", "missing", accept=True, review_reason="test",
                operator_authorized="yes",
            )

    def test_behavioral_probe_rejects_truthy_operator_flag(self):
        with self.assertRaises(PermissionError):
            self.runtime.evaluate_agent_behavior("agent-a", operator_authorized=1)

    def test_lesson_review_rejects_truthy_operator_flag(self):
        with self.assertRaises(PermissionError):
            self.runtime.lessons.review(
                "missing", accept=True, operator_authorized="yes",
            )

    def test_action_review_rejects_truthy_operator_flag(self):
        store = ActionProposalStore(self.root / "proposals.json")
        with self.assertRaises(PermissionError):
            store.review(
                "agent-a", "missing", accept=True, reason="test",
                operator_authorized=1,
            )

    def test_gateway_rejects_truthy_consent_and_authorization(self):
        for consent, authorized in ((1, True), (True, "yes")):
            with self.subTest(consent=consent, authorized=authorized):
                with self.assertRaises(PermissionError):
                    self.gateway.submit(
                        "agent-a", modality="text", content="test", source="unit",
                        consent=consent, operator_authorized=authorized,
                    )

    def test_adapter_registration_requires_literal_true_flags(self):
        for enabled, consent, authorized in (
            (1, True, True), (True, "yes", True), (True, True, 1),
        ):
            with self.subTest(enabled=enabled, consent=consent, authorized=authorized):
                with self.assertRaises(PermissionError):
                    self.supervisor.adapters.register(
                        "camera", "agent-a", FakeAdapter(), enabled=enabled,
                        consent=consent, operator_authorized=authorized,
                    )

    def test_supervisor_start_requires_literal_true(self):
        with self.assertRaises(PermissionError):
            self.supervisor.start(host_start_authorized=1)
        self.assertFalse(self.supervisor.started)


if __name__ == "__main__":
    unittest.main()

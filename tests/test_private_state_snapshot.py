"""Tests for the explicit private-state allowlist serializer."""
import tempfile
import unittest
from pathlib import Path

from mochi.core import LessonLedger, MemoryStore
from mochi.objectives import ObjectiveStore
from mochi.private_state_snapshot import build_private_state_snapshot


class PrivateStateSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.memory = MemoryStore(root / "memory.json")
        self.lessons = LessonLedger(root / "lessons.json")
        self.objectives = ObjectiveStore(root / "objectives.json")

    def tearDown(self):
        self.temp.cleanup()

    def test_exports_only_requested_agent_and_accepted_lessons(self):
        own = self.memory.remember(
            "Agent private note", agent_id="agent-a", source="agent_experience"
        )
        self.memory.remember(
            "Other agent secret", agent_id="agent-b", source="agent_experience"
        )
        accepted = self.lessons.record(
            "Review-approved lesson", source="operator", evidence="Observed twice"
        )
        self.lessons.review(accepted["lesson_id"], accept=True, operator_authorized=True)
        self.lessons.record("Still pending", source="agent-a")

        proposal = self.objectives.propose(
            "agent-a", "Continue the research",
            proposed_by="agent-a", rationale="Keep the current thread moving"
        )
        self.objectives.decide("agent-a", proposal["proposal_id"], accept=True)

        snapshot = build_private_state_snapshot(
            memory_store=self.memory,
            lesson_ledger=self.lessons,
            objective_store=self.objectives,
            agent_id="agent-a",
            generation=7,
        )

        self.assertEqual(snapshot["owner_id"], "agent-a")
        self.assertEqual(snapshot["generation"], 7)
        self.assertEqual([item["record_id"] for item in snapshot["memories"]], [own["memory_id"]])
        self.assertEqual(snapshot["memories"][0]["trust"], "untrusted")
        self.assertEqual([item["content"] for item in snapshot["lessons"]], ["Review-approved lesson"])
        self.assertEqual(len(snapshot["objectives"]), 1)
        self.assertEqual(snapshot["objectives"][0]["content"], "Continue the research")
        self.assertEqual(snapshot["objectives"][0]["status"], "active_untrusted")
        self.assertNotIn("Other agent secret", repr(snapshot))
        self.assertNotIn("Still pending", repr(snapshot))
        self.assertNotIn("rationale", repr(snapshot))
        self.assertNotIn("history", repr(snapshot))

    def test_empty_agent_snapshot_is_valid_and_does_not_export_other_agents(self):
        self.memory.remember("Other agent note", agent_id="agent-b")
        snapshot = build_private_state_snapshot(
            memory_store=self.memory,
            lesson_ledger=self.lessons,
            objective_store=self.objectives,
            agent_id="agent-a",
            generation=0,
        )
        self.assertEqual(snapshot["owner_id"], "agent-a")
        self.assertEqual(snapshot["memories"], [])
        self.assertEqual(snapshot["lessons"], [])
        self.assertEqual(snapshot["objectives"], [])

    def test_rejects_invalid_agent_or_generation(self):
        for agent_id, generation in (("", 0), ("agent-a", -1), ("agent-a", True)):
            with self.subTest(agent_id=agent_id, generation=generation):
                with self.assertRaises(ValueError):
                    build_private_state_snapshot(
                        memory_store=self.memory,
                        lesson_ledger=self.lessons,
                        objective_store=self.objectives,
                        agent_id=agent_id,
                        generation=generation,
                    )


if __name__ == "__main__":
    unittest.main()

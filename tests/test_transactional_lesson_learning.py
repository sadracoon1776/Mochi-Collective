"""Integration tests for signed human decisions flowing into runtime prompts."""
import tempfile
import unittest
from pathlib import Path

from mochi.core import LessonLedger, MemoryStore, MochiRuntime, PersonalityEngine
from mochi.transactional_approval_store import TransactionalApprovalStore


class TransactionalLessonLearningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = TransactionalApprovalStore(root / "approved.sqlite3")
        self.legacy = LessonLedger(root / "legacy-lessons.json")
        self.runtime = MochiRuntime(
            personality=PersonalityEngine(),
            lessons=self.legacy,
            memory=MemoryStore(root / "memory.json"),
            audit_path=root / "audit.json",
            registry_path=root / "agents.json",
            rehabilitation_path=root / "rehabilitation.json",
            objective_path=root / "objectives.json",
            workspace_path=root / "workspaces.json",
            action_proposal_path=root / "actions.json",
            internal_state_path=root / "internal-state.json",
            approved_lesson_store=self.store,
        )

    def tearDown(self):
        self.temp.cleanup()

    def stage_and_decide(self, *, quarantine_id, decision, nonce):
        staged = self.store.stage_once(
            nonce="stage-" + nonce,
            reviewer_id="operator-1",
            quarantine_id=quarantine_id,
            lesson=quarantine_id + " verified lesson",
            evidence="Authenticated staging.",
        )
        self.store.review_once(
            nonce="decision-" + nonce,
            reviewer_id="operator-1",
            lesson_id=staged["lesson_id"],
            decision=decision,
            note="Human review completed.",
        )
        return staged

    def test_only_human_accepted_transactional_lessons_enter_prompt(self):
        accepted = self.stage_and_decide(
            quarantine_id="candidate-accepted", decision="accepted", nonce="accepted-123456"
        )
        rejected = self.stage_and_decide(
            quarantine_id="candidate-rejected", decision="rejected", nonce="rejected-123456"
        )
        pending = self.store.stage_once(
            nonce="stage-pending-123456", reviewer_id="operator-1",
            quarantine_id="candidate-pending", lesson="Pending lesson",
            evidence="Awaiting decision.",
        )

        lessons = self.runtime._accepted_lessons_for_prompt()
        ids = {item["lesson_id"] for item in lessons}
        self.assertIn(accepted["lesson_id"], ids)
        self.assertNotIn(rejected["lesson_id"], ids)
        self.assertNotIn(pending["lesson_id"], ids)
        prompt = self.runtime.personality.build_prompt(accepted_lessons=lessons)
        self.assertIn("candidate-accepted verified lesson", prompt)
        self.assertNotIn("candidate-rejected verified lesson", prompt)
        self.assertNotIn("Pending lesson", prompt)

    def test_runtime_captures_explicit_proposal_as_untrusted(self):
        response = (
            "Useful answer.\n"
            '<mochi_lesson_proposal>{"lesson":"Check assumptions before concluding.","category":"reasoning"}</mochi_lesson_proposal>'
        )
        visible = self.runtime._capture_lesson_proposal(
            agent_id="mochi-agent", request_id="req-learning-001",
            task="Compare two explanations.", response=response,
        )
        self.assertEqual(visible, "Useful answer.")
        pending = self.store.list(status="pending_review")
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["lesson"], "Check assumptions before concluding.")
        self.assertEqual(pending[0]["trust"], "untrusted")
        self.assertEqual(self.store.accepted_lessons(), [])

    def test_runtime_ignores_malformed_or_multiple_proposal_blocks(self):
        malformed = '<mochi_lesson_proposal>{"lesson":}</mochi_lesson_proposal>'
        visible = self.runtime._capture_lesson_proposal(
            agent_id="mochi-agent", request_id="req-learning-002", task="Task", response=malformed,
        )
        self.assertEqual(visible, "")
        multiple = (
            '<mochi_lesson_proposal>{"lesson":"A","category":"x"}</mochi_lesson_proposal>'
            '<mochi_lesson_proposal>{"lesson":"B","category":"x"}</mochi_lesson_proposal>'
        )
        self.runtime._capture_lesson_proposal(
            agent_id="mochi-agent", request_id="req-learning-003", task="Task", response=multiple,
        )
        self.assertEqual(self.store.list(), [])

    def test_runtime_without_proposal_store_strips_suggestion_without_persisting(self):
        runtime = MochiRuntime(
            lessons=self.legacy, memory=MemoryStore(Path(self.temp.name) / "memory-no-proposal.json"),
            audit_path=Path(self.temp.name) / "audit-no-proposal.json",
            registry_path=Path(self.temp.name) / "agents-no-proposal.json",
            rehabilitation_path=Path(self.temp.name) / "rehab-no-proposal.json",
            objective_path=Path(self.temp.name) / "objectives-no-proposal.json",
            workspace_path=Path(self.temp.name) / "workspace-no-proposal.json",
            action_proposal_path=Path(self.temp.name) / "actions-no-proposal.json",
            internal_state_path=Path(self.temp.name) / "internal-no-proposal.json",
        )
        response = '<mochi_lesson_proposal>{"lesson":"A lesson","category":"general"}</mochi_lesson_proposal>'
        self.assertEqual(runtime._capture_lesson_proposal(agent_id="mochi", request_id="req-no-store", task="Task", response=response), "")
    def test_pending_agent_proposals_round_trip_without_acceptance(self):
        self.store.propose_lesson(
            proposal_id="wake-proposal-001", proposed_by="mochi-agent",
            lesson="Check source reliability.", category="research",
            evidence="Untrusted task excerpt.",
        )
        accepted = self.store.propose_lesson(
            proposal_id="wake-proposal-002", proposed_by="mochi-agent",
            lesson="Already reviewed.", category="general",
        )
        self.store.review_once(
            nonce="review-wake-proposal-002", reviewer_id="operator-1",
            lesson_id=accepted["lesson_id"], decision="accepted", note="Reviewed.",
        )
        self.store.stage_once(
            nonce="operator-stage-wake", reviewer_id="operator-1",
            quarantine_id="restored-candidate", lesson="Operator staged item",
            evidence="Not an agent proposal.",
        )

        exported = self.store.export_pending_proposals()
        self.assertEqual(len(exported), 1)
        self.assertEqual(exported[0]["proposal_id"], "wake-proposal-001")

        restored = TransactionalApprovalStore(Path(self.temp.name) / "restored.sqlite3")
        self.assertEqual(restored.restore_pending_proposals(exported), {"imported": 1, "skipped": 0})
        pending = restored.list(status="pending_review")
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["lesson"], "Check source reliability.")
        self.assertEqual(pending[0]["trust"], "untrusted")
        self.assertEqual(pending[0]["origin"], "agent_proposal")
        self.assertEqual(restored.accepted_lessons(), [])
        self.assertEqual(restored.restore_pending_proposals(exported), {"imported": 0, "skipped": 1})
        self.assertEqual(len(restored.list()), 1)

    def test_pending_proposal_restore_rejects_conflicting_or_duplicate_payloads(self):
        proposal = {
            "proposal_id": "stable-id", "proposed_by": "mochi-agent",
            "lesson": "Original candidate.", "category": "reasoning",
            "evidence": "Evidence excerpt.",
            "created_at": "2026-12-15T12:00:00+00:00",
        }
        restored = TransactionalApprovalStore(Path(self.temp.name) / "restore-conflict.sqlite3")
        self.assertEqual(restored.restore_pending_proposals([proposal]), {"imported": 1, "skipped": 0})
        changed = dict(proposal, lesson="Changed candidate.")
        with self.assertRaises(ValueError):
            restored.restore_pending_proposals([changed])
        with self.assertRaises(ValueError):
            restored.restore_pending_proposals([proposal, proposal])
        self.assertEqual(len(restored.list()), 1)
        self.assertEqual(restored.list()[0]["lesson"], "Original candidate.")

    def test_legacy_boolean_approvals_are_not_injected_into_prompts(self):
        legacy = self.legacy.record("Legacy approved guidance.")
        self.legacy.review(legacy["lesson_id"], accept=True, operator_authorized=True)
        lessons = self.runtime._accepted_lessons_for_prompt()
        self.assertFalse(any(item["lesson_id"] == legacy["lesson_id"] for item in lessons))

    def test_runtime_without_authenticated_store_loads_no_legacy_lessons(self):
        runtime = MochiRuntime(
            lessons=self.legacy,
            memory=MemoryStore(Path(self.temp.name) / "memory-no-store.json"),
            audit_path=Path(self.temp.name) / "audit-no-store.json",
            registry_path=Path(self.temp.name) / "agents-no-store.json",
            rehabilitation_path=Path(self.temp.name) / "rehab-no-store.json",
            objective_path=Path(self.temp.name) / "objectives-no-store.json",
            workspace_path=Path(self.temp.name) / "workspaces-no-store.json",
            action_proposal_path=Path(self.temp.name) / "actions-no-store.json",
            internal_state_path=Path(self.temp.name) / "internal-no-store.json",
        )
        self.assertEqual(runtime._accepted_lessons_for_prompt(), [])


if __name__ == "__main__":
    unittest.main()

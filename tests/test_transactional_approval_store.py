"""Tests for atomic SQLite approval consumption and staging."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mochi.transactional_approval_store import TransactionalApprovalStore


class TransactionalApprovalStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = TransactionalApprovalStore(Path(self.temp.name) / "approval.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def stage(self, nonce="nonce-0123456789abcdef", quarantine_id="agent-a:lesson:one"):
        return self.store.stage_once(
            nonce=nonce,
            reviewer_id="operator-1",
            quarantine_id=quarantine_id,
            lesson="A lesson to review.",
            evidence="Signed approval.",
        )

    def test_nonce_and_pending_lesson_are_committed_together(self):
        item = self.stage()
        self.assertEqual(item["status"], "pending_review")
        self.assertTrue(self.store.has_nonce("nonce-0123456789abcdef"))
        self.assertEqual(len(self.store.list()), 1)

    def test_replay_is_rejected_without_duplicate_lesson(self):
        self.stage()
        with self.assertRaises(PermissionError):
            self.stage()
        self.assertEqual(len(self.store.list()), 1)

    def test_duplicate_candidate_rolls_back_new_nonce(self):
        self.stage()
        with self.assertRaises(ValueError):
            self.stage(nonce="nonce-abcdef0123456789")
        self.assertFalse(self.store.has_nonce("nonce-abcdef0123456789"))
        self.assertEqual(len(self.store.list()), 1)

    def test_concurrent_replay_allows_exactly_one_commit(self):
        def attempt():
            try:
                self.stage()
                return "committed"
            except PermissionError:
                return "rejected"
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: attempt(), range(2)))
        self.assertEqual(sorted(outcomes), ["committed", "rejected"])
        self.assertEqual(len(self.store.list()), 1)

    def test_human_decision_is_recorded_once(self):
        item = self.stage()
        result = self.store.review_once(nonce="decision-nonce-012345", reviewer_id="operator-1", lesson_id=item["lesson_id"], decision="accepted", note="Reviewed.")
        self.assertEqual(result["status"], "accepted")
        self.assertEqual(self.store.list()[0]["status"], "accepted")
        self.assertEqual(len(self.store.list(status="pending_review")), 0)

    def test_second_decision_is_rejected_and_nonce_rolls_back(self):
        item = self.stage()
        self.store.review_once(nonce="decision-nonce-012345", reviewer_id="operator-1", lesson_id=item["lesson_id"], decision="rejected", note="Not supported.")
        with self.assertRaises(PermissionError):
            self.store.review_once(nonce="decision-nonce-abcdef", reviewer_id="operator-1", lesson_id=item["lesson_id"], decision="accepted", note="Changed mind.")
        self.assertFalse(self.store.has_nonce("decision-nonce-abcdef"))
        self.assertEqual(self.store.list()[0]["status"], "rejected")

    def test_invalid_content_is_rejected_before_transaction(self):
        with self.assertRaises(ValueError):
            self.store.stage_once(
                nonce="nonce-invalid-content",
                reviewer_id="operator-1",
                quarantine_id="candidate-1",
                lesson=" ",
                evidence="",
            )
        self.assertFalse(self.store.has_nonce("nonce-invalid-content"))


if __name__ == "__main__":
    unittest.main()

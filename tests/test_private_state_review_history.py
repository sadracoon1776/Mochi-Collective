"""Tests for append-only quarantine review history."""
import tempfile
import unittest
from pathlib import Path

from mochi.private_state_review_history import PrivateStateReviewHistory


def candidate():
    return {
        "quarantine_id": "agent-a:lessons:lesson-1",
        "record_type": "lesson",
        "status": "untrusted_quarantined",
        "trust": "untrusted",
        "content": "A previous lesson.",
    }


def evidence():
    return [{
        "evidence_id": "ev-1",
        "source": "test source",
        "stance": "support",
        "summary": "A supporting observation.",
    }]


class PrivateStateReviewHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "history.json"
        self.history = PrivateStateReviewHistory(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_appends_review_and_human_decision_as_separate_events(self):
        review = self.history.append_review(candidate(), evidence())
        decision = self.history.append_human_decision(
            candidate()["quarantine_id"], "agree_keep",
            reviewer_id="operator-1", note="Reviewed against current evidence.",
        )
        events = self.history.list()
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["event"]["recommendation"], "keep_candidate")
        self.assertFalse(events[0]["event"]["authoritative"])
        self.assertEqual(events[1]["event"]["decision"], "agree_keep")
        self.assertFalse(events[1]["event"]["authorization_verified"])
        self.assertEqual(decision["previous_hash"], review["record_hash"])

    def test_history_is_filterable_without_changing_chain(self):
        self.history.append_review(candidate(), evidence())
        self.history.append_human_decision(
            "agent-b:objectives:o-1", "defer", reviewer_id="operator-2"
        )
        self.assertEqual(len(self.history.list(quarantine_id=candidate()["quarantine_id"])), 1)
        self.assertEqual(len(self.history.list()), 2)

    def test_tampering_is_detected(self):
        self.history.append_review(candidate(), evidence())
        records = self.history.list()
        records[0]["event"]["recommendation"] = "reject_candidate"
        import json
        self.path.write_text(json.dumps(records), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.history.list()

    def test_invalid_decision_and_unbounded_note_are_rejected(self):
        with self.assertRaises(ValueError):
            self.history.append_human_decision("q-1", "approve", reviewer_id="operator")
        with self.assertRaises(ValueError):
            self.history.append_human_decision(
                "q-1", "defer", reviewer_id="operator", note="x" * 4001
            )

    def test_review_does_not_change_candidate(self):
        item = candidate()
        before = dict(item)
        self.history.append_review(item, evidence())
        self.assertEqual(item, before)
        self.assertEqual(item["status"], "untrusted_quarantined")
        self.assertEqual(item["trust"], "untrusted")


if __name__ == "__main__":
    unittest.main()

"""Tests for non-authoritative quarantine candidate review."""
import unittest

from mochi.private_state_review import review_quarantined_record


def candidate():
    return {
        "quarantine_id": "agent-a:lessons:lesson-1",
        "record_type": "lesson",
        "status": "untrusted_quarantined",
        "trust": "untrusted",
        "content": "A prior lesson.",
    }


def evidence(evidence_id, stance):
    return {
        "evidence_id": evidence_id,
        "source": "operator-provided test evidence",
        "stance": stance,
        "summary": "A bounded evidence summary.",
    }


class PrivateStateReviewTests(unittest.TestCase):
    def test_support_recommends_keep_but_does_not_approve(self):
        result = review_quarantined_record(candidate(), [evidence("ev-1", "support")])
        self.assertEqual(result["recommendation"], "keep_candidate")
        self.assertFalse(result["authoritative"])
        self.assertTrue(result["candidate_status_unchanged"])
        self.assertEqual(result["candidate_trust_unchanged"], "untrusted")

    def test_contradiction_recommends_rejection_for_human_review(self):
        result = review_quarantined_record(candidate(), [evidence("ev-2", "contradict")])
        self.assertEqual(result["recommendation"], "reject_candidate")
        self.assertFalse(result["authoritative"])

    def test_mixed_evidence_requires_more_review(self):
        result = review_quarantined_record(
            candidate(), [evidence("ev-1", "support"), evidence("ev-2", "contradict")]
        )
        self.assertEqual(result["recommendation"], "conflicting_evidence")

    def test_no_evidence_is_inconclusive(self):
        result = review_quarantined_record(candidate(), [])
        self.assertEqual(result["recommendation"], "needs_more_evidence")

    def test_only_quarantined_untrusted_candidates_are_reviewable(self):
        item = candidate()
        item["status"] = "accepted"
        with self.assertRaises(ValueError):
            review_quarantined_record(item, [])
        item = candidate()
        item["trust"] = "trusted"
        with self.assertRaises(ValueError):
            review_quarantined_record(item, [])

    def test_duplicate_or_invalid_evidence_is_rejected(self):
        with self.assertRaises(ValueError):
            review_quarantined_record(
                candidate(), [evidence("same", "support"), evidence("same", "contradict")]
            )
        with self.assertRaises(ValueError):
            review_quarantined_record(candidate(), [evidence("ev", "maybe")])

    def test_evidence_count_and_text_are_bounded(self):
        with self.assertRaises(ValueError):
            review_quarantined_record(
                candidate(), [evidence(f"ev-{i}", "support") for i in range(101)]
            )
        item = evidence("ev-long", "support")
        item["summary"] = "x" * 2001
        with self.assertRaises(ValueError):
            review_quarantined_record(candidate(), [item])


if __name__ == "__main__":
    unittest.main()

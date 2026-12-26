"""Tests for explainable knowledge confidence and source coverage."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mochi.evidence_review import EvidenceReviewQueue
from mochi.ingestion import KnowledgeLedger
from mochi.learning_proposals import LearningProposalStore
from mochi.knowledge_reconciliation import KnowledgeReconciliation
from mochi.knowledge_confidence import KnowledgeConfidence


class KnowledgeConfidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.ledger = KnowledgeLedger(root / "knowledge.json")
        self.reviews = EvidenceReviewQueue(self.ledger, root / "reviews.json")
        self.proposals = LearningProposalStore(self.ledger, self.reviews, root / "proposals.json")
        self.reconciliation = KnowledgeReconciliation(self.proposals, root / "curated.json")
        self.now = datetime(2026, 12, 25, tzinfo=timezone.utc)
        self.assessor = KnowledgeConfidence(
            self.reconciliation, self.ledger, self.reviews, clock=lambda: self.now
        )

    def tearDown(self):
        self.temp.cleanup()

    def _admit(self, statement, url, *, fetched_at=None):
        observation = self.ledger.ingest(
            source_url=url,
            content="A reviewed reference containing supporting material.",
            fetched_at=fetched_at or self.now.isoformat(),
        )["observation"]
        self.reviews.review(
            observation["observation_id"], "accept_for_reference",
            reason="Reviewed as reference material only.",
            operator_authorized=True,
        )
        proposal = self.proposals.create(
            observation["observation_id"], statement,
            rationale="Candidate statement for confidence assessment.",
            operator_authorized=True,
        )
        self.proposals.decide(
            proposal["proposal_id"], "approve_for_manual_use",
            reason="Approved for separate manual admission.",
            operator_authorized=True,
        )
        return self.reconciliation.admit_approved_proposal(
            proposal["proposal_id"], operator_authorized=True
        )

    def test_one_source_is_reported_without_claiming_truth(self):
        claim = self._admit(
            "Mochi stores private continuity in a local encrypted vault.",
            "https://one.example.org/reference",
        )
        result = self.assessor.assess(claim["claim_id"])
        self.assertEqual(result["confidence_status"], "single_source")
        self.assertEqual(result["source_count"], 1)
        self.assertIn("not factual truth", result["reliability_note"])

    def test_matching_claims_from_distinct_hosts_count_as_independent(self):
        statement = "Mochi stores private continuity in a local encrypted vault."
        first = self._admit(statement, "https://one.example.org/reference")
        self._admit(statement, "https://two.example.net/reference")
        result = self.assessor.assess(first["claim_id"])
        self.assertEqual(result["confidence_status"], "multiple_independent_sources")
        self.assertEqual(result["independent_source_count"], 2)

    def test_conflicting_claims_are_flagged_not_resolved(self):
        first = self._admit(
            "Mochi stores private continuity in a local encrypted vault.",
            "https://one.example.org/reference",
        )
        self._admit(
            "Mochi does not store private continuity in a local encrypted vault.",
            "https://two.example.net/reference",
        )
        result = self.assessor.assess(first["claim_id"])
        self.assertEqual(result["confidence_status"], "conflicting_sources")
        self.assertTrue(result["conflicts_with"])

    def test_old_evidence_is_outdated(self):
        old = (self.now - timedelta(days=500)).isoformat()
        claim = self._admit(
            "Mochi stores private continuity in a local encrypted vault.",
            "https://one.example.org/reference", fetched_at=old,
        )
        result = self.assessor.assess(claim["claim_id"])
        self.assertEqual(result["confidence_status"], "outdated")
        self.assertGreater(result["newest_source_age_days"], result["max_age_days"])

    def test_superseded_evidence_is_never_verified(self):
        claim = self._admit(
            "Mochi stores private continuity in a local encrypted vault.",
            "https://one.example.org/reference",
        )
        self.ledger.ingest(
            source_url="https://one.example.org/reference",
            content="A newer version of the source without the earlier statement.",
            fetched_at=self.now.isoformat(),
        )
        result = self.assessor.assess(claim["claim_id"])
        self.assertEqual(result["confidence_status"], "never_verified")
        self.assertEqual(result["reason"], "source_content_changed" if result["reason"] == "source_content_changed" else "source_revision_superseded")

    def test_unknown_claim_is_rejected(self):
        with self.assertRaises(KeyError):
            self.assessor.assess("claim-does-not-exist")


if __name__ == "__main__":
    unittest.main()

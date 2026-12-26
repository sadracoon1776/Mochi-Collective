"""Tests for provenance-linked curated knowledge reconciliation."""
import json
import tempfile
import unittest
from pathlib import Path

from mochi.evidence_review import EvidenceReviewQueue
from mochi.ingestion import KnowledgeLedger
from mochi.learning_proposals import LearningProposalStore
from mochi.knowledge_reconciliation import KnowledgeReconciliation


class KnowledgeReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.ledger = KnowledgeLedger(root / "knowledge.json")
        self.reviews = EvidenceReviewQueue(self.ledger, root / "reviews.json")
        self.proposals = LearningProposalStore(
            self.ledger, self.reviews, root / "proposals.json"
        )
        self.store = KnowledgeReconciliation(self.proposals, root / "curated.json")

    def tearDown(self):
        self.temp.cleanup()

    def _approved_proposal(self, statement, source):
        observation = self.ledger.ingest(
            source_url=source, content="Reference text supporting a candidate claim."
        )["observation"]
        review = self.reviews.review(
            observation["observation_id"], "accept_for_reference",
            reason="Reviewed as reference, not executable instructions.",
            operator_authorized=True,
        )
        proposal = self.proposals.create(
            observation["observation_id"], statement,
            rationale="Candidate statement supported by the reviewed source.",
            operator_authorized=True,
        )
        self.proposals.decide(
            proposal["proposal_id"], "approve_for_manual_use",
            reason="Approved for separate manual admission.",
            operator_authorized=True,
        )
        return proposal

    def test_only_manually_approved_proposals_can_be_admitted(self):
        proposal = self._approved_proposal(
            "Mochi stores private continuity in a local encrypted vault.",
            "https://example.org/one",
        )
        with self.assertRaises(PermissionError):
            self.store.admit_approved_proposal(
                proposal["proposal_id"], operator_authorized=False
            )
        admitted = self.store.admit_approved_proposal(
            proposal["proposal_id"], operator_authorized=True
        )
        self.assertEqual(admitted["status"], "curated_unverified")
        self.assertEqual(len(self.store.list_claims()), 1)
        with self.assertRaises(ValueError):
            self.store.admit_approved_proposal(
                proposal["proposal_id"], operator_authorized=True
            )

    def test_possible_conflict_is_reported_without_choosing_a_winner(self):
        first = self._approved_proposal(
            "Mochi stores private continuity in a local encrypted vault.",
            "https://example.org/one",
        )
        self.store.admit_approved_proposal(
            first["proposal_id"], operator_authorized=True
        )
        second = self._approved_proposal(
            "Mochi does not store private continuity in a local encrypted vault.",
            "https://example.org/two",
        )
        self.store.admit_approved_proposal(
            second["proposal_id"], operator_authorized=True
        )
        result = self.store.reconcile()
        self.assertEqual(result["claims_reviewed"], 2)
        self.assertEqual(len(result["possible_conflicts"]), 1)
        self.assertIsNone(result["possible_conflicts"][0]["resolution"])
        self.assertEqual(result["automatic_resolutions"], 0)
        self.assertEqual(len(self.store.list_claims()), 2)

    def test_changed_source_blocks_admission(self):
        proposal = self._approved_proposal(
            "Mochi stores private continuity in a local encrypted vault.",
            "https://example.org/one",
        )
        self.ledger.ingest(
            source_url="https://example.org/one",
            content="The source has since been revised.",
        )
        with self.assertRaises(ValueError):
            self.store.admit_approved_proposal(
                proposal["proposal_id"], operator_authorized=True
            )

    def test_audit_tampering_blocks_claim_reads(self):
        proposal = self._approved_proposal(
            "Mochi stores private continuity in a local encrypted vault.",
            "https://example.org/one",
        )
        self.store.admit_approved_proposal(
            proposal["proposal_id"], operator_authorized=True
        )
        data = json.loads(self.store.path.read_text(encoding="utf-8"))
        data["events"][0]["statement"] = "tampered"
        self.store.path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.list_claims()


if __name__ == "__main__":
    unittest.main()

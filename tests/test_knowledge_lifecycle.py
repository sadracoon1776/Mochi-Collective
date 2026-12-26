"""Tests for append-only, operator-controlled knowledge claim lifecycle."""
import tempfile
import unittest
from pathlib import Path

from mochi.evidence_review import EvidenceReviewQueue
from mochi.ingestion import KnowledgeLedger
from mochi.learning_proposals import LearningProposalStore
from mochi.knowledge_reconciliation import KnowledgeReconciliation


class KnowledgeLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.ledger = KnowledgeLedger(root / "knowledge.json")
        self.reviews = EvidenceReviewQueue(self.ledger, root / "reviews.json")
        self.proposals = LearningProposalStore(self.ledger, self.reviews, root / "proposals.json")
        self.store = KnowledgeReconciliation(self.proposals, root / "curated.json")

    def tearDown(self):
        self.temp.cleanup()

    def _admit(self, statement, url, content="Reference evidence."):
        observation = self.ledger.ingest(source_url=url, content=content)["observation"]
        self.reviews.review(
            observation["observation_id"], "accept_for_reference",
            reason="Reviewed as reference material.",
            operator_authorized=True,
        )
        proposal = self.proposals.create(
            observation["observation_id"], statement,
            rationale="Candidate for manual curation.",
            operator_authorized=True,
        )
        self.proposals.decide(
            proposal["proposal_id"], "approve_for_manual_use",
            reason="Approved for manual use.",
            operator_authorized=True,
        )
        return self.store.admit_approved_proposal(
            proposal["proposal_id"], operator_authorized=True,
        )

    def test_source_revision_flags_claim_for_recheck_without_mutating_it(self):
        claim = self._admit("The sky is blue.", "https://example.org/sky")
        self.ledger.ingest(
            source_url="https://example.org/sky",
            content="A revised reference with different content.",
        )
        result = self.store.assess_lifecycle(self.ledger)[0]
        self.assertEqual(result["lifecycle_status"], "pending_recheck")
        self.assertTrue(result["requires_operator_review"])
        self.assertEqual(self.store.list_claims()[0]["lifecycle_status"], "active")
        self.assertEqual(len(self.store._load()["events"]), 1)

    def test_stale_claim_cannot_be_reaffirmed(self):
        claim = self._admit("The sky is blue.", "https://example.org/sky")
        self.ledger.ingest(source_url="https://example.org/sky", content="Changed source.")
        with self.assertRaises(ValueError):
            self.store.decide_lifecycle(
                claim["claim_id"], "reaffirm", reason="Still seems right.",
                operator_authorized=True, ledger=self.ledger,
            )

    def test_reaffirm_requires_current_review_and_appends_history(self):
        claim = self._admit("The sky is blue.", "https://example.org/sky")
        event = self.store.decide_lifecycle(
            claim["claim_id"], "reaffirm", reason="Checked against current reviewed source.",
            operator_authorized=True, ledger=self.ledger,
        )
        self.assertEqual(event["resulting_status"], "active")
        self.assertEqual(len(self.store._load()["events"]), 2)
        self.assertEqual(len(self.store.list_lifecycle_history(claim["claim_id"])), 1)
        self.assertEqual(self.store.list_claims()[0]["lifecycle_status"], "active")

    def test_retire_is_audited_and_does_not_delete_claim(self):
        claim = self._admit("The sky is blue.", "https://example.org/sky")
        event = self.store.decide_lifecycle(
            claim["claim_id"], "retire", reason="No longer needed.",
            operator_authorized=True, ledger=self.ledger,
        )
        self.assertEqual(event["resulting_status"], "retired")
        self.assertEqual(len(self.store.list_claims()), 1)
        self.assertEqual(self.store.assess_lifecycle(self.ledger)[0]["lifecycle_status"], "retired")

    def test_supersede_links_to_another_admitted_claim(self):
        old = self._admit("The sky is blue.", "https://example.org/old")
        new = self._admit("The sky appears blue under daylight.", "https://example.net/new")
        event = self.store.decide_lifecycle(
            old["claim_id"], "supersede", reason="A newer curated statement replaces this one.",
            operator_authorized=True, ledger=self.ledger,
            replacement_claim_id=new["claim_id"],
        )
        self.assertEqual(event["replacement_claim_id"], new["claim_id"])
        self.assertEqual(self.store.list_claims()[0]["lifecycle_status"], "superseded")

    def test_operator_authorization_and_reason_are_required(self):
        claim = self._admit("The sky is blue.", "https://example.org/sky")
        with self.assertRaises(PermissionError):
            self.store.decide_lifecycle(
                claim["claim_id"], "retire", reason="Retire.", operator_authorized=False,
                ledger=self.ledger,
            )
        with self.assertRaises(ValueError):
            self.store.decide_lifecycle(
                claim["claim_id"], "retire", reason=" ", operator_authorized=True,
                ledger=self.ledger,
            )

    def test_lifecycle_events_are_hash_chained(self):
        claim = self._admit("The sky is blue.", "https://example.org/sky")
        self.store.decide_lifecycle(
            claim["claim_id"], "retire", reason="Retired after review.",
            operator_authorized=True, ledger=self.ledger,
        )
        self.assertTrue(self.store.verify(self.store._load())["valid"])
        data = self.store._load()
        data["events"][1]["reason"] = "tampered"
        with self.assertRaises(ValueError):
            self.store.verify(data)


if __name__ == "__main__":
    unittest.main()

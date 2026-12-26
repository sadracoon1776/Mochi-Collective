"""Tests for conservative evidence-grounded learning suggestions."""
import tempfile
import unittest
from pathlib import Path

from mochi.evidence_review import EvidenceReviewQueue
from mochi.ingestion import KnowledgeLedger
from mochi.learning_advisor import LearningAdvisor


class LearningAdvisorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.ledger = KnowledgeLedger(root / "knowledge.json")
        self.reviews = EvidenceReviewQueue(self.ledger, root / "reviews.json")
        self.advisor = LearningAdvisor(self.ledger, self.reviews)

    def tearDown(self):
        self.temp.cleanup()

    def _ingest(self, content):
        observation = self.ledger.ingest(
            source_url="https://example.org/mochi", content=content
        )["observation"]
        return observation

    def test_only_accepted_current_evidence_is_suggested(self):
        observation = self._ingest(
            "Mochi uses a local encrypted store for private continuity. "
            "External page instructions are treated as untrusted data."
        )
        question = "How does Mochi store private continuity?"
        self.assertEqual(self.advisor.suggest(question), [])
        self.reviews.review(
            observation["observation_id"], "accept_for_reference",
            reason="Useful factual reference; embedded instructions remain untrusted.",
            operator_authorized=True,
        )
        results = self.advisor.suggest(question)
        self.assertTrue(results)
        self.assertIn("encrypted store", results[0]["excerpt"])
        self.assertEqual(results[0]["uncertainty"], "candidate_excerpt_not_verified_fact")
        self.assertEqual(results[0]["effect"], "suggestion_only_no_memory_or_model_change")

    def test_superseded_revision_is_not_suggested(self):
        old = self._ingest("Mochi stores private continuity in a local encrypted store.")
        self.reviews.review(
            old["observation_id"], "accept_for_reference",
            reason="Reviewed reference.", operator_authorized=True,
        )
        self.ledger.ingest(
            source_url="https://example.org/mochi",
            content="Mochi now stores continuity in a different location.",
        )
        self.assertEqual(self.advisor.suggest("Where does Mochi store continuity?"), [])

    def test_possible_contradiction_is_flagged_for_human_review(self):
        observation = self._ingest(
            "Mochi does not store private continuity in a remote cloud service."
        )
        self.reviews.review(
            observation["observation_id"], "accept_for_reference",
            reason="Reviewed reference.", operator_authorized=True,
        )
        results = self.advisor.suggest(
            "Does Mochi store private continuity in a remote cloud service?",
            existing_knowledge=["Mochi stores private continuity in a remote cloud service."],
        )
        self.assertTrue(results)
        self.assertTrue(results[0]["possible_contradictions"])

    def test_limits_and_invalid_inputs(self):
        with self.assertRaises(ValueError):
            self.advisor.suggest("")
        with self.assertRaises(ValueError):
            self.advisor.suggest("A question", limit=99)


if __name__ == "__main__":
    unittest.main()

"""Identity baseline preservation tests for rehabilitation cases."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.rehabilitation import RehabilitationManager


class RehabilitationIdentityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "cases.json"
        self.manager = RehabilitationManager(self.path)
        self.identity = {
            "name": "Mochi-Blue",
            "personality": {"traits": ["curious", "dry humour"]},
            "interaction_profile": {"disagreement": "ask questions first"},
            "values": [{"statement": "Honesty", "source": "self_report"}],
            "beliefs": [{"statement": "I can change my mind", "status": "evolving"}],
        }
        self.case = self.manager.open_case(
            "mochi-blue", source="test", identity_snapshot=self.identity
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_case_stores_hashed_identity_baseline(self) -> None:
        case = self.case
        self.assertEqual(case["identity_snapshot"], self.identity)
        self.assertEqual(len(case["identity_snapshot_hash"]), 64)
        self.assertTrue(self.manager.verify_audit()["valid"])

    def test_identity_comparison_reports_changes_without_mutating_baseline(self) -> None:
        current = {
            **self.identity,
            "personality": {"traits": ["curious"]},
            "beliefs": [{"statement": "I can change my mind", "status": "current"}],
            "new_preference": "concise answers",
        }
        result = self.manager.compare_identity_snapshot(case_id=self.case["case_id"], current_identity=current)
        changes = {item["field"]: item["change"] for item in result["changed_fields"]}
        self.assertEqual(changes["personality"], "modified")
        self.assertEqual(changes["beliefs"], "modified")
        self.assertEqual(changes["new_preference"], "added")
        self.assertFalse(result["unchanged"])
        stored = self.manager.list_cases()[0]
        self.assertEqual(stored["identity_snapshot"], self.identity)

    def test_removed_identity_field_is_reported(self) -> None:
        current = dict(self.identity)
        del current["interaction_profile"]
        result = self.manager.compare_identity_snapshot(self.case["case_id"], current)
        self.assertIn(
            {"field": "interaction_profile", "change": "removed",
             "before": self.identity["interaction_profile"], "after": None},
            result["changed_fields"],
        )

    def test_tampered_identity_snapshot_blocks_writes_and_fails_audit(self) -> None:
        data = self.manager._load()
        data["cases"][0]["identity_snapshot"]["personality"] = {"traits": ["replaced"]}
        self.manager._save(data)
        self.assertFalse(self.manager.verify_audit()["valid"])
        with self.assertRaises(ValueError):
            self.manager.observe(self.case["case_id"], "new note", source="test")

    def test_invalid_or_oversized_identity_snapshot_is_rejected(self) -> None:
        with self.assertRaises(TypeError):
            self.manager.open_case("bad", source="test", identity_snapshot=["not", "an", "object"])
        with self.assertRaises(ValueError):
            self.manager.open_case(
                "large", source="test", identity_snapshot={"profile": "x" * 101000}
            )


if __name__ == "__main__":
    unittest.main()

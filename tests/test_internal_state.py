"""Tests for per-agent functional internal state tracking."""

import json
import unittest

from mochi.internal_state import InternalStateStore, STATE_DIMENSIONS


class InternalStateStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = __import__("tempfile").TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        from pathlib import Path
        self.path = Path(self.temp_dir.name) / "state.json"
        self.store = InternalStateStore(self.path)

    def test_new_agent_state_starts_unknown(self):
        state = self.store.read("mochi-a")
        self.assertEqual(state["agent_id"], "mochi-a")
        self.assertEqual(state["values"], {name: None for name in STATE_DIMENSIONS})
        self.assertIsNone(state["updated_at"])

    def test_partial_updates_preserve_other_dimensions_and_persist(self):
        first = self.store.update(
            "mochi-a", {"curiosity": 0.8, "uncertainty": 0.6},
            source="runtime_estimate",
            rationale="The task has unanswered questions.",
        )
        self.assertEqual(first["values"]["curiosity"], 0.8)
        self.assertEqual(first["values"]["uncertainty"], 0.6)
        self.assertIsNone(first["values"]["confidence"])

        second = self.store.update(
            "mochi-a", {"confidence": 0.4}, source="review",
            rationale="Evidence is incomplete.",
        )
        self.assertEqual(second["values"]["curiosity"], 0.8)
        self.assertEqual(second["values"]["uncertainty"], 0.6)
        self.assertEqual(second["values"]["confidence"], 0.4)
        self.assertEqual(InternalStateStore(self.path).read("mochi-a")["values"], second["values"])

    def test_agent_states_are_isolated(self):
        self.store.update("mochi-a", {"focus": 0.9}, source="test")
        self.assertIsNone(self.store.read("mochi-b")["values"]["focus"])
        self.assertEqual(self.store.read("mochi-a")["values"]["focus"], 0.9)

    def test_invalid_measurements_are_rejected(self):
        invalid = [
            {"unknown_dimension": 0.5}, {"curiosity": -0.1},
            {"curiosity": 1.1}, {"curiosity": float("nan")},
            {"curiosity": float("inf")}, {"curiosity": True},
            {"curiosity": "high"}, {},
        ]
        for measurements in invalid:
            with self.subTest(measurements=measurements):
                with self.assertRaises((TypeError, ValueError)):
                    self.store.update("mochi-a", measurements, source="test")

    def test_source_is_required(self):
        with self.assertRaises(ValueError):
            self.store.update("mochi-a", {"curiosity": 0.5}, source=" ")

    def test_invalid_store_shape_is_rejected(self):
        self.path.write_text(json.dumps([]), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.read("mochi-a")


class InternalStateEstimatorTests(unittest.TestCase):
    def setUp(self):
        from mochi.internal_state import InternalStateEstimator
        self.estimator = InternalStateEstimator()
        self.telemetry = {
            "unanswered_questions": 2,
            "missing_evidence": 1,
            "conflicting_evidence": 0,
            "evidence_quality": 0.8,
            "active_tasks": 2,
            "pending_subtasks": 3,
            "context_load": 0.4,
            "objective_alignment": 0.9,
            "blocked_dependencies": 0,
        }

    def test_estimates_are_bounded_and_explainable(self):
        result = self.estimator.estimate(self.telemetry)
        self.assertEqual(result["source"], "task_telemetry_v1")
        self.assertFalse(result["is_subjective_experience_claim"])
        self.assertEqual(set(result["values"]), set(STATE_DIMENSIONS))
        for value in result["values"].values():
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)
        self.assertIn("missing evidence", result["rationale"]["uncertainty"])

    def test_blocked_dependencies_reduce_readiness(self):
        unblocked = self.estimator.estimate(self.telemetry)["values"]["readiness"]
        blocked_input = dict(self.telemetry, blocked_dependencies=1)
        blocked = self.estimator.estimate(blocked_input)["values"]["readiness"]
        self.assertAlmostEqual(blocked, unblocked * 0.5, places=4)

    def test_missing_or_extra_telemetry_is_rejected(self):
        with self.assertRaises(ValueError):
            self.estimator.estimate({"unanswered_questions": 1})
        with self.assertRaises(ValueError):
            self.estimator.estimate(dict(self.telemetry, mystery=1))

    def test_invalid_telemetry_is_rejected(self):
        invalid = dict(self.telemetry, active_tasks=-1)
        with self.assertRaises(ValueError):
            self.estimator.estimate(invalid)
        invalid = dict(self.telemetry, evidence_quality=1.5)
        with self.assertRaises(ValueError):
            self.estimator.estimate(invalid)


if __name__ == "__main__":
    unittest.main()

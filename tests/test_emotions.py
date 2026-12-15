"""Tests for per-agent affective state tracking."""

import json
import tempfile
import unittest
from pathlib import Path

from mochi.emotions import EMOTIONS, EmotionStore


class EmotionStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.path = Path(self.temp_dir.name) / "emotions.json"
        self.store = EmotionStore(self.path)

    def test_new_agent_starts_with_unknown_emotions(self):
        state = self.store.read("mochi-a")
        self.assertEqual(state["agent_id"], "mochi-a")
        self.assertEqual(set(state["intensities"]), EMOTIONS)
        self.assertTrue(all(value is None for value in state["intensities"].values()))
        self.assertFalse(state["is_subjective_experience_claim"])

    def test_updates_are_partial_and_persisted(self):
        first = self.store.update(
            "mochi-a", {"happy": 0.8, "curious": 0.6},
            source="agent_reflection", rationale="A successful discovery was recorded.",
        )
        self.assertEqual(first["intensities"]["happy"], 0.8)
        self.assertIsNone(first["intensities"]["sad"])
        second = self.store.update(
            "mochi-a", {"sad": 0.3}, source="agent_reflection",
            rationale="A setback was recorded.",
        )
        self.assertEqual(second["intensities"]["happy"], 0.8)
        self.assertEqual(second["intensities"]["sad"], 0.3)
        self.assertEqual(len(EmotionStore(self.path).read("mochi-a")["history"]), 2)

    def test_zero_is_distinct_from_unknown(self):
        state = self.store.update(
            "mochi-a", {"angry": 0.0}, source="review",
            rationale="Anger was explicitly assessed as absent.",
        )
        self.assertEqual(state["intensities"]["angry"], 0.0)
        self.assertIsNone(state["intensities"]["anxious"])

    def test_agents_are_isolated(self):
        self.store.update(
            "mochi-a", {"happy": 0.9}, source="test", rationale="Agent A update.",
        )
        self.assertIsNone(self.store.read("mochi-b")["intensities"]["happy"])

    def test_invalid_levels_are_rejected(self):
        invalid = [
            {"unknown": 0.5}, {"happy": -0.1}, {"sad": 1.1},
            {"angry": float("nan")}, {"anxious": float("inf")},
            {"happy": True}, {"happy": "high"}, {},
        ]
        for levels in invalid:
            with self.subTest(levels=levels):
                with self.assertRaises((TypeError, ValueError)):
                    self.store.update(
                        "mochi-a", levels, source="test", rationale="Validation test.",
                    )

    def test_source_and_rationale_are_required(self):
        with self.assertRaises(ValueError):
            self.store.update("mochi-a", {"happy": 0.5}, source=" ", rationale="test")
        with self.assertRaises(ValueError):
            self.store.update("mochi-a", {"happy": 0.5}, source="test", rationale=" ")

    def test_history_is_bounded(self):
        for index in range(105):
            self.store.update(
                "mochi-a", {"happy": (index % 10) / 10},
                source="test", rationale=f"Recorded update {index}.",
            )
        self.assertEqual(len(self.store.read("mochi-a")["history"]), 100)

    def test_invalid_store_shape_is_rejected(self):
        self.path.write_text(json.dumps([]), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.read("mochi-a")


if __name__ == "__main__":
    unittest.main()

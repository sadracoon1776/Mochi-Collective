"""Tests for privacy-minimal runtime task telemetry."""

import unittest

from mochi.runtime_telemetry import RuntimeTelemetryCollector


class RuntimeTelemetryCollectorTests(unittest.TestCase):
    def setUp(self):
        self.collector = RuntimeTelemetryCollector()

    def test_tracks_task_lifecycle_without_storing_content(self):
        started = self.collector.task_started("agent-a", 123)
        self.assertEqual(started["active_tasks"], 1)
        self.assertEqual(started["started_tasks"], 1)
        self.assertEqual(started["total_input_characters"], 123)
        self.assertNotIn("task", started)
        completed = self.collector.task_finished("agent-a", outcome="completed")
        self.assertEqual(completed["active_tasks"], 0)
        self.assertEqual(completed["completed_tasks"], 1)

    def test_tracks_concurrency_and_failure_separately(self):
        self.collector.task_started("agent-a", 10)
        self.collector.task_started("agent-a", 20)
        self.collector.task_finished("agent-a", outcome="failed")
        state = self.collector.snapshot("agent-a")
        self.assertEqual(state["active_tasks"], 1)
        self.assertEqual(state["max_concurrent_tasks"], 2)
        self.assertEqual(state["failed_tasks"], 1)
        self.assertEqual(state["completed_tasks"], 0)

    def test_agents_are_isolated(self):
        self.collector.task_started("agent-a", 10)
        self.assertEqual(self.collector.snapshot("agent-b")["active_tasks"], 0)

    def test_rejects_invalid_events(self):
        for count in (-1, True, 1.5):
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.collector.task_started("agent-a", count)
        with self.assertRaises(ValueError):
            self.collector.task_finished("agent-a", outcome="completed")
        with self.assertRaises(ValueError):
            self.collector.task_started("agent-a", 1)
            self.collector.task_finished("agent-a", outcome="unknown")

    def test_rejects_unbalanced_completion(self):
        with self.assertRaises(ValueError):
            self.collector.task_finished("agent-a", outcome="failed")


if __name__ == "__main__":
    unittest.main()

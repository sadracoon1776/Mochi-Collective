"""Regression tests for bounded autonomous reasoning cycles."""
import unittest

from mochi.autonomy import AutonomousAgent, DEFAULT_CYCLE_TASK


class FakeRuntime:
    def __init__(self):
        self.calls = []

    def dispatch(self, agent_id, task):
        self.calls.append((agent_id, task))
        return {
            "agent_id": agent_id,
            "status": "completed",
            "response": "I reviewed my current work.",
            "created_at": f"cycle-{len(self.calls)}",
        }


class FailingRuntime:
    def dispatch(self, agent_id, task):
        raise RuntimeError("provider unavailable")


class AutonomousAgentTests(unittest.TestCase):
    def test_single_cycle_uses_runtime_dispatch(self):
        runtime = FakeRuntime()
        agent = AutonomousAgent(runtime, "mochi")
        result = agent.cycle()
        self.assertEqual(result["status"], "completed")
        self.assertEqual(runtime.calls, [("mochi", DEFAULT_CYCLE_TASK)])
        self.assertEqual(agent.status()["cycles_completed"], 1)
        self.assertEqual(agent.status()["state"], "idle")

    def test_run_is_finite_and_counts_cycles(self):
        runtime = FakeRuntime()
        agent = AutonomousAgent(runtime, "mochi")
        results = agent.run(max_cycles=3, interval_seconds=0)
        self.assertEqual(len(results), 3)
        self.assertEqual(len(runtime.calls), 3)
        self.assertEqual(agent.status()["cycles_completed"], 3)
        self.assertEqual(agent.status()["state"], "completed")

    def test_custom_task_is_passed_to_runtime(self):
        runtime = FakeRuntime()
        agent = AutonomousAgent(runtime, "mochi")
        agent.cycle("Review one pending objective.")
        self.assertEqual(runtime.calls[0][1], "Review one pending objective.")

    def test_invalid_identity_runtime_and_task_are_rejected(self):
        with self.assertRaises(ValueError):
            AutonomousAgent(FakeRuntime(), " ")
        with self.assertRaises(TypeError):
            AutonomousAgent(object(), "mochi")
        agent = AutonomousAgent(FakeRuntime(), "mochi")
        for kwargs in (
            {"max_cycles": 0},
            {"max_cycles": 101},
            {"interval_seconds": -1},
            {"interval_seconds": 3601},
            {"task": ""},
        ):
            with self.assertRaises(ValueError):
                agent.run(**kwargs)

    def test_failure_is_reported_and_not_counted_as_success(self):
        agent = AutonomousAgent(FailingRuntime(), "mochi")
        with self.assertRaises(RuntimeError):
            agent.cycle()
        status = agent.status()
        self.assertEqual(status["state"], "failed")
        self.assertEqual(status["last_error"], "RuntimeError")
        self.assertEqual(status["cycles_completed"], 0)

    def test_stop_request_stops_between_cycles(self):
        runtime = FakeRuntime()
        agent = AutonomousAgent(runtime, "mochi")
        original_dispatch = runtime.dispatch

        def stop_after_first(agent_id, task):
            result = original_dispatch(agent_id, task)
            agent.request_stop()
            return result

        runtime.dispatch = stop_after_first
        results = agent.run(max_cycles=5, interval_seconds=0)
        self.assertEqual(len(results), 1)
        self.assertEqual(agent.status()["state"], "stopped")


if __name__ == "__main__":
    unittest.main()

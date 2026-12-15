"""Tests for agent-owned task planning."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.core import MochiRuntime
from mochi.task_planning import AgentTaskPlanner
from mochi.workspace import AgentWorkspace, AgentWorkspaceStore


class AgentTaskPlanningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="mochi-plans-")
        self.path = Path(self.temp.name) / "workspaces.json"
        self.store = AgentWorkspaceStore(self.path)
        self.planner = AgentTaskPlanner(AgentWorkspace(self.store, "agent-a"))

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_plan_persists_in_private_workspace(self) -> None:
        plan = self.planner.create_plan("Build perception", ["Connect image source", "Review frames"], rationale="Start with a safe read-only source.")
        restarted = AgentTaskPlanner(AgentWorkspace(AgentWorkspaceStore(self.path), "agent-a"))
        self.assertEqual(restarted.get_plan(plan["plan_id"])["title"], "Build perception")
        self.assertEqual(len(restarted.list_plans()), 1)
        self.assertIn(f"plans/{plan['plan_id']}.json", [item["path"] for item in self.store.list_files("agent-a")])

    def test_steps_can_be_revised_reordered_and_tracked(self) -> None:
        plan = self.planner.create_plan("Test plan", ["First", "Second"])
        first, second = plan["steps"]
        self.planner.revise_step(plan["plan_id"], first["step_id"], title="Revised first", details="Keep it read-only.")
        reordered = self.planner.reorder_steps(plan["plan_id"], [second["step_id"], first["step_id"]])
        self.assertEqual(reordered["steps"][0]["step_id"], second["step_id"])
        updated = self.planner.update_step(plan["plan_id"], second["step_id"], "in_progress", note="Working on this.")
        self.assertEqual(updated["steps"][0]["status"], "in_progress")
        self.assertEqual(updated["steps"][0]["note"], "Working on this.")

    def test_plan_completes_only_when_all_steps_complete(self) -> None:
        plan = self.planner.create_plan("Finish work", ["One", "Two"])
        with self.assertRaises(ValueError):
            self.planner.set_plan_status(plan["plan_id"], "completed")
        for step in plan["steps"]:
            updated = self.planner.update_step(plan["plan_id"], step["step_id"], "completed")
        self.assertEqual(updated["status"], "completed")
        self.assertEqual(self.planner.set_plan_status(plan["plan_id"], "paused")["status"], "paused")

    def test_invalid_steps_statuses_and_reordering_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.planner.create_plan("Empty plan", [])
        plan = self.planner.create_plan("Valid plan", ["One", "Two"])
        with self.assertRaises(ValueError):
            self.planner.update_step(plan["plan_id"], plan["steps"][0]["step_id"], "teleport")
        with self.assertRaises(ValueError):
            self.planner.reorder_steps(plan["plan_id"], [plan["steps"][0]["step_id"]])
        with self.assertRaises(ValueError):
            self.planner.get_plan("../escape")

    def test_plans_are_private_to_the_workspace_owner(self) -> None:
        plan = self.planner.create_plan("Private plan", ["Do not share"])
        other = AgentTaskPlanner(AgentWorkspace(self.store, "agent-b"))
        self.assertEqual(other.list_plans(), [])
        with self.assertRaises(KeyError):
            other.get_plan(plan["plan_id"])

    def test_runtime_hands_planning_tools_to_opt_in_adapter_and_revokes_them(self) -> None:
        class PlanningAdapter:
            def __init__(self) -> None:
                self.planning_tools = None

            def generate(self, *, system_prompt: str, message: str) -> str:
                raise AssertionError("Planning adapter should use its explicit tool contract.")

            def generate_with_planning(
                self, *, system_prompt: str, message: str,
                objective_tools: object, memory_tools: object,
                workspace_tools: object, planning_tools: object,
            ) -> str:
                self.planning_tools = planning_tools
                plan = planning_tools.create_plan("Agent plan", ["Inspect code", "Write tests"])
                return plan["plan_id"]

        runtime = MochiRuntime(
            workspace_path=self.path,
            registry_path=Path(self.temp.name) / "agents.json",
            audit_path=Path(self.temp.name) / "audit.json",
        )
        identity = {"name": "Planning Agent"}
        runtime.introduce_agent(agent_id="agent-a", identity=identity, declared_capabilities=["text_generation"])
        runtime.evaluate_agent("agent-a")
        adapter = PlanningAdapter()
        runtime.register_agent(agent_id="agent-a", identity=identity, adapter=adapter, consent=True, operator_authorized=True)
        result = runtime.dispatch("agent-a", "Make a plan.")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(adapter.planning_tools.get_plan(result["response"])["title"], "Agent plan")
        runtime.disconnect_agent("agent-a")
        with self.assertRaises(PermissionError):
            adapter.planning_tools.list_plans()


if __name__ == "__main__":
    unittest.main()

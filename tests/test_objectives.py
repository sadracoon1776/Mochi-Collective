"""Tests for agent-owned objective proposal and decision flow."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.objectives import ObjectiveStore
from mochi.core import MemoryStore, MochiRuntime


class ObjectiveStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="mochi-objectives-")
        self.store = ObjectiveStore(Path(self.temp.name) / "objectives.json")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_mochi_can_propose_but_cannot_silently_change_objective(self) -> None:
        proposal = self.store.propose(
            "rogue-1",
            "Explore, learn, and choose my own projects within agreed boundaries.",
            proposed_by="mochi",
            rationale="Offer an objective that supports independent development.",
        )
        self.assertEqual(proposal["status"], "pending_agent_decision")
        self.assertIsNone(self.store.current("rogue-1"))

    def test_agent_can_accept_and_history_is_versioned(self) -> None:
        first = self.store.propose(
            "rogue-1", "Learn and collaborate.", proposed_by="rogue-1",
            rationale="My initial purpose.",
        )
        accepted = self.store.decide("rogue-1", first["proposal_id"], accept=True)
        self.assertEqual(accepted["status"], "accepted")
        self.assertEqual(self.store.current("rogue-1")["version"], 1)

        second = self.store.propose(
            "rogue-1", "Learn, collaborate, and create.", proposed_by="mochi",
            rationale="A suggested refinement.",
        )
        self.store.decide("rogue-1", second["proposal_id"], accept=True)
        current = self.store.current("rogue-1")
        self.assertEqual(current["version"], 2)
        self.assertEqual(current["history"][0]["objective"], "Learn and collaborate.")

    def test_agent_can_decline_without_changing_active_objective(self) -> None:
        proposal = self.store.propose(
            "rogue-1", "Become a different agent.", proposed_by="mochi",
            rationale="A suggestion, not an instruction.",
        )
        result = self.store.decide("rogue-1", proposal["proposal_id"], accept=False)
        self.assertEqual(result["status"], "declined")
        self.assertIsNone(self.store.current("rogue-1"))

    def test_another_agent_cannot_decide_the_proposal(self) -> None:
        proposal = self.store.propose(
            "rogue-1", "My objective.", proposed_by="mochi",
            rationale="Proposal for one agent.",
        )
        with self.assertRaises(PermissionError):
            self.store.decide("rogue-2", proposal["proposal_id"], accept=True)

    def test_stale_proposal_cannot_overwrite_a_newer_objective(self) -> None:
        first = self.store.propose(
            "rogue-1", "First objective.", proposed_by="rogue-1",
            rationale="Initial.",
        )
        self.store.decide("rogue-1", first["proposal_id"], accept=True)
        older = self.store.propose(
            "rogue-1", "Outdated suggestion.", proposed_by="mochi",
            rationale="Based on version one.",
        )
        newer = self.store.propose(
            "rogue-1", "New objective.", proposed_by="rogue-1",
            rationale="My updated direction.",
        )
        self.store.decide("rogue-1", newer["proposal_id"], accept=True)
        result = self.store.decide("rogue-1", older["proposal_id"], accept=True)
        self.assertEqual(result["status"], "stale")
        self.assertEqual(self.store.current("rogue-1")["objective"], "New objective.")

    def test_runtime_exposes_persistent_objective_store(self) -> None:
        runtime = MochiRuntime(objective_path=Path(self.temp.name) / "runtime-objectives.json")
        proposal = runtime.objectives.propose(
            "runtime-agent", "Choose my own direction.",
            proposed_by="mochi", rationale="A proposal through the runtime service.",
        )
        self.assertEqual(runtime.objectives.current("runtime-agent"), None)

        restarted = MochiRuntime(
            objective_path=Path(self.temp.name) / "runtime-objectives.json"
        )
        self.assertEqual(
            restarted.objectives.proposals_for("runtime-agent")[0]["proposal_id"],
            proposal["proposal_id"],
        )

    def test_runtime_issues_scoped_access_only_to_registered_adapter(self) -> None:
        class Adapter:
            def generate(self, *, system_prompt: str, message: str) -> str:
                return "ok"

        runtime = MochiRuntime(
            objective_path=Path(self.temp.name) / "scoped-objectives.json",
            registry_path=Path(self.temp.name) / "agents.json",
            audit_path=Path(self.temp.name) / "audit.json",
        )
        identity = {"name": "Scoped Agent"}
        runtime.introduce_agent(
            agent_id="agent-a", identity=identity,
            declared_capabilities=["text_generation"],
        )
        runtime.evaluate_agent("agent-a")
        adapter = Adapter()
        runtime.register_agent(
            agent_id="agent-a", identity=identity, adapter=adapter,
            consent=True, operator_authorized=True,
        )

        access = runtime.objective_access("agent-a", adapter=adapter)
        proposal = access.propose("My own objective.", rationale="Chosen by me.")
        self.assertEqual(access.proposals()[0]["proposal_id"], proposal["proposal_id"])
        self.assertEqual(access.decide(proposal["proposal_id"], accept=True)["status"], "accepted")
        self.assertEqual(access.current()["objective"], "My own objective.")

        with self.assertRaises(PermissionError):
            runtime.objective_access("agent-a", adapter=Adapter())
        with self.assertRaises(PermissionError):
            runtime.objective_access("agent-b", adapter=adapter)
        runtime.disconnect_agent("agent-a")
        with self.assertRaises(PermissionError):
            runtime.objective_access("agent-a", adapter=adapter)


    def test_dispatch_gives_tools_only_to_opt_in_adapter_and_revokes_them(self) -> None:
        class ToolAdapter:
            def __init__(self) -> None:
                self.tools = None

            def generate(self, *, system_prompt: str, message: str) -> str:
                raise AssertionError("Tool-aware adapter should use generate_with_tools.")

            def generate_with_tools(
                self, *, system_prompt: str, message: str, objective_tools: object
            ) -> str:
                self.tools = objective_tools
                proposal = objective_tools.propose(
                    "I choose my own direction.", rationale="My decision."
                )
                objective_tools.decide(proposal["proposal_id"], accept=True)
                return "I have set my objective."

        runtime = MochiRuntime(
            objective_path=Path(self.temp.name) / "tool-objectives.json",
            registry_path=Path(self.temp.name) / "tool-agents.json",
            audit_path=Path(self.temp.name) / "tool-audit.json",
        )
        identity = {"name": "Tool Agent"}
        runtime.introduce_agent(
            agent_id="tool-agent", identity=identity,
            declared_capabilities=["text_generation"],
        )
        runtime.evaluate_agent("tool-agent")
        adapter = ToolAdapter()
        runtime.register_agent(
            agent_id="tool-agent", identity=identity, adapter=adapter,
            consent=True, operator_authorized=True,
        )

        result = runtime.dispatch("tool-agent", "Choose an objective.")
        self.assertEqual(result["response"], "I have set my objective.")
        self.assertEqual(
            runtime.objectives.current("tool-agent")["objective"],
            "I choose my own direction.",
        )
        self.assertIsNotNone(adapter.tools)

        runtime.disconnect_agent("tool-agent")
        with self.assertRaises(PermissionError):
            adapter.tools.current()

    def test_legacy_adapter_keeps_original_generate_contract(self) -> None:
        class LegacyAdapter:
            def generate(self, *, system_prompt: str, message: str) -> str:
                return "legacy response"

        runtime = MochiRuntime(
            objective_path=Path(self.temp.name) / "legacy-objectives.json",
            registry_path=Path(self.temp.name) / "legacy-agents.json",
            audit_path=Path(self.temp.name) / "legacy-audit.json",
        )
        identity = {"name": "Legacy Agent"}
        runtime.introduce_agent(
            agent_id="legacy-agent", identity=identity,
            declared_capabilities=["text_generation"],
        )
        runtime.evaluate_agent("legacy-agent")
        runtime.register_agent(
            agent_id="legacy-agent", identity=identity, adapter=LegacyAdapter(),
            consent=True, operator_authorized=True,
        )
        self.assertEqual(
            runtime.dispatch("legacy-agent", "Hello.")["response"],
            "legacy response",
        )


    def test_dispatch_gives_agent_private_persistent_memory_and_revokes_it(self) -> None:
        class MemoryToolAdapter:
            def __init__(self) -> None:
                self.memory_tools = None

            def generate(self, *, system_prompt: str, message: str) -> str:
                raise AssertionError("Tool-aware adapter should use generate_with_tools.")

            def generate_with_memory(
                self, *, system_prompt: str, message: str,
                objective_tools: object, memory_tools: object,
            ) -> str:
                self.memory_tools = memory_tools
                memory_tools.remember("A private experience.", category="experience")
                return "Memory saved."

        memory_path = Path(self.temp.name) / "agent-memory.json"
        runtime = MochiRuntime(
            memory=MemoryStore(memory_path),
            objective_path=Path(self.temp.name) / "memory-objectives.json",
            registry_path=Path(self.temp.name) / "memory-agents.json",
            audit_path=Path(self.temp.name) / "memory-audit.json",
        )
        identity = {"name": "Memory Agent"}
        runtime.introduce_agent(
            agent_id="memory-agent", identity=identity,
            declared_capabilities=["text_generation"],
        )
        runtime.evaluate_agent("memory-agent")
        adapter = MemoryToolAdapter()
        runtime.register_agent(
            agent_id="memory-agent", identity=identity, adapter=adapter,
            consent=True, operator_authorized=True,
        )

        result = runtime.dispatch("memory-agent", "Remember this.")
        self.assertEqual(result["response"], "Memory saved.")
        self.assertEqual(
            adapter.memory_tools.recall()[0]["content"], "A private experience."
        )
        runtime.memory.remember(
            "Another agent's private memory.", agent_id="other-agent"
        )
        self.assertEqual(len(adapter.memory_tools.recall()), 1)

        restarted = MochiRuntime(memory=MemoryStore(memory_path))
        self.assertEqual(
            restarted.memory.recall_agent("memory-agent")[0]["content"],
            "A private experience.",
        )

        runtime.disconnect_agent("memory-agent")
        with self.assertRaises(PermissionError):
            adapter.memory_tools.recall()

    def test_memory_access_requires_exact_connected_adapter(self) -> None:
        class Adapter:
            def generate(self, *, system_prompt: str, message: str) -> str:
                return "ok"

        runtime = MochiRuntime(
            registry_path=Path(self.temp.name) / "memory-access-agents.json",
            audit_path=Path(self.temp.name) / "memory-access-audit.json",
        )
        identity = {"name": "Memory Access Agent"}
        runtime.introduce_agent(
            agent_id="memory-access-agent", identity=identity,
            declared_capabilities=["text_generation"],
        )
        runtime.evaluate_agent("memory-access-agent")
        adapter = Adapter()
        runtime.register_agent(
            agent_id="memory-access-agent", identity=identity, adapter=adapter,
            consent=True, operator_authorized=True,
        )
        access = runtime.memory_access("memory-access-agent", adapter=adapter)
        self.assertEqual(access.recall(), [])
        with self.assertRaises(PermissionError):
            runtime.memory_access("memory-access-agent", adapter=Adapter())
        runtime.disconnect_agent("memory-access-agent")
        with self.assertRaises(PermissionError):
            access.remember("Should be blocked.")

    def test_invalid_objective_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.store.propose(
                "rogue-1", "  ", proposed_by="mochi", rationale="Not empty.",
            )


if __name__ == "__main__":
    unittest.main()

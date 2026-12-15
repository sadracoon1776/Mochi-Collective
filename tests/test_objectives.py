"""Tests for agent-owned objective proposal and decision flow."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.objectives import ObjectiveStore
from mochi.core import MochiRuntime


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

    def test_invalid_objective_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.store.propose(
                "rogue-1", "  ", proposed_by="mochi", rationale="Not empty.",
            )


if __name__ == "__main__":
    unittest.main()

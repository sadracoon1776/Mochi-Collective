"""Tests for bounded, reviewed agent action proposals."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.action_proposals import ActionProposalStore
from mochi.core import MochiRuntime


class ActionProposalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="mochi-actions-")
        self.path = Path(self.temp.name) / "proposals.json"
        self.store = ActionProposalStore(self.path)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_agent_can_propose_but_not_execute_and_owner_isolation_is_preserved(self) -> None:
        proposal = self.store.propose(
            "agent-a", "inspect_repository", "Inspect the parser module",
            "I need to understand the input boundary before planning a change.",
            ["repository.read"], {"path": "mochi/parser.py"},
        )
        self.assertEqual(proposal["status"], "pending_review")
        self.assertEqual(self.store.list_for_agent("agent-b"), [])
        self.assertEqual(self.store.list_for_agent("agent-a")[0]["proposal_id"], proposal["proposal_id"])
        self.assertNotIn("executed", proposal)

    def test_operator_review_is_required_and_does_not_execute(self) -> None:
        proposal = self.store.propose(
            "agent-a", "request_code_change", "Propose a parser fix",
            "A validation gap may exist.", ["repository.read", "repository.propose_change"],
        )
        with self.assertRaises(PermissionError):
            self.store.review("agent-a", proposal["proposal_id"], accept=True, reason="Looks reasonable.", operator_authorized=False)
        reviewed = self.store.review(
            "agent-a", proposal["proposal_id"], accept=True,
            reason="Accepted for follow-up review.", operator_authorized=True,
        )
        self.assertEqual(reviewed["status"], "accepted_for_follow_up")
        self.assertEqual(reviewed["requested_permissions"], ["repository.read", "repository.propose_change"])
        with self.assertRaises(ValueError):
            self.store.review("agent-a", proposal["proposal_id"], accept=True, reason="Again.", operator_authorized=True)

    def test_rejection_withdrawal_and_invalid_requests(self) -> None:
        rejected = self.store.propose("agent-a", "revise_plan", "Revise plan", "Priorities changed.", [], {})
        self.store.review("agent-a", rejected["proposal_id"], accept=False, reason="Not in scope.", operator_authorized=True)
        withdrawn = self.store.propose("agent-a", "read_workspace_document", "Read notes", "Need context.", ["workspace.read"])
        self.assertTrue(self.store.withdraw("agent-a", withdrawn["proposal_id"]))
        self.assertFalse(self.store.withdraw("agent-b", withdrawn["proposal_id"]))
        with self.assertRaises(ValueError):
            self.store.propose("agent-a", "run_shell", "Run command", "Need it.", [], {})
        with self.assertRaises(ValueError):
            self.store.propose("agent-a", "inspect_repository", "Read repo", "Need it.", ["host.root"])
        with self.assertRaises(ValueError):
            self.store.propose("agent-a", "inspect_repository", "Read repo", "Need it.", [], {"bad": float("nan")})

    def test_runtime_hands_proposal_tools_to_opt_in_adapter_and_revokes_them(self) -> None:
        class ActionAdapter:
            def __init__(self) -> None:
                self.action_tools = None

            def generate(self, *, system_prompt: str, message: str) -> str:
                raise AssertionError("Action-aware adapter must use its explicit tool contract.")

            def generate_with_actions(
                self, *, system_prompt: str, message: str, objective_tools: object,
                memory_tools: object, workspace_tools: object, planning_tools: object,
                action_tools: object,
            ) -> str:
                self.action_tools = action_tools
                proposal = action_tools.propose(
                    "inspect_repository", "Inspect core.py",
                    "Understand runtime lifecycle before suggesting changes.",
                    ["repository.read"], {"path": "mochi/core.py"},
                )
                return proposal["proposal_id"]

        runtime = MochiRuntime(
            action_proposal_path=self.path,
            registry_path=Path(self.temp.name) / "agents.json",
            audit_path=Path(self.temp.name) / "audit.json",
            workspace_path=Path(self.temp.name) / "workspace.json",
        )
        identity = {"name": "Action Proposal Agent"}
        runtime.introduce_agent(agent_id="agent-a", identity=identity, declared_capabilities=["text_generation"])
        runtime.evaluate_agent("agent-a")
        adapter = ActionAdapter()
        runtime.register_agent(agent_id="agent-a", identity=identity, adapter=adapter, consent=True, operator_authorized=True)
        result = runtime.dispatch("agent-a", "Propose the next safe action.")
        proposal_id = result["response"]
        self.assertEqual(runtime.action_proposals.list_for_agent("agent-a")[0]["proposal_id"], proposal_id)
        with self.assertRaises(PermissionError):
            runtime.review_action_proposal(
                "agent-a", proposal_id, accept=True, reason="Approved.",
                operator_authorized=False,
            )
        reviewed = runtime.review_action_proposal(
            "agent-a", proposal_id, accept=True, reason="Accepted for follow-up.",
            operator_authorized=True,
        )
        self.assertEqual(reviewed["status"], "accepted_for_follow_up")
        runtime.disconnect_agent("agent-a")
        with self.assertRaises(PermissionError):
            adapter.action_tools.list_proposals()


if __name__ == "__main__":
    unittest.main()

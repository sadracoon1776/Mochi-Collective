"""Security and behavior tests for the bounded action executor."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.action_executor import BoundedActionExecutor, ExecutionApprovalStore
from mochi.action_proposals import ActionProposalStore
from mochi.workspace import AgentWorkspaceStore


class BoundedActionExecutorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="mochi-executor-")
        root = Path(self.temp.name)
        self.proposals = ActionProposalStore(root / "proposals.json")
        self.workspaces = AgentWorkspaceStore(root / "workspaces.json")
        self.approvals = ExecutionApprovalStore(root / "approvals.json")
        self.executor = BoundedActionExecutor(
            self.proposals, self.workspaces, self.approvals,
            audit_path=root / "executions.json",
        )
        self.workspaces.write_file("agent-a", "notes/plan.txt", "Keep the change small.")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def make_proposal(self, action="read_workspace_document", payload=None, scopes=None):
        proposal = self.proposals.propose(
            "agent-a", action, "Read my plan", "I need the current plan.",
            scopes if scopes is not None else ["workspace.read"],
            payload if payload is not None else {"path": "notes/plan.txt"},
        )
        return self.proposals.review(
            "agent-a", proposal["proposal_id"], accept=True,
            reason="Reviewed and accepted for follow-up.",
            operator_authorized=True,
        )

    def approve(self, proposal, **kwargs):
        return self.approvals.issue(
            proposal, approved_scopes=["workspace.read"],
            reason="Operator explicitly approved this exact read.",
            operator_authorized=True, **kwargs,
        )

    def test_approved_read_executes_once_and_records_result(self):
        proposal = self.make_proposal()
        approval = self.approve(proposal)
        result = self.executor.execute(proposal["proposal_id"], approval["approval_id"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["result"]["content"], "Keep the change small.")
        self.assertEqual(len(result["result"]["content_sha256"]), 64)
        with self.assertRaises(PermissionError):
            self.executor.execute(proposal["proposal_id"], approval["approval_id"])

    def test_ordinary_follow_up_acceptance_is_not_execution_approval(self):
        proposal = self.make_proposal()
        with self.assertRaises(PermissionError):
            self.executor.execute(proposal["proposal_id"], "not-an-approval")

    def test_operator_gate_and_unsupported_action(self):
        proposal = self.make_proposal()
        with self.assertRaises(PermissionError):
            self.approvals.issue(
                proposal, approved_scopes=["workspace.read"], reason="No operator.",
                operator_authorized=False,
            )
        unsupported = self.make_proposal(
            action="inspect_repository", payload={"path": "README.md"},
            scopes=["repository.read"],
        )
        with self.assertRaises(PermissionError):
            self.approve(unsupported)

    def test_scope_escalation_and_payload_injection_are_rejected(self):
        proposal = self.make_proposal(
            payload={"path": "notes/plan.txt", "command": "whoami"}
        )
        approval = self.approve(proposal)
        with self.assertRaises(ValueError):
            self.executor.execute(proposal["proposal_id"], approval["approval_id"])

    def test_changed_proposal_is_rejected(self):
        proposal = self.make_proposal()
        approval = self.approve(proposal)
        records = self.proposals._load()
        records[0]["payload"]["path"] = "../../outside.txt"
        from mochi.core import atomic_json_write
        atomic_json_write(self.proposals.path, records)
        with self.assertRaises(PermissionError):
            self.executor.execute(proposal["proposal_id"], approval["approval_id"])

    def test_expired_approval_is_rejected(self):
        proposal = self.make_proposal()
        approval = self.approve(proposal, expires_in_seconds=1)
        records = self.approvals._load()
        records[0]["expires_at"] = "2000-01-01T00:00:00+00:00"
        from mochi.core import atomic_json_write
        atomic_json_write(self.approvals.path, records)
        with self.assertRaises(PermissionError):
            self.executor.execute(proposal["proposal_id"], approval["approval_id"])

    def test_other_agent_workspace_cannot_be_read(self):
        proposal = self.make_proposal(
            payload={"path": "notes/plan.txt"}
        )
        proposal["agent_id"] = "agent-b"
        approval = self.approve(proposal)
        with self.assertRaises(PermissionError):
            self.executor.execute(proposal["proposal_id"], approval["approval_id"])


if __name__ == "__main__":
    unittest.main()

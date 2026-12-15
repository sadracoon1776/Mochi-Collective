"""Security and behavior tests for the bounded action executor."""
from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path

from mochi.action_executor import MAX_AUDIT_RECORDS, BoundedActionExecutor, ExecutionApprovalStore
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

    def test_approval_issued_during_execution_is_not_lost(self):
        """An approval issued concurrently must survive execution's file update."""
        first, second = self.make_proposal(), self.make_proposal()
        first_approval = self.approve(first)
        issued = {}
        real_load = self.approvals._load

        def load_then_issue_concurrently():
            records = real_load()
            if not issued:
                issued["started"] = True
                worker = threading.Thread(
                    target=lambda: issued.update(approval=self.approve(second))
                )
                worker.start()
                worker.join(timeout=0.2)
                issued["worker"] = worker
            return records

        self.approvals._load = load_then_issue_concurrently
        try:
            self.executor.execute(first["proposal_id"], first_approval["approval_id"])
        finally:
            self.approvals._load = real_load
        issued["worker"].join(timeout=5)
        self.assertFalse(issued["worker"].is_alive())
        stored_ids = {item["approval_id"] for item in real_load()}
        self.assertIn(issued["approval"]["approval_id"], stored_ids)

    def test_spent_approvals_are_pruned_so_new_ones_can_be_issued(self):
        proposal = self.make_proposal()
        self.approvals.path.write_text(
            "[" + ",".join(
                '{"approval_id":"old%d","status":"consumed"}' % i
                for i in range(MAX_AUDIT_RECORDS)
            ) + "]",
            encoding="utf-8",
        )
        approval = self.approve(proposal)
        stored = self.approvals._load()
        self.assertEqual(len(stored), MAX_AUDIT_RECORDS)
        self.assertEqual(stored[-1]["approval_id"], approval["approval_id"])
        self.assertNotIn("old0", {item["approval_id"] for item in stored})

    def test_active_approvals_are_never_pruned_to_make_room(self):
        proposal = self.make_proposal()
        self.approvals.path.write_text(
            "[" + ",".join(
                '{"approval_id":"live%d","status":"active"}' % i
                for i in range(MAX_AUDIT_RECORDS)
            ) + "]",
            encoding="utf-8",
        )
        with self.assertRaises(ValueError):
            self.approve(proposal)
        self.assertEqual(len(self.approvals._load()), MAX_AUDIT_RECORDS)

    def test_unknown_approval_statuses_are_preserved(self):
        proposal = self.make_proposal()
        self.approvals.path.write_text(
            "[" + ",".join(
                '{"approval_id":"unknown%d","status":"mystery"}' % i
                for i in range(MAX_AUDIT_RECORDS)
            ) + "]",
            encoding="utf-8",
        )
        with self.assertRaises(ValueError):
            self.approve(proposal)
        self.assertEqual(len(self.approvals._load()), MAX_AUDIT_RECORDS)
        self.assertEqual(self.approvals._load()[0]["status"], "mystery")

    def test_full_audit_log_does_not_consume_the_approval(self):
        proposal = self.make_proposal()
        approval = self.approve(proposal)
        self.executor.audit_path.write_text(
            "[" + ",".join('{"n":%d}' % i for i in range(MAX_AUDIT_RECORDS)) + "]",
            encoding="utf-8",
        )
        with self.assertRaises(ValueError):
            self.executor.execute(proposal["proposal_id"], approval["approval_id"])
        stored = next(
            item for item in self.approvals._load()
            if item["approval_id"] == approval["approval_id"]
        )
        self.assertEqual(stored["status"], "active")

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

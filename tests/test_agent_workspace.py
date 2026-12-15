"""Tests for private, persistent, revocable agent workspaces."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.core import MochiRuntime
from mochi.workspace import (
    AgentWorkspaceStore,
    MAX_WORKSPACE_FILE_BYTES,
    MAX_WORKSPACE_TOTAL_BYTES,
)


class AgentWorkspaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="mochi-workspace-")
        self.path = Path(self.temp.name) / "workspaces.json"
        self.store = AgentWorkspaceStore(self.path)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_documents_are_private_and_persistent(self) -> None:
        self.store.write_file("agent-a", "notes/plan.md", "My private plan.")
        self.store.write_file("agent-b", "notes/plan.md", "A different plan.")
        self.assertEqual(self.store.read_file("agent-a", "notes/plan.md")["content"], "My private plan.")
        self.assertEqual(self.store.read_file("agent-b", "notes/plan.md")["content"], "A different plan.")
        restarted = AgentWorkspaceStore(self.path)
        self.assertEqual(restarted.read_file("agent-a", "notes/plan.md")["content"], "My private plan.")
        self.assertEqual(restarted.list_files("agent-a")[0]["path"], "notes/plan.md")

    def test_create_update_and_delete_are_explicit(self) -> None:
        self.store.write_file("agent-a", "draft.txt", "first")
        with self.assertRaises(FileExistsError):
            self.store.write_file("agent-a", "draft.txt", "second")
        updated = self.store.write_file("agent-a", "draft.txt", "second", overwrite=True)
        self.assertEqual(updated["content"], "second")
        self.assertTrue(self.store.delete_file("agent-a", "draft.txt"))
        self.assertFalse(self.store.delete_file("agent-a", "draft.txt"))

    def test_path_traversal_and_hidden_paths_are_rejected(self) -> None:
        for path in ("../outside.txt", "notes/../../outside.txt", "/absolute.txt", r"..\\outside.txt", ".hidden"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.store.write_file("agent-a", path, "blocked")

    def test_document_and_total_size_limits_are_enforced(self) -> None:
        with self.assertRaises(ValueError):
            self.store.write_file("agent-a", "large.txt", "x" * (MAX_WORKSPACE_FILE_BYTES + 1))
        self.store.write_file("agent-a", "large.txt", "x" * MAX_WORKSPACE_FILE_BYTES)
        with self.assertRaises(ValueError):
            self.store.write_file("agent-a", "second.txt", "y" * (MAX_WORKSPACE_TOTAL_BYTES - MAX_WORKSPACE_FILE_BYTES + 1))

    def test_runtime_requires_exact_connected_adapter_and_revokes_access(self) -> None:
        class Adapter:
            def generate(self, *, system_prompt: str, message: str) -> str:
                return "ok"

        runtime = MochiRuntime(
            workspace_path=self.path,
            registry_path=Path(self.temp.name) / "agents.json",
            audit_path=Path(self.temp.name) / "audit.json",
        )
        identity = {"name": "Workspace Agent"}
        runtime.introduce_agent(agent_id="agent-a", identity=identity, declared_capabilities=["text_generation"])
        runtime.evaluate_agent("agent-a")
        adapter = Adapter()
        runtime.register_agent(agent_id="agent-a", identity=identity, adapter=adapter, consent=True, operator_authorized=True)
        access = runtime.workspace_access("agent-a", adapter=adapter)
        access.write_file("plans/next.md", "Build carefully.")
        self.assertEqual(access.read_file("plans/next.md")["content"], "Build carefully.")
        with self.assertRaises(PermissionError):
            runtime.workspace_access("agent-a", adapter=Adapter())
        runtime.disconnect_agent("agent-a")
        with self.assertRaises(PermissionError):
            access.list_files()

    def test_dispatch_hands_workspace_to_opt_in_adapter(self) -> None:
        class WorkspaceAdapter:
            def __init__(self) -> None:
                self.workspace_tools = None

            def generate(self, *, system_prompt: str, message: str) -> str:
                raise AssertionError("Workspace-aware adapter should use its explicit tool contract.")

            def generate_with_workspace(
                self, *, system_prompt: str, message: str,
                objective_tools: object, memory_tools: object, workspace_tools: object,
            ) -> str:
                self.workspace_tools = workspace_tools
                workspace_tools.write_file("notes/idea.md", "A new idea.")
                return "Workspace updated."

        runtime = MochiRuntime(
            workspace_path=self.path,
            registry_path=Path(self.temp.name) / "dispatch-agents.json",
            audit_path=Path(self.temp.name) / "dispatch-audit.json",
        )
        identity = {"name": "Workspace Dispatch Agent"}
        runtime.introduce_agent(agent_id="agent-dispatch", identity=identity, declared_capabilities=["text_generation"])
        runtime.evaluate_agent("agent-dispatch")
        adapter = WorkspaceAdapter()
        runtime.register_agent(agent_id="agent-dispatch", identity=identity, adapter=adapter, consent=True, operator_authorized=True)
        result = runtime.dispatch("agent-dispatch", "Save an idea.")
        self.assertEqual(result["response"], "Workspace updated.")
        self.assertEqual(adapter.workspace_tools.read_file("notes/idea.md")["content"], "A new idea.")
        runtime.disconnect_agent("agent-dispatch")
        with self.assertRaises(PermissionError):
            adapter.workspace_tools.list_files()


if __name__ == "__main__":
    unittest.main()

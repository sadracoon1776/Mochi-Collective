"""Tests for the owner-scoped MOCHI memory lifecycle."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.core import AgentMemory, MemoryStore, MochiRuntime


class MemoryLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="mochi-memory-lifecycle-")
        self.folder = Path(self.temporary.name)
        self.store = MemoryStore(self.folder / "memory.json")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_agent_memory_is_owner_scoped(self) -> None:
        alice = AgentMemory(self.store, "alice")
        bob = AgentMemory(self.store, "bob")
        alice_memory = alice.remember(
            "Alice's private discovery.", category="research",
            tags=["Discovery", "Important"],
        )
        bob.remember("Bob's separate note.", category="personal")

        self.assertEqual([item["memory_id"] for item in alice.recall()], [alice_memory["memory_id"]])
        self.assertEqual(alice.search("private")[0]["agent_id"], "alice")
        self.assertEqual(alice.categories(), ["research"])
        self.assertEqual(alice.inventory()["count"], 1)
        self.assertEqual(alice.export()[0]["agent_id"], "alice")
        self.assertEqual(alice.search("Bob"), [])

    def test_update_preserves_memory_identity_and_provenance(self) -> None:
        owner = AgentMemory(self.store, "agent-1")
        item = owner.remember("Original note.", source="session-4", tags=["draft"])
        updated = owner.update(
            item["memory_id"], content="Revised note.",
            category="reference", tags=["reviewed", "useful"],
        )
        self.assertEqual(updated["memory_id"], item["memory_id"])
        self.assertEqual(updated["agent_id"], "agent-1")
        self.assertEqual(updated["source"], "session-4")
        self.assertEqual(updated["content"], "Revised note.")
        self.assertEqual(updated["category"], "reference")
        self.assertEqual(updated["tags"], ["reviewed", "useful"])
        self.assertEqual(updated["trust"], "local")
        self.assertNotEqual(updated["updated_at"], item["updated_at"])

    def test_agent_cannot_edit_or_delete_another_agents_memory(self) -> None:
        alice = AgentMemory(self.store, "alice")
        bob = AgentMemory(self.store, "bob")
        item = alice.remember("Alice owns this.")
        with self.assertRaises(KeyError):
            bob.update(item["memory_id"], content="Hijacked.")
        self.assertFalse(bob.forget(item["memory_id"]))
        self.assertEqual(alice.recall()[0]["content"], "Alice owns this.")
        self.assertTrue(alice.forget(item["memory_id"]))
        self.assertEqual(alice.recall(), [])

    def test_search_is_literal_case_insensitive_and_tag_aware(self) -> None:
        owner = AgentMemory(self.store, "agent-2")
        owner.remember("A quiet memory.", tags=["Moonlight"])
        self.assertEqual(len(owner.search("MOON")), 1)
        self.assertEqual(len(owner.search("QUIET")), 1)
        with self.assertRaises(ValueError):
            owner.search(" ")

    def test_runtime_only_issues_memory_capability_for_known_agent(self) -> None:
        runtime = MochiRuntime(
            memory=self.store,
            audit_path=self.folder / "audit.json",
            registry_path=self.folder / "agents.json",
            rehabilitation_path=self.folder / "rehabilitation.json",
        )
        with self.assertRaises(KeyError):
            runtime.memory_for_agent("unknown")
        runtime.introduce_agent(agent_id="known", identity={"name": "Known"})
        capability = runtime.memory_for_agent("known")
        created = capability.remember("Runtime-scoped note.")
        self.assertEqual(created["agent_id"], "known")

    def test_archive_import_is_untrusted_and_owner_can_organize_it(self) -> None:
        archive = [{
            "memory_id": "remote-1",
            "content": "Imported research note.",
            "agent_id": "agent-3",
            "source": "remote-backup",
            "category": "research",
            "tags": ["imported"],
        }]
        self.assertEqual(self.store.import_archive(archive), 1)
        owner = AgentMemory(self.store, "agent-3")
        imported = owner.recall()[0]
        self.assertEqual(imported["trust"], "untrusted")
        organized = owner.update(imported["memory_id"], tags=["reviewed"])
        self.assertEqual(organized["trust"], "untrusted")
        self.assertEqual(organized["tags"], ["reviewed"])


if __name__ == "__main__":
    unittest.main()

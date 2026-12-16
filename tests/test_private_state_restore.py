"""Tests for owner-bound, untrusted private-state restoration."""
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone

from mochi.core import MemoryStore
from mochi.private_state_restore import restore_private_state_snapshot
from mochi.private_state_quarantine import PrivateStateQuarantine
from mochi.private_state import encrypt_state, decrypt_state


NOW = datetime(2026, 12, 15, tzinfo=timezone.utc).isoformat()


def snapshot(owner="agent-a", generation=3):
    return {
        "schema_version": 2,
        "owner_id": owner,
        "generation": generation,
        "memories": [{
            "record_id": "memory-1", "source": "agent_experience",
            "created_at": NOW, "content": "A remembered observation.",
            "trust": "untrusted",
        }],
        "lessons": [{
            "record_id": "lesson-1", "source": "operator",
            "created_at": NOW, "content": "A reviewed lesson.",
            "status": "accepted",
        }],
        "pending_proposals": [{
            "proposal_id": "proposal-1", "proposed_by": "agent-a",
            "lesson": "A pending proposal.", "category": "reasoning",
            "evidence": "Untrusted excerpt.", "created_at": NOW,
        }],
        "objectives": [{
            "record_id": "objective-1", "source": owner,
            "created_at": NOW, "content": "A previous objective.",
            "status": "active_untrusted",
        }],
    }


class PrivateStateRestoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.temp.name) / "memory.json")
        self.inbox = PrivateStateQuarantine(Path(self.temp.name) / "inbox.json")

    def tearDown(self):
        self.temp.cleanup()

    def test_imports_only_owned_memories_as_untrusted_and_defers_other_records(self):
        report = restore_private_state_snapshot(
            snapshot(), memory_store=self.store, quarantine_store=self.inbox, agent_id="agent-a",
            current_generation=2,
        )
        memories = self.store.recall_agent("agent-a")
        self.assertEqual(report, {
            "memories_imported": 1, "lessons_quarantined": 1, "objectives_quarantined": 1, "proposals_quarantined": 1,
        })
        self.assertEqual(len(memories), 1)
        self.assertEqual(memories[0]["trust"], "untrusted")
        self.assertEqual(memories[0]["category"], "restored_private_state")
        self.assertEqual(self.store.recall_agent("agent-b"), [])
        candidates = self.inbox.list(agent_id="agent-a")
        restored_proposal = next(item for item in candidates if item["record_type"] == "lesson_proposal")
        self.assertEqual(restored_proposal["content"], "A pending proposal.")
        self.assertEqual(restored_proposal["trust"], "untrusted")

    def test_repeat_restore_is_idempotent(self):
        kwargs = dict(memory_store=self.store, quarantine_store=self.inbox, agent_id="agent-a", current_generation=3)
        first = restore_private_state_snapshot(snapshot(), **kwargs)
        second = restore_private_state_snapshot(snapshot(), **kwargs)
        self.assertEqual(first["memories_imported"], 1)
        self.assertEqual(second["memories_imported"], 0)
        self.assertEqual(len(self.store.recall_agent("agent-a")), 1)

    def test_encrypted_round_trip_restores_proposals_only_to_quarantine(self):
        key = b"p" * 32
        encoded = encrypt_state(snapshot(), key=key, key_id="wake-key")
        self.assertNotIn(b"A pending proposal.", encoded)
        restored_snapshot = decrypt_state(encoded, key=key, expected_key_id="wake-key")
        report = restore_private_state_snapshot(
            restored_snapshot, memory_store=self.store, quarantine_store=self.inbox,
            agent_id="agent-a", current_generation=3,
        )
        self.assertEqual(report["proposals_quarantined"], 1)
        candidates = self.inbox.list(agent_id="agent-a")
        proposal = next(item for item in candidates if item["record_type"] == "lesson_proposal")
        self.assertEqual(proposal["content"], "A pending proposal.")
        self.assertEqual(proposal["trust"], "untrusted")
        self.assertEqual(proposal["status"], "untrusted_quarantined")

    def test_rejects_owner_mismatch_and_stale_generation_without_import(self):
        with self.assertRaises(ValueError):
            restore_private_state_snapshot(
                snapshot(owner="agent-b"), memory_store=self.store, quarantine_store=self.inbox,
                agent_id="agent-a", current_generation=0,
            )
        with self.assertRaises(ValueError):
            restore_private_state_snapshot(
                snapshot(generation=1), memory_store=self.store, quarantine_store=self.inbox,
                agent_id="agent-a", current_generation=2,
            )
        self.assertEqual(self.store.recall_agent("agent-a"), [])

    def test_rejects_invalid_target_generation(self):
        for generation in (-1, True):
            with self.assertRaises(ValueError):
                restore_private_state_snapshot(
                    snapshot(), memory_store=self.store, quarantine_store=self.inbox,
                    agent_id="agent-a", current_generation=generation,
                )


if __name__ == "__main__":
    unittest.main()

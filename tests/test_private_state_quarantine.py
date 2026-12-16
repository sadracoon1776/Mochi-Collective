"""Tests for private-state quarantine inbox."""
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone

from mochi.private_state_quarantine import PrivateStateQuarantine


NOW = datetime(2026, 12, 15, tzinfo=timezone.utc).isoformat()


def snapshot():
    return {
        "schema_version": 2, "owner_id": "agent-a", "generation": 2,
        "memories": [],
        "pending_proposals": [],
        "lessons": [{
            "record_id": "lesson-1", "source": "agent-a", "created_at": NOW,
            "content": "A lesson from a prior run.", "status": "accepted",
        }],
        "objectives": [{
            "record_id": "objective-1", "source": "agent-a", "created_at": NOW,
            "content": "A prior objective.", "status": "active_untrusted",
        }],
    }


class PrivateStateQuarantineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.inbox = PrivateStateQuarantine(Path(self.temp.name) / "inbox.json")

    def tearDown(self):
        self.temp.cleanup()

    def test_stages_as_untrusted_without_promoting_original_status(self):
        result = self.inbox.stage_snapshot_records(snapshot())
        entries = self.inbox.list(agent_id="agent-a")
        self.assertEqual(result, {"lessons": 1, "objectives": 1, "proposals": 0})
        self.assertEqual(len(entries), 2)
        for entry in entries:
            self.assertEqual(entry["status"], "untrusted_quarantined")
            self.assertEqual(entry["trust"], "untrusted")
        lesson = next(item for item in entries if item["record_type"] == "lesson")
        self.assertEqual(lesson["original_status"], "accepted")

    def test_staging_is_idempotent(self):
        self.inbox.stage_snapshot_records(snapshot())
        result = self.inbox.stage_snapshot_records(snapshot())
        self.assertEqual(result, {"lessons": 0, "objectives": 0, "proposals": 0})
        self.assertEqual(len(self.inbox.list()), 2)

    def test_agent_filter_does_not_leak_other_agents(self):
        self.inbox.stage_snapshot_records(snapshot())
        self.assertEqual(self.inbox.list(agent_id="agent-b"), [])


if __name__ == "__main__":
    unittest.main()

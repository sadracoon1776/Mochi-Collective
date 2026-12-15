"""Regression tests for bounded, provenance-preserving memory archive imports."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mochi.core import MAX_ARCHIVE_BYTES, MAX_ARCHIVE_RECORDS, MAX_MEMORY_CONTENT_CHARS, MemoryStore


class MemoryArchiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="mochi-memory-test-")
        self.store = MemoryStore(Path(self.temporary.name) / "memory.json")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_conflicting_source_id_cannot_suppress_local_memory(self) -> None:
        local = self.store.remember(
            "The original local memory.", agent_id="local-agent", source="local"
        )
        incoming = [{
            "memory_id": local["memory_id"],
            "content": "A different imported memory.",
            "agent_id": "remote-agent",
            "source": "remote-archive",
        }]
        self.assertEqual(self.store.import_archive(incoming), 1)
        records = self.store.export_archive()
        imported = next(item for item in records if item["agent_id"] == "remote-agent")
        self.assertNotEqual(imported["memory_id"], "mem-shared")
        self.assertEqual(imported["source_memory_id"], local["memory_id"])
        self.assertEqual(imported["trust"], "untrusted")
        self.assertEqual(self.store.import_archive(incoming), 0)
        self.assertEqual(
            [item["content"] for item in self.store.recall_agent("local-agent")],
            ["The original local memory."],
        )

    def test_identical_archive_import_is_idempotent(self) -> None:
        incoming = [{
            "memory_id": "mem-remote",
            "content": "Remote memory.",
            "agent_id": "remote-agent",
            "source": "remote",
        }]
        self.assertEqual(self.store.import_archive(incoming), 1)
        self.assertEqual(self.store.import_archive(incoming), 0)

    def test_archive_record_count_is_bounded(self) -> None:
        incoming = [{
            "memory_id": f"mem-{index}",
            "content": "x",
            "agent_id": "remote",
            "source": "test",
        } for index in range(MAX_ARCHIVE_RECORDS + 1)]
        with self.assertRaises(ValueError):
            self.store.import_archive(incoming)

    def test_total_archive_size_is_bounded(self) -> None:
        incoming = [{
            "memory_id": f"mem-{index}",
            "content": "x" * 3_000,
            "agent_id": "remote",
            "source": "test",
        } for index in range(800)]
        with self.assertRaises(ValueError):
            self.store.import_archive(incoming)

    def test_individual_memory_size_is_bounded(self) -> None:
        incoming = [{
            "memory_id": "mem-large",
            "content": "x" * (MAX_MEMORY_CONTENT_CHARS + 1),
            "agent_id": "remote",
            "source": "test",
        }]
        with self.assertRaises(ValueError):
            self.store.import_archive(incoming)


if __name__ == "__main__":
    unittest.main()

"""Tests for safe encrypted private-state file persistence."""
import os
import tempfile
import unittest
from pathlib import Path

from mochi.private_state import MAX_ENVELOPE_BYTES, PrivateStateError
from mochi.private_state_file import read_encrypted_snapshot, write_encrypted_snapshot


def sample_state():
    return {
        "schema_version": 2,
        "owner_id": "agent-a",
        "generation": 4,
        "memories": [],
        "lessons": [],
        "objectives": [],
        "pending_proposals": [],
    }


class PrivateStateFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / "private" / "state.enc"
        self.key = b"k" * 32

    def tearDown(self):
        self.temp.cleanup()

    def test_encrypted_round_trip_and_restrictive_permissions(self):
        write_encrypted_snapshot(self.path, sample_state(), key=self.key, key_id="test-key")
        raw = self.path.read_bytes()
        self.assertNotIn(b"agent-a", raw)
        self.assertEqual(
            read_encrypted_snapshot(self.path, key=self.key, expected_key_id="test-key"),
            sample_state(),
        )
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_wrong_key_and_modified_ciphertext_fail_closed(self):
        write_encrypted_snapshot(self.path, sample_state(), key=self.key, key_id="test-key")
        with self.assertRaises(PrivateStateError):
            read_encrypted_snapshot(self.path, key=b"x" * 32, expected_key_id="test-key")
        changed = bytearray(self.path.read_bytes())
        changed[-3] ^= 1
        self.path.write_bytes(changed)
        with self.assertRaises(PrivateStateError):
            read_encrypted_snapshot(self.path, key=self.key, expected_key_id="test-key")

    def test_rejects_symlink_source_and_target(self):
        outside = self.root / "outside.enc"
        write_encrypted_snapshot(outside, sample_state(), key=self.key, key_id="test-key")
        link = self.root / "link.enc"
        link.symlink_to(outside)
        with self.assertRaises(ValueError):
            read_encrypted_snapshot(link, key=self.key, expected_key_id="test-key")
        with self.assertRaises(ValueError):
            write_encrypted_snapshot(link, sample_state(), key=self.key, key_id="test-key")

    def test_rejects_oversized_file_before_decryption(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"x" * (MAX_ENVELOPE_BYTES + 1))
        with self.assertRaises(ValueError):
            read_encrypted_snapshot(self.path, key=self.key, expected_key_id="test-key")


if __name__ == "__main__":
    unittest.main()

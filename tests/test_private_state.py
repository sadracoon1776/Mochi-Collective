"""Adversarial tests for MOCHI encrypted private-state snapshots."""
import json
import unittest
from datetime import datetime, timedelta, timezone

from mochi.private_state import (
    MAX_AGE,
    PrivateStateError,
    decrypt_state,
    encrypt_state,
)


KEY = b"k" * 32
OTHER_KEY = b"x" * 32
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def sample_state():
    return {
        "schema_version": 2,
        "owner_id": "agent-a",
        "generation": 0,
        "memories": [{
            "record_id": "m-1", "source": "operator", "created_at": NOW.isoformat(),
            "content": "A private note.", "trust": "untrusted",
        }],
        "lessons": [],
        "objectives": [],
        "pending_proposals": [],
    }


class PrivateStateTests(unittest.TestCase):
    def encode(self, state=None):
        return encrypt_state(state or sample_state(), key=KEY, key_id="test-key", now=NOW)

    def test_round_trip_and_ciphertext_does_not_contain_plaintext(self):
        encoded = self.encode()
        self.assertNotIn(b"A private note.", encoded)
        self.assertEqual(
            decrypt_state(encoded, key=KEY, expected_key_id="test-key", now=NOW),
            sample_state(),
        )

    def test_wrong_key_and_tampered_ciphertext_fail_closed(self):
        encoded = self.encode()
        with self.assertRaises(PrivateStateError):
            decrypt_state(encoded, key=OTHER_KEY, expected_key_id="test-key", now=NOW)
        envelope = json.loads(encoded)
        envelope["ciphertext"] = ("A" if envelope["ciphertext"][0] != "A" else "B") + envelope["ciphertext"][1:]
        with self.assertRaises(PrivateStateError):
            decrypt_state(json.dumps(envelope).encode(), key=KEY, expected_key_id="test-key", now=NOW)

    def test_rejects_expired_and_future_state(self):
        old = encrypt_state(sample_state(), key=KEY, key_id="test-key", now=NOW - MAX_AGE - timedelta(seconds=1))
        with self.assertRaises(PrivateStateError):
            decrypt_state(old, key=KEY, expected_key_id="test-key", now=NOW)
        future = encrypt_state(sample_state(), key=KEY, key_id="test-key", now=NOW + timedelta(hours=1))
        with self.assertRaises(PrivateStateError):
            decrypt_state(future, key=KEY, expected_key_id="test-key", now=NOW)

    def test_rejects_unknown_fields_and_duplicate_ids(self):
        state = sample_state()
        state["unexpected"] = "must not be persisted"
        with self.assertRaises(PrivateStateError):
            self.encode(state)
        state = sample_state()
        state["memories"].append(dict(state["memories"][0]))
        with self.assertRaises(PrivateStateError):
            self.encode(state)

    def test_rejects_invalid_schema_and_oversized_records(self):
        state = sample_state()
        state["schema_version"] = 99
        with self.assertRaises(PrivateStateError):
            self.encode(state)
        state = sample_state()
        state["memories"][0]["content"] = "x" * 20_001
        with self.assertRaises(PrivateStateError):
            self.encode(state)

    def test_enforces_objective_limit_and_untrusted_memory_provenance(self):
        state = sample_state()
        state["objectives"] = [{
            "record_id": f"o-{index}", "source": "operator", "created_at": NOW.isoformat(),
            "content": "Objective", "status": "active",
        } for index in range(101)]
        with self.assertRaises(PrivateStateError):
            self.encode(state)

        state = sample_state()
        state["memories"][0]["trust"] = "trusted"
        with self.assertRaises(PrivateStateError):
            self.encode(state)

    def test_pending_proposals_are_encrypted_and_strictly_validated(self):
        state = sample_state()
        state["pending_proposals"] = [{
            "proposal_id": "p-1", "proposed_by": "mochi-agent",
            "lesson": "Check source reliability.", "category": "research",
            "evidence": "Untrusted excerpt.", "created_at": NOW.isoformat(),
        }]
        encoded = self.encode(state)
        self.assertNotIn(b"Check source reliability.", encoded)
        self.assertEqual(
            decrypt_state(encoded, key=KEY, expected_key_id="test-key", now=NOW),
            state,
        )
        duplicate = dict(state)
        duplicate["pending_proposals"] = [dict(state["pending_proposals"][0]), dict(state["pending_proposals"][0])]
        with self.assertRaises(PrivateStateError):
            self.encode(duplicate)
        invalid = dict(state)
        invalid["pending_proposals"] = [dict(state["pending_proposals"][0], unexpected="field")]
        with self.assertRaises(PrivateStateError):
            self.encode(invalid)

    def test_rejects_invalid_key_and_envelope_size(self):
        with self.assertRaises(PrivateStateError):
            encrypt_state(sample_state(), key=b"short", key_id="test-key", now=NOW)
        with self.assertRaises(PrivateStateError):
            decrypt_state(b"x" * 2_097_153, key=KEY, expected_key_id="test-key", now=NOW)


if __name__ == "__main__":
    unittest.main()

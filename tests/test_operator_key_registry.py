"""Tests for the offline-root-signed operator key registry."""
import base64
import copy
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from mochi.operator_key_registry import (
    ACTION, OperatorKeyRegistry, canonical_registry_payload,
)


def public_b64(private_key):
    raw = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return base64.b64encode(raw).decode()


class OperatorKeyRegistryTests(unittest.TestCase):
    def setUp(self):
        self.root = Ed25519PrivateKey.generate()
        self.operator = Ed25519PrivateKey.generate()
        self.registry = OperatorKeyRegistry(
            root_public_key=public_b64(self.root), minimum_revision=0
        )
        self.payload = {
            "version": 1,
            "revision": 1,
            "operators": [{
                "reviewer_id": "operator-1",
                "public_key": public_b64(self.operator),
                "permissions": [ACTION],
                "status": "active",
            }],
        }

    def signed(self, payload=None, signer=None):
        value = payload or self.payload
        key = signer or self.root
        signature = key.sign(canonical_registry_payload(value))
        return base64.b64encode(signature).decode()

    def test_valid_registry_exposes_only_active_operator_permissions(self):
        result = self.registry.verify(self.payload, self.signed())
        self.assertEqual(result["revision"], 1)
        self.assertIn("operator-1", result["reviewer_public_keys"])
        self.assertEqual(result["reviewer_permissions"]["operator-1"], [ACTION])

    def test_revoked_operator_is_not_authorized(self):
        payload = copy.deepcopy(self.payload)
        payload["operators"][0]["status"] = "revoked"
        payload["operators"][0]["permissions"] = []
        result = self.registry.verify(payload, self.signed(payload))
        self.assertEqual(result["reviewer_public_keys"], {})
        self.assertEqual(result["reviewer_permissions"], {})

    def test_registry_tampering_and_wrong_root_are_rejected(self):
        signature = self.signed()
        payload = copy.deepcopy(self.payload)
        payload["operators"][0]["permissions"] = []
        with self.assertRaises(PermissionError):
            self.registry.verify(payload, signature)
        wrong_root = Ed25519PrivateKey.generate()
        with self.assertRaises(PermissionError):
            self.registry.verify(self.payload, self.signed(signer=wrong_root))

    def test_stale_revision_is_rejected(self):
        strict = OperatorKeyRegistry(
            root_public_key=public_b64(self.root), minimum_revision=1
        )
        with self.assertRaises(PermissionError):
            strict.verify(self.payload, self.signed())

    def test_unknown_permissions_and_duplicate_reviewers_are_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["operators"][0]["permissions"] = ["grant_admin"]
        with self.assertRaises(ValueError):
            self.registry.verify(payload, self.signed(payload))
        payload = copy.deepcopy(self.payload)
        payload["operators"].append(copy.deepcopy(payload["operators"][0]))
        with self.assertRaises(ValueError):
            self.registry.verify(payload, self.signed(payload))

    def test_revoked_key_cannot_keep_permissions(self):
        payload = copy.deepcopy(self.payload)
        payload["operators"][0]["status"] = "revoked"
        with self.assertRaises(ValueError):
            self.registry.verify(payload, self.signed(payload))

    def test_shared_public_key_is_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["operators"].append({
            "reviewer_id": "operator-2",
            "public_key": public_b64(self.operator),
            "permissions": [],
            "status": "revoked",
        })
        with self.assertRaises(ValueError):
            self.registry.verify(payload, self.signed(payload))

    def test_boolean_revision_is_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["revision"] = True
        with self.assertRaises(PermissionError):
            self.registry.verify(payload, self.signed(payload))


if __name__ == "__main__":
    unittest.main()

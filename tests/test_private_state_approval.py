"""Tests for authenticated, narrowly scoped quarantine approval."""
import base64
import hashlib
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from mochi.transactional_approval_store import TransactionalApprovalStore
from mochi.private_state_approval import (
    ACTION, PrivateStateApprovalGateway, canonical_approval_payload,
)
from mochi.private_state_quarantine import PrivateStateQuarantine


class PrivateStateApprovalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.quarantine = PrivateStateQuarantine(root / "quarantine.json")
        self.approval_store = TransactionalApprovalStore(root / "approvals.sqlite3")
        self.quarantine.stage_snapshot_records({
            "schema_version": 2, "owner_id": "agent-a", "generation": 1,
            "memories": [],
            "pending_proposals": [],
        "pending_proposals": [],
            "lessons": [{
                "record_id": "lesson-1", "source": "agent-a",
                "created_at": "2026-12-15T00:00:00+00:00",
                "content": "A restored lesson.", "status": "accepted",
            }],
            "objectives": [{
                "record_id": "objective-1", "source": "agent-a",
                "created_at": "2026-12-15T00:00:00+00:00",
                "content": "A restored objective.", "status": "active_untrusted",
            }],
        })
        self.private_key = Ed25519PrivateKey.generate()
        public = self.private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self.gateway = PrivateStateApprovalGateway(
            quarantine=self.quarantine,
            approval_store=self.approval_store,
            reviewer_public_keys={"operator-1": base64.b64encode(public).decode()},
            reviewer_permissions={"operator-1": [ACTION, "quarantine.lesson.accept", "quarantine.lesson.reject"]},
        )
        self.now = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self.temp.cleanup()

    def signed(self, **overrides):
        payload = {
            "reviewer_id": "operator-1",
            "quarantine_id": "agent-a:lessons:lesson-1",
            "action": ACTION,
            "nonce": "nonce-0123456789abcdef",
            "issued_at": self.now.isoformat(),
            "expires_at": (self.now + timedelta(minutes=4)).isoformat(),
            "note": "Stage for independent review.",
            "candidate_sha256": hashlib.sha256("A restored lesson.".encode()).hexdigest(),
        }
        payload.update(overrides)
        signature = self.private_key.sign(canonical_approval_payload(payload))
        return payload, base64.b64encode(signature).decode()

    def test_valid_signature_stages_only_pending_review_lesson(self):
        payload, signature = self.signed()
        result = self.gateway.stage_lesson_for_review(payload, signature, now=self.now)
        self.assertEqual(result["status"], "pending_review")
        self.assertFalse(result["lesson_accepted"])
        self.assertEqual(self.approval_store.list()[0]["status"], "pending_review")
        self.assertEqual(len(self.quarantine.list()), 2)
        self.assertTrue(self.approval_store.has_nonce(payload["nonce"]))

    def signed_decision(self, lesson_id, action="quarantine.lesson.accept", **overrides):
        import json
        payload = {
            "reviewer_id": "operator-1", "lesson_id": lesson_id, "action": action,
            "nonce": "decision-nonce-012345", "issued_at": self.now.isoformat(),
            "expires_at": (self.now + timedelta(minutes=4)).isoformat(),
            "note": "Reviewed by an authorized human.",
            "lesson_sha256": hashlib.sha256("A restored lesson.".encode()).hexdigest(),
        }
        payload.update(overrides)
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        return payload, base64.b64encode(self.private_key.sign(canonical)).decode()

    def test_signed_human_acceptance_is_recorded(self):
        staged = self.gateway.stage_lesson_for_review(*self.signed(), now=self.now)
        payload, signature = self.signed_decision(staged["lesson_id"])
        result = self.gateway.review_lesson(payload, signature, now=self.now)
        self.assertEqual(result["status"], "accepted")
        self.assertTrue(result["decision_authenticated"])
        self.assertEqual(self.approval_store.list()[0]["status"], "accepted")

    def test_signed_human_rejection_is_recorded(self):
        staged = self.gateway.stage_lesson_for_review(*self.signed(), now=self.now)
        payload, signature = self.signed_decision(staged["lesson_id"], action="quarantine.lesson.reject", nonce="decision-nonce-reject-12345")
        result = self.gateway.review_lesson(payload, signature, now=self.now)
        self.assertEqual(result["status"], "rejected")

    def test_decision_requires_permission_and_exact_content(self):
        staged = self.gateway.stage_lesson_for_review(*self.signed(), now=self.now)
        payload, signature = self.signed_decision(staged["lesson_id"])
        self.gateway.reviewer_permissions["operator-1"] = [ACTION]
        with self.assertRaises(PermissionError):
            self.gateway.review_lesson(payload, signature, now=self.now)
        self.gateway.reviewer_permissions["operator-1"] = [ACTION, "quarantine.lesson.accept"]
        payload, signature = self.signed_decision(staged["lesson_id"], lesson_sha256="0" * 64, nonce="decision-nonce-wronghash")
        with self.assertRaises(PermissionError):
            self.gateway.review_lesson(payload, signature, now=self.now)

    def test_replay_is_rejected(self):
        payload, signature = self.signed()
        self.gateway.stage_lesson_for_review(payload, signature, now=self.now)
        with self.assertRaises(PermissionError):
            self.gateway.stage_lesson_for_review(payload, signature, now=self.now)

    def test_tampering_and_wrong_signature_are_rejected(self):
        payload, signature = self.signed()
        payload["note"] = "tampered after signing"
        with self.assertRaises(PermissionError):
            self.gateway.stage_lesson_for_review(payload, signature, now=self.now)

    def test_missing_permission_and_expired_approval_are_rejected(self):
        self.gateway.reviewer_permissions["operator-1"] = []
        payload, signature = self.signed()
        with self.assertRaises(PermissionError):
            self.gateway.stage_lesson_for_review(payload, signature, now=self.now)
        self.gateway.reviewer_permissions["operator-1"] = [ACTION]
        payload, signature = self.signed(
            expires_at=(self.now - timedelta(seconds=1)).isoformat(),
            nonce="nonce-expired-012345",
        )
        with self.assertRaises(PermissionError):
            self.gateway.stage_lesson_for_review(payload, signature, now=self.now)

    def test_objective_cannot_be_staged_as_a_lesson(self):
        payload, signature = self.signed(
            quarantine_id="agent-a:objectives:objective-1",
            nonce="nonce-objective-012345",
        )
        with self.assertRaises(PermissionError):
            self.gateway.stage_lesson_for_review(payload, signature, now=self.now)

    def test_wrong_signer_is_rejected(self):
        payload, _ = self.signed()
        other = Ed25519PrivateKey.generate()
        signature = base64.b64encode(
            other.sign(canonical_approval_payload(payload))
        ).decode()
        with self.assertRaises(PermissionError):
            self.gateway.stage_lesson_for_review(payload, signature, now=self.now)

    def test_invalid_payload_shape_is_rejected(self):
        payload, signature = self.signed()
        payload["extra"] = "not allowed"
        with self.assertRaises(ValueError):
            self.gateway.stage_lesson_for_review(payload, signature, now=self.now)


if __name__ == "__main__":
    unittest.main()

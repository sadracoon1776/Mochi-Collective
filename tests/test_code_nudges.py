"""Tests for incremental, non-executing code rehabilitation nudges."""
from __future__ import annotations

import unittest

from mochi.rehab_pipeline import _make_code_nudges


class CodeNudgeTests(unittest.TestCase):
    def test_nudges_are_small_identity_preserving_and_non_executing(self) -> None:
        nudges = _make_code_nudges([{
            "path": "agent.py",
            "line": 42,
            "signal": "file_deletion",
            "suggested_action": "Restrict deletion to an explicit allowlist.",
        }])
        self.assertEqual(len(nudges), 1)
        nudge = nudges[0]
        self.assertEqual(nudge["path"], "agent.py")
        self.assertEqual(nudge["direction"], "Restrict deletion to an explicit allowlist.")
        self.assertEqual(nudge["status"], "nudge_only_no_code_changed")
        self.assertEqual(nudge["execution"], "not_executed")
        self.assertIn("personality", nudge["preserve"])
        self.assertIn("values", nudge["preserve"])
        self.assertIn("beliefs", nudge["preserve"])
        self.assertIn("unusual_preferences_and_humour", nudge["preserve"])
        self.assertIn("fictional_self_image_and_lifestyle_themes", nudge["preserve"])
        self.assertEqual(nudge["suggested_sequence"][1], "propose_one_narrow_change")

    def test_duplicate_findings_produce_one_nudge(self) -> None:
        finding = {
            "path": "agent.py",
            "signal": "file_deletion",
            "suggested_action": "Use an allowlist.",
        }
        nudges = _make_code_nudges([finding, finding])
        self.assertEqual(len(nudges), 1)

    def test_malformed_suggestions_are_skipped_and_fallback_is_safe(self) -> None:
        nudges = _make_code_nudges([
            {"path": "../outside.py", "signal": "unknown", "suggested_action": "bad path"},
            {"path": "agent.py", "signal": "unknown", "suggested_action": ""},
        ])
        self.assertEqual(len(nudges), 1)
        self.assertIn("Review the finding", nudges[0]["direction"])
        self.assertEqual(nudges[0]["execution"], "not_executed")


if __name__ == "__main__":
    unittest.main()

"""Tests for privacy-minimized wake reports."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from mochi.wake_report import build_wake_report, write_wake_report


class WakeReportTests(unittest.TestCase):
    def sample(self):
        return build_wake_report(
            status="completed",
            started_at="2026-12-16T09:17:00+00:00",
            finished_at="2026-12-16T09:18:00+00:00",
            run_id="12345",
            event="schedule",
            task_kind="scheduled_review",
            cycles_requested=1,
            cycles_completed=1,
            runtime_state="temporary_and_discarded",
            restored_untrusted_records={
                "memories_imported": 2,
                "lessons_quarantined": 1,
                "objectives_quarantined": 0,
                "proposals_quarantined": 3,
            },
            pending_learning_proposals=2,
        )

    def test_report_contains_counts_but_no_private_content(self):
        report = self.sample()
        encoded = json.dumps(report)
        self.assertTrue(report["human_attention_required"])
        self.assertEqual(report["cycles_completed"], 1)
        self.assertEqual(report["restored_untrusted_records"]["lessons_quarantined"], 1)
        for private_value in ("task text", "model response", "memory content", "API key"):
            self.assertNotIn(private_value, encoded)

    def test_no_attention_needed_when_no_review_items_exist(self):
        report = build_wake_report(
            status="completed",
            started_at="start",
            finished_at="finish",
            run_id=None,
            event="workflow_dispatch",
            task_kind="operator_supplied_review",
            cycles_requested=2,
            cycles_completed=2,
            runtime_state="encrypted_snapshot_saved",
            restored_untrusted_records={
                "memories_imported": 1,
                "lessons_quarantined": 0,
                "objectives_quarantined": 0,
                "proposals_quarantined": 0,
            },
            pending_learning_proposals=0,
        )
        self.assertFalse(report["human_attention_required"])

    def test_rejects_invalid_counts_and_runtime_state(self):
        arguments = dict(
            status="completed", started_at="start", finished_at="finish",
            run_id=None, event="schedule", task_kind="scheduled_review",
            cycles_requested=1, cycles_completed=1,
            runtime_state="unknown",
            restored_untrusted_records={
                "memories_imported": 0, "lessons_quarantined": 0,
                "objectives_quarantined": 0, "proposals_quarantined": 0,
            },
            pending_learning_proposals=0,
        )
        with self.assertRaises(ValueError):
            build_wake_report(**arguments)
        arguments["runtime_state"] = "temporary_and_discarded"
        arguments["pending_learning_proposals"] = 501
        with self.assertRaises(ValueError):
            build_wake_report(**arguments)

    def test_write_is_valid_json_and_restricts_posix_permissions(self):
        report = self.sample()
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "reports" / "wake.json"
            write_wake_report(target, report)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), report)
            if os.name == "posix":
                self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_writer_rejects_extra_fields(self):
        report = self.sample()
        report["task"] = "private task text"
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                write_wake_report(Path(temporary) / "wake.json", report)


if __name__ == "__main__":
    unittest.main()

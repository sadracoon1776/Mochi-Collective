"""Regression tests for the stateless GitHub wake command."""
import argparse
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import run


class FakeModelAdapter:
    def generate(self, *, system_prompt, message):
        return "PRIVATE MODEL RESPONSE: safe next step."


class WakeCommandTests(unittest.TestCase):
    def test_wake_runs_bounded_cycles_without_printing_model_output(self):
        args = argparse.Namespace(
            cycles=2,
            task="Review the next small engineering task.",
        )
        output = io.StringIO()
        with patch(
            "run.OpenAICompatibleAdapter.from_environment",
            return_value=FakeModelAdapter(),
        ), redirect_stdout(output):
            result = run.command_wake(args)

        self.assertEqual(result, 0)
        self.assertIn('"cycles_completed": 2', output.getvalue())
        self.assertIn('"runtime_state": "temporary_and_discarded"', output.getvalue())
        self.assertNotIn("PRIVATE MODEL RESPONSE", output.getvalue())

    def test_wake_reports_configuration_errors_without_leaking_details(self):
        args = argparse.Namespace(cycles=1, task="One safe cycle.")
        output = io.StringIO()
        with patch(
            "run.OpenAICompatibleAdapter.from_environment",
            side_effect=ValueError("provider secret must never be printed"),
        ), redirect_stdout(output):
            result = run.command_wake(args)

        self.assertEqual(result, 1)
        self.assertIn("MOCHI wake failed: ValueError", output.getvalue())
        self.assertNotIn("provider secret", output.getvalue())


if __name__ == "__main__":
    unittest.main()

"""Real Docker smoke test for MOCHI's restricted rehabilitation runner.

This test executes only a tiny, locally-created unittest fixture in the
configured disposable container. It never runs repository source or an
external agent's code.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from mochi.rehab_workspace import RehabilitationWorkspace


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mochi-docker-smoke-") as temporary:
        root = Path(temporary)
        source = root / "fixture"
        source.mkdir()
        (source / "test_smoke.py").write_text(
            "import unittest\n"
            "class SmokeTest(unittest.TestCase):\n"
            "    def test_runner_executes_fixture(self):\n"
            "        self.assertEqual(2 + 2, 4)\n",
            encoding="utf-8",
        )

        workspace = RehabilitationWorkspace(root / "workspaces")
        staged = workspace.stage(
            source, case_id="ci-docker-smoke", operator_authorized=True
        )
        report = workspace.validate_docker(
            staged["workspace_id"], operator_authorized=True, timeout_seconds=30
        )

        if not report.get("passed"):
            raise SystemExit(
                "Restricted Docker smoke test failed: "
                f"error={report.get('error')!r}, "
                f"returncode={report.get('returncode')!r}, "
                f"output={report.get('output', '')!r}"
            )

        required = {
            "runner": "docker_disposable_container",
            "network": "disabled",
            "candidate_mount": "read_only",
            "container_root": "read_only",
            "capabilities": "dropped_all",
            "no_new_privileges": True,
        }
        for key, expected in required.items():
            if report.get(key) != expected:
                raise SystemExit(
                    f"Unexpected Docker runner setting {key}: "
                    f"{report.get(key)!r} (expected {expected!r})"
                )

        output = report.get("output", "")
        if "Ran 1 test" not in output or "OK" not in output:
            raise SystemExit(
                "Docker returned success but the expected unittest fixture "
                f"was not confirmed in output: {output!r}"
            )

        print("MOCHI REAL DOCKER RUNNER SMOKE TEST: PASSED")
        print(f"Image: {report.get('image')} ({report.get('image_id')})")
        print(f"Duration: {report.get('duration_seconds')} seconds")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

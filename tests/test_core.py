import json
import tempfile
import unittest
from pathlib import Path

from mochi.core import get_doctrine, get_profile, onboard_agent


class MochiCoreTests(unittest.TestCase):
    def test_profile_and_doctrine_load(self):
        self.assertEqual(get_profile()["name"], "Mochi")
        self.assertFalse(get_doctrine()["membership"]["reading_repository_activates_membership"])

    def test_onboarding_requires_authorization(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(PermissionError):
                onboard_agent(
                    name="Test Agent", purpose="Testing", operator_authorized=False,
                    consent=True, storage_path=Path(directory) / "agents.json",
                )

    def test_onboarding_records_no_permissions_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "agents.json"
            record = onboard_agent(
                name="Test Agent", purpose="Testing", operator_authorized=True,
                consent=True, storage_path=path,
            )
            self.assertEqual(record["permissions"], [])
            self.assertFalse(record["connected"])
            self.assertEqual(json.loads(path.read_text())[0]["name"], "Test Agent")


if __name__ == "__main__":
    unittest.main()

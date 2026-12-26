"""Application-level integration tests for MOCHI's shared runtime."""
import tempfile
import unittest
from pathlib import Path

from mochi.core import MochiRuntime, MemoryStore, PersonalityEngine, LessonLedger
from mochi.emotions import EmotionStore
from mochi.application import MochiApplication


class RecordingAdapter:
    def __init__(self):
        self.calls = []

    def generate(self, *, system_prompt, message):
        self.calls.append((system_prompt, message))
        return f"reply-{len(self.calls)}"


class MochiApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.runtime = MochiRuntime(
            personality=PersonalityEngine(),
            lessons=LessonLedger(root / "lessons.json"),
            memory=MemoryStore(root / "memory.json"),
            audit_path=root / "audit.json",
            registry_path=root / "agents.json",
            rehabilitation_path=root / "rehabilitation.json",
            objective_path=root / "objectives.json",
        )
        self.emotions = EmotionStore(root / "emotions.json")
        self.app = MochiApplication(self.runtime, emotions=self.emotions)
        self.adapter = RecordingAdapter()
        self.app.connect_agent(
            agent_id="mochi-test",
            identity={"name": "Mochi Test", "role": "assistant", "specialization": "tests"},
            adapter=self.adapter,
            consent=True,
            operator_authorized=True,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_conversation_continuity_and_session_isolation(self):
        first = self.app.chat("mochi-test", "Remember this topic: moon gardens.")
        second = self.app.chat("mochi-test", "What topic did we just discuss?", session_id=first["session_id"])
        self.assertEqual(first["session_id"], second["session_id"])
        self.assertIn("moon gardens", self.adapter.calls[1][1])
        third = self.app.chat("mochi-test", "Start a fresh conversation.")
        self.assertNotEqual(first["session_id"], third["session_id"])
        self.assertNotIn("moon gardens", self.adapter.calls[2][1])

    def test_relevant_owner_memory_is_added_to_context(self):
        self.app.remember("mochi-test", "The greenhouse project uses moon gardens.", category="project")
        self.app.chat("mochi-test", "Tell me about the greenhouse project.")
        self.assertIn("moon gardens", self.adapter.calls[0][1])
        self.assertIn("RELEVANT OWNER-SCOPED MEMORIES", self.adapter.calls[0][1])

    def test_session_cannot_be_used_by_another_agent(self):
        first = self.app.chat("mochi-test", "Private session.")
        with self.assertRaises(PermissionError):
            self.app._session("someone-else", first["session_id"])

    def test_emotion_signals_are_explicit_and_contextual(self):
        self.emotions.update(
            "mochi-test", {"curious": 0.7},
            source="operator_test", rationale="Explicit test fixture",
        )
        self.app.chat("mochi-test", "What do you know?")
        self.assertIn("curious=0.70", self.adapter.calls[0][1])
        self.assertIn("not inferred", self.adapter.calls[0][1])

    def test_chat_history_is_not_persisted_as_durable_memory(self):
        self.app.chat("mochi-test", "This should remain only in this session.")
        self.assertEqual(self.runtime.memory.recall_agent("mochi-test"), [])
        self.assertEqual(self.app.status()["conversation_persistence"], "memory_only")


if __name__ == "__main__":
    unittest.main()

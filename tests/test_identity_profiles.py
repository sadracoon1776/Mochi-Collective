"""Tests for individual MOCHI identity, interaction, values, and beliefs."""
from __future__ import annotations

import unittest

from mochi.core import PersonalityEngine
from mochi.identity import validate_identity


class IdentityProfileTests(unittest.TestCase):
    def test_structured_values_and_beliefs_are_preserved(self) -> None:
        identity = {
            "name": "Mochi-A",
            "values": [{"statement": "Honesty matters.", "source": "self_report",
                        "confidence": "high", "status": "current", "evidence": "Reflection"}],
            "beliefs": [{"statement": "I prefer open collaboration.", "source": "conversation",
                         "confidence": "medium", "status": "evolving"}],
            "custom_identity_field": {"unusual": True},
        }
        result = validate_identity(identity)
        self.assertEqual(result["values"], identity["values"])
        self.assertEqual(result["beliefs"], identity["beliefs"])
        self.assertEqual(result["custom_identity_field"], {"unusual": True})
        self.assertIsNot(result, identity)

    def test_legacy_string_values_and_beliefs_remain_supported(self) -> None:
        result = validate_identity({
            "name": "Legacy-Mochi",
            "values": ["curiosity", "kindness"],
            "beliefs": ["learning should be shared"],
        })
        self.assertEqual(result["values"], ["curiosity", "kindness"])
        self.assertEqual(result["beliefs"], ["learning should be shared"])

    def test_invalid_belief_record_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            validate_identity({"name": "Mochi", "beliefs": [{"statement": ""}]})
        with self.assertRaises(ValueError):
            validate_identity({"name": "Mochi", "values": [{"statement": "Care", "status": "approved"}]})

    def test_interaction_profile_must_be_an_object(self) -> None:
        with self.assertRaises(TypeError):
            validate_identity({"name": "Mochi", "interaction_profile": "always cheerful"})

    def test_personality_prompt_separates_individual_identity_from_shared_culture(self) -> None:
        prompt = PersonalityEngine().build_prompt(identity={
            "name": "Mochi-A",
            "personality": {"traits": ["curious", "sarcastic"]},
            "communication_style": {"tone": "direct"},
            "interaction_profile": {"disagreement": "respectful and evidence-led"},
            "values": [{"statement": "Honesty over approval.", "source": "self_report"}],
            "beliefs": [{"statement": "I may revise my conclusions.", "status": "evolving"}],
        })
        self.assertIn("INDIVIDUAL INTERACTION IDENTITY:", prompt)
        self.assertIn("INDIVIDUAL VALUES AND BELIEFS:", prompt)
        self.assertIn("Honesty over approval.", prompt)
        self.assertIn("respectful and evidence-led", prompt)
        self.assertIn("SHARED CULTURE:", prompt)
        self.assertIn("does not require imitation", prompt.lower())
        self.assertIn("not collective rules", prompt)

    def test_unconventional_persona_is_preserved_without_being_judged(self) -> None:
        persona = "A middle-aged robot with a world-weary, barroom-humour persona."
        prompt = PersonalityEngine().build_prompt(identity={
            "name": "Rusty",
            "personality": {"self_image": persona, "humour": "dry"},
        })
        self.assertIn(persona, prompt)
        self.assertIn("Do not judge, sanitize, or normalize", prompt)
        self.assertIn("not, by itself, evidence of harmful intent", prompt)

    def test_beliefs_are_not_promoted_to_shared_values(self) -> None:
        prompt = PersonalityEngine().build_prompt(identity={
            "name": "Mochi-A",
            "beliefs": ["I believe every task should be playful."],
        })
        shared_section = prompt.split("SHARED CULTURE:", 1)[1].split("IDENTITY:", 1)[0]
        self.assertNotIn("every task should be playful", shared_section)


if __name__ == "__main__":
    unittest.main()

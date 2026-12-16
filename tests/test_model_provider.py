"""Tests for MOCHI's provider-neutral model adapter."""
import json
import os
import unittest
from unittest.mock import patch

from mochi.model_provider import ModelProviderError, OpenAICompatibleAdapter


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit=-1):
        return self.body[:limit]


class ModelProviderTests(unittest.TestCase):
    def make_adapter(self):
        return OpenAICompatibleAdapter(
            base_url="https://models.example.test/v1",
            model="example-model",
            api_key="test-secret",
        )

    def test_sends_standard_chat_completion_and_returns_text(self):
        body = json.dumps({
            "choices": [{"message": {"content": "  Hello from MOCHI.  "}}]
        }).encode()
        with patch("urllib.request.urlopen", return_value=FakeResponse(body)) as call:
            result = self.make_adapter().generate(
                system_prompt="You are MOCHI.",
                message="Say hello.",
            )
        self.assertEqual(result, "Hello from MOCHI.")
        request = call.call_args.args[0]
        self.assertEqual(request.full_url, "https://models.example.test/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "example-model")
        self.assertEqual(payload["messages"][0]["role"], "system")
        self.assertEqual(payload["messages"][1]["content"], "Say hello.")

    def test_environment_factory_reads_only_named_environment_values(self):
        with patch.dict(os.environ, {
            "MOCHI_MODEL_BASE_URL": "https://provider.example/v1",
            "MOCHI_MODEL_NAME": "model-a",
            "MOCHI_MODEL_API_KEY": "secret",
        }, clear=False):
            adapter = OpenAICompatibleAdapter.from_environment()
        self.assertEqual(adapter.model, "model-a")

    def test_rejects_insecure_or_credential_bearing_urls(self):
        for url in (
            "http://provider.example/v1",
            "https://user:pass@provider.example/v1",
            "https://provider.example/v1?token=secret",
            "https://provider.example/v1#fragment",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                OpenAICompatibleAdapter(
                    base_url=url, model="m", api_key="k"
                )

    def test_rejects_invalid_configuration_and_prompts(self):
        with self.assertRaises(ValueError):
            OpenAICompatibleAdapter(
                base_url="https://provider.example/v1",
                model="m", api_key="", timeout_seconds=30,
            )
        with self.assertRaises(ValueError):
            OpenAICompatibleAdapter(
                base_url="https://provider.example/v1",
                model="m", api_key="k", timeout_seconds=0,
            )
        with self.assertRaises(ValueError):
            self.make_adapter().generate(system_prompt="", message="hello")

    def test_provider_error_does_not_leak_response_body(self):
        import urllib.error
        error = urllib.error.HTTPError(
            "https://provider.example", 401, "unauthorized",
            hdrs=None, fp=None,
        )
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(ModelProviderError, "HTTP 401") as caught:
                self.make_adapter().generate(
                    system_prompt="system", message="hello"
                )
        self.assertNotIn("test-secret", str(caught.exception))

    def test_invalid_provider_payload_is_rejected(self):
        with patch(
            "urllib.request.urlopen",
            return_value=FakeResponse(b'{"unexpected": true}'),
        ):
            with self.assertRaises(ModelProviderError):
                self.make_adapter().generate(
                    system_prompt="system", message="hello"
                )


if __name__ == "__main__":
    unittest.main()

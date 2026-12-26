"""End-to-end smoke tests for the canonical uppercase MOCHI model.

The regular framework suite can run without PyTorch. CI has a dedicated CPU
job that installs PyTorch and executes these tests against a freshly trained
temporary checkpoint; no repository data or model artifacts are modified.
"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TORCH_AVAILABLE = importlib.util.find_spec("torch") is not None

from MOCHI.model.corpus import prepare_corpus
from MOCHI.model.training import train
from MOCHI.model.provider import LocalModelAdapter


class UppercaseModelCorpusTests(unittest.TestCase):
    def test_corpus_preparation_is_deduplicated_and_auditable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "input.txt"
            paragraphs = [f"Paragraph {index}: MOCHI learns from attributed source material."
                          for index in range(80)]
            source.write_text("\n\n".join(paragraphs + paragraphs[:5]), encoding="utf-8")
            result = prepare_corpus(
                source_dir=root,
                output_path=root / "build" / "corpus.txt",
                manifest_path=root / "build" / "manifest.json",
                sources=("input.txt", "not-present.txt"),
            )

            corpus = (root / "build" / "corpus.txt").read_text(encoding="utf-8")
            manifest = json.loads((root / "build" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(result["unique_paragraphs"], 80)
            self.assertEqual(manifest["unique_paragraphs"], 80)
            self.assertEqual(manifest["missing_sources"], ["not-present.txt"])
            self.assertEqual(corpus.count("[Source: input.txt]"), 80)
            self.assertEqual(len(corpus), result["corpus_characters"])
            self.assertTrue(result["corpus_sha256"])


@unittest.skipUnless(TORCH_AVAILABLE, "PyTorch is installed only in the dedicated model CI job")
class UppercaseModelTrainingIntegrationTests(unittest.TestCase):
    def test_train_reload_and_generate_through_host_adapter(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus_path = root / "corpus.txt"
            checkpoint_path = root / "model.pt"
            corpus_text = ("MOCHI says hello. Curious minds learn together.\n" * 120)
            corpus_path.write_text(corpus_text, encoding="utf-8")

            metadata = train(corpus_path, checkpoint_path, steps=1)

            self.assertTrue(checkpoint_path.is_file())
            self.assertTrue(checkpoint_path.with_suffix(".json").is_file())
            self.assertEqual(metadata["steps"], 1)
            self.assertEqual(metadata["corpus_sha256"], __import__("hashlib").sha256(
                corpus_path.read_bytes()
            ).hexdigest())

            adapter = LocalModelAdapter(checkpoint_path)
            with patch("MOCHI.model.provider.MAX_GENERATED_TOKENS", 8):
                response = adapter.generate(
                    system_prompt="MOCHI says hello. Curious minds learn together.",
                    message="MOCHI says hello.",
                )
            self.assertIsInstance(response, str)
            self.assertTrue(response.strip())
            self.assertLessEqual(len(response), 400)


if __name__ == "__main__":
    unittest.main()

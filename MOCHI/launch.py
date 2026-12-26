"""One-click local-first MOCHI launcher. Legacy checkpoints are preserved."""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = Path(__file__).resolve().parent
CORPUS = PACKAGE / "build" / "corpus.txt"
CHECKPOINT = PACKAGE / "build" / "mochi_tiny_v1.pt"
METADATA = CHECKPOINT.with_suffix(".json")

def run_module(module, *args):
    subprocess.run([sys.executable, "-m", module, *args], cwd=ROOT, check=True)

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=3000)
    parser.add_argument("--retrain", action="store_true")
    args = parser.parse_args(argv)

    # Recompute source hashes each launch so edits to any training source are
    # detected. The corpus builder never mutates the original source files.
    run_module("MOCHI.data_pipeline")
    corpus_manifest = json.loads(CORPUS.with_name("corpus_manifest.json").read_text(encoding="utf-8"))
    checkpoint_metadata = {}
    if METADATA.is_file():
        try:
            checkpoint_metadata = json.loads(METADATA.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            checkpoint_metadata = {}
    corpus_changed = checkpoint_metadata.get("corpus_sha256") != corpus_manifest.get("corpus_sha256")
    if args.retrain or not CHECKPOINT.exists() or corpus_changed or not METADATA.is_file():
        print("Training corpus changed or checkpoint is missing; training the local model.")
        run_module("MOCHI.train", "--steps", str(args.steps))
    run_module("MOCHI.server")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

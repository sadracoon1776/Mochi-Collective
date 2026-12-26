"""One-click launcher for the uppercase MOCHI model and lowercase host framework."""
from __future__ import annotations
import argparse, json, subprocess, sys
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
    run_module("MOCHI.model.corpus")
    manifest_path = CORPUS.with_name("corpus_manifest.json")
    corpus_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    checkpoint_metadata = {}
    if METADATA.is_file():
        try: checkpoint_metadata = json.loads(METADATA.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): checkpoint_metadata = {}
    changed = checkpoint_metadata.get("corpus_sha256") != corpus_manifest.get("corpus_sha256")
    if args.retrain or not CHECKPOINT.exists() or changed or not METADATA.is_file():
        print("MOCHI model corpus changed or checkpoint missing; training the uppercase model.")
        run_module("MOCHI.model.training", "--steps", str(args.steps))
    run_module("MOCHI.server")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())

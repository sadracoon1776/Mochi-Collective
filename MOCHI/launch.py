"""One-click local-first MOCHI launcher. Legacy checkpoints are preserved."""
from __future__ import annotations
import argparse, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PACKAGE = Path(__file__).resolve().parent
CORPUS = PACKAGE / "build" / "corpus.txt"
CHECKPOINT = PACKAGE / "build" / "mochi_tiny_v1.pt"

def run_module(module, *args):
    subprocess.run([sys.executable, "-m", module, *args], cwd=ROOT, check=True)

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=3000)
    parser.add_argument("--retrain", action="store_true")
    args = parser.parse_args(argv)
    if not CORPUS.exists():
        run_module("MOCHI.data_pipeline")
    if args.retrain or not CHECKPOINT.exists():
        run_module("MOCHI.train", "--steps", str(args.steps))
    run_module("MOCHI.server")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

"""Compatibility entry point for the new versioned local training pipeline.

Use `python -m MOCHI.data_pipeline` followed by `python -m MOCHI.train`.
The old character-only checkpoint is preserved but is no longer overwritten.
"""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from MOCHI.data_pipeline import main as prepare_main
from MOCHI.train import main as train_main

if __name__ == "__main__":
    prepare_main([])
    raise SystemExit(train_main())

"""Compatibility entry point for MOCHI's canonical model trainer."""
from .model.training import DEFAULT_STEPS, BATCH_SIZE, train, main
if __name__ == "__main__":
    raise SystemExit(main())

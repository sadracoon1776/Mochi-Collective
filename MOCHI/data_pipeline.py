"""Compatibility entry point for MOCHI's canonical model corpus pipeline."""
from .model.corpus import DEFAULT_SOURCES, MIN_CORPUS_CHARS, MAX_SOURCE_BYTES, prepare_corpus, main
if __name__ == "__main__":
    raise SystemExit(main())

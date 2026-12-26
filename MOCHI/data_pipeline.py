"""Reproducible, provenance-preserving corpus preparation for the local model.

Run from the repository root:
    python -m MOCHI.data_pipeline
    python -m MOCHI.data_pipeline --output MOCHI/build/corpus.txt

Source files are read-only. Generated artifacts are kept under MOCHI/build/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCES = (
    "input.txt", "language_book.txt", "books_backup.txt", "words.txt",
    "grammar.txt", "mochi_chat.txt", "mochi_qa.txt",
)
MAX_SOURCE_BYTES = 20_000_000
MIN_CORPUS_CHARS = 1000


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_source(path: Path) -> tuple[str, dict]:
    raw = path.read_bytes()
    if len(raw) > MAX_SOURCE_BYTES:
        raise ValueError(f"Source exceeds {MAX_SOURCE_BYTES} bytes: {path.name}")
    text = raw.decode("utf-8-sig", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\t ]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text, {
        "name": path.name,
        "sha256": _digest(raw),
        "bytes": len(raw),
        "characters": len(text),
    }


def _paragraphs(text: str) -> Iterable[str]:
    for part in re.split(r"\n\s*\n", text):
        cleaned = part.strip()
        if cleaned:
            yield cleaned


def prepare_corpus(
    source_dir: Path = ROOT,
    output_path: Path = ROOT / "build" / "corpus.txt",
    manifest_path: Path | None = None,
    sources: tuple[str, ...] = DEFAULT_SOURCES,
) -> dict:
    """Combine available text sources, deduplicate paragraphs, and record provenance."""
    output_path = output_path.resolve()
    manifest_path = (manifest_path or output_path.with_name("corpus_manifest.json")).resolve()
    seen: set[str] = set()
    records: list[tuple[str, str]] = []
    source_records = []
    missing = []
    for filename in sources:
        path = source_dir / filename
        if not path.is_file():
            missing.append(filename)
            continue
        text, metadata = _read_source(path)
        source_records.append(metadata)
        for paragraph in _paragraphs(text):
            key = re.sub(r"\s+", " ", paragraph).casefold()
            if key not in seen:
                seen.add(key)
                records.append((filename, paragraph))

    if not records:
        raise ValueError("No usable text sources were found.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    chunks = []
    for filename, paragraph in records:
        chunks.append(f"\n\n[Source: {filename}]\n{paragraph}")
    corpus = "\n".join(chunks).strip() + "\n"
    if len(corpus) < MIN_CORPUS_CHARS:
        raise ValueError(
            f"Prepared corpus has {len(corpus)} characters; at least "
            f"{MIN_CORPUS_CHARS} are required for the experimental trainer."
        )
    output_path.write_text(corpus, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "corpus_file": output_path.name,
        "corpus_sha256": _digest(corpus.encode("utf-8")),
        "corpus_characters": len(corpus),
        "unique_paragraphs": len(records),
        "sources": source_records,
        "missing_sources": missing,
        "notes": [
            "Source files were not modified.",
            "Paragraph-level exact deduplication is applied after whitespace normalization.",
            "This is a raw language-model corpus, not a curated instruction dataset.",
            "Review source permissions and attribution before redistribution or training.",
        ],
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "corpus.txt")
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)
    manifest = prepare_corpus(args.source_dir, args.output, args.manifest)
    print(json.dumps({
        "corpus_file": str(args.output),
        "characters": manifest["corpus_characters"],
        "unique_paragraphs": manifest["unique_paragraphs"],
        "sources_used": len(manifest["sources"]),
        "missing_sources": manifest["missing_sources"],
        "sha256": manifest["corpus_sha256"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Train MOCHI's experimental local character model.

Usage:
    python -m MOCHI.data_pipeline
    python -m MOCHI.train --steps 3000

The trainer saves a versioned checkpoint with its vocabulary and architecture.
"""
from __future__ import annotations

import argparse
import json
import hashlib
from pathlib import Path

from .data_pipeline import ROOT, prepare_corpus
from .local_model import BLOCK_SIZE, EMBED_DIM, HEADS, LAYERS, build_model, require_torch

DEFAULT_STEPS = 3000
BATCH_SIZE = 32


def train(
    corpus_path: Path = ROOT / "build" / "corpus.txt",
    checkpoint_path: Path = ROOT / "build" / "mochi_tiny_v1.pt",
    *,
    steps: int = DEFAULT_STEPS,
) -> dict:
    if not isinstance(steps, int) or isinstance(steps, bool) or not 1 <= steps <= 1_000_000:
        raise ValueError("steps must be an integer between 1 and 1,000,000.")
    if not corpus_path.is_file():
        prepare_corpus(output_path=corpus_path)
    corpus_bytes = corpus_path.read_bytes()
    text = corpus_bytes.decode("utf-8")
    if len(text) <= BLOCK_SIZE + 1:
        raise ValueError("Corpus is too short for the configured context window.")
    vocabulary = sorted(set(text))
    to_id = {character: index for index, character in enumerate(vocabulary)}
    torch, _, F = require_torch()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    encoded = torch.tensor([to_id[character] for character in text], dtype=torch.long)
    model = build_model(len(vocabulary)).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4)
    losses = []
    for step in range(steps):
        starts = torch.randint(
            0, len(encoded) - BLOCK_SIZE - 1, (BATCH_SIZE,)
        )
        x = torch.stack([encoded[i:i + BLOCK_SIZE] for i in starts]).to(device)
        y = torch.stack([encoded[i + 1:i + BLOCK_SIZE + 1] for i in starts]).to(device)
        logits = model(x)
        loss = F.cross_entropy(logits.reshape(-1, len(vocabulary)), y.reshape(-1))
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        if step % 100 == 0 or step == steps - 1:
            losses.append({"step": step + 1, "loss": round(float(loss.item()), 6)})
            print(f"step {step + 1}/{steps}: loss={loss.item():.4f}")

    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    checkpoint = {
        "format": "mochi-tiny-character-gpt",
        "format_version": 1,
        "architecture": {
            "block_size": BLOCK_SIZE, "embed_dim": EMBED_DIM,
            "heads": HEADS, "layers": LAYERS,
        },
        "vocabulary": vocabulary,
        "model_state_dict": model.cpu().state_dict(),
        "training": {
            "steps": steps, "batch_size": BATCH_SIZE,
            "corpus_sha256": hashlib.sha256(corpus_bytes).hexdigest(),
            "corpus_characters": len(text),
            "loss_checkpoints": losses,
        },
    }
    torch.save(checkpoint, checkpoint_path)
    metadata = {
        "format": checkpoint["format"],
        "format_version": checkpoint["format_version"],
        "checkpoint": checkpoint_path.name,
        "corpus_sha256": checkpoint["training"]["corpus_sha256"],
        "steps": steps,
        "vocabulary_size": len(vocabulary),
        "device": str(device),
    }
    checkpoint_path.with_suffix(".json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    return metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=ROOT / "build" / "corpus.txt")
    parser.add_argument("--checkpoint", type=Path, default=ROOT / "build" / "mochi_tiny_v1.pt")
    parser.add_argument("--steps", type=int, default=DEFAULT_STEPS)
    args = parser.parse_args(argv)
    print(json.dumps(train(args.corpus, args.checkpoint, steps=args.steps), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

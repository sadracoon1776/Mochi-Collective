"""Optional PyTorch character model shared by training and inference.

This model is intentionally an experimental, tiny character predictor. It is
not a pretrained reasoning model and should not be described as one.
"""
from __future__ import annotations

BLOCK_SIZE = 128
EMBED_DIM = 128
HEADS = 4
LAYERS = 4


def require_torch():
    try:
        import torch
        import torch.nn as nn
        import torch.nn.functional as F
    except ImportError as exc:
        raise RuntimeError(
            "The local experimental model requires PyTorch. Install a build "
            "matching your hardware from https://pytorch.org/get-started/locally/."
        ) from exc
    return torch, nn, F


def build_model(vocab_size: int):
    torch, nn, _ = require_torch()

    class TransformerBlock(nn.Module):
        def __init__(self):
            super().__init__()
            self.norm1 = nn.LayerNorm(EMBED_DIM)
            self.attention = nn.MultiheadAttention(
                EMBED_DIM, HEADS, batch_first=True
            )
            self.norm2 = nn.LayerNorm(EMBED_DIM)
            self.mlp = nn.Sequential(
                nn.Linear(EMBED_DIM, 4 * EMBED_DIM),
                nn.GELU(),
                nn.Linear(4 * EMBED_DIM, EMBED_DIM),
            )

        def forward(self, value):
            length = value.size(1)
            mask = torch.triu(
                torch.ones(length, length, dtype=torch.bool, device=value.device),
                diagonal=1,
            )
            normalized = self.norm1(value)
            value = value + self.attention(
                normalized, normalized, normalized,
                attn_mask=mask, need_weights=False,
            )[0]
            return value + self.mlp(self.norm2(value))

    class TinyGPT(nn.Module):
        def __init__(self):
            super().__init__()
            self.token = nn.Embedding(vocab_size, EMBED_DIM)
            self.position = nn.Embedding(BLOCK_SIZE, EMBED_DIM)
            self.blocks = nn.Sequential(
                *[TransformerBlock() for _ in range(LAYERS)]
            )
            self.norm = nn.LayerNorm(EMBED_DIM)
            self.head = nn.Linear(EMBED_DIM, vocab_size)

        def forward(self, token_ids):
            positions = torch.arange(token_ids.size(1), device=token_ids.device)
            hidden = self.token(token_ids) + self.position(positions)
            return self.head(self.norm(self.blocks(hidden)))

    return TinyGPT()

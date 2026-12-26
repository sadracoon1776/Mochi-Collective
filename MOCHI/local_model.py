"""Compatibility import for the canonical uppercase MOCHI model architecture."""
from .model.core import BLOCK_SIZE, EMBED_DIM, HEADS, LAYERS, build_model, require_torch
__all__ = ["BLOCK_SIZE", "EMBED_DIM", "HEADS", "LAYERS", "build_model", "require_torch"]

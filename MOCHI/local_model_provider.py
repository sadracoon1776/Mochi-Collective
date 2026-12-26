"""Compatibility import for the canonical uppercase MOCHI model adapter."""
from .model.provider import LocalModelAdapter, ModelProviderError
LocalTinyModelAdapter = LocalModelAdapter
__all__ = ["LocalModelAdapter", "LocalTinyModelAdapter", "ModelProviderError"]

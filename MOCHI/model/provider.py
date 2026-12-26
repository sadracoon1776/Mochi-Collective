"""Local checkpoint adapter implementing the host AgentAdapter protocol.

The model has text generation only. It receives the host-composed identity and
context prompt, and has no direct tools, filesystem or network access.
"""
from __future__ import annotations
from pathlib import Path
from .core import BLOCK_SIZE, build_model, require_torch

MAX_PROMPT_CHARS = 20_000
MAX_GENERATED_TOKENS = 400

class ModelProviderError(RuntimeError):
    """The local model could not load or generate a valid response."""

class LocalModelAdapter:
    def __init__(self, checkpoint_path: Path):
        self.checkpoint_path = Path(checkpoint_path)
        if not self.checkpoint_path.is_file():
            raise FileNotFoundError(f"Local checkpoint not found: {self.checkpoint_path}")
        torch, _, _ = require_torch()
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        try:
            checkpoint = torch.load(self.checkpoint_path, map_location=self.device, weights_only=True)
        except TypeError as exc:
            raise ModelProviderError("Installed PyTorch lacks safe weights-only checkpoint loading.") from exc
        except Exception as exc:
            raise ModelProviderError("Local checkpoint could not be safely loaded.") from exc
        expected = {"block_size": BLOCK_SIZE, "embed_dim": 128, "heads": 4, "layers": 4}
        if (not isinstance(checkpoint, dict)
            or checkpoint.get("format") != "mochi-tiny-character-gpt"
            or checkpoint.get("format_version") != 1
            or checkpoint.get("architecture") != expected
            or not isinstance(checkpoint.get("vocabulary"), list)
            or not all(isinstance(c, str) and len(c) == 1 for c in checkpoint["vocabulary"])):
            raise ModelProviderError("Checkpoint format or architecture is unsupported.")
        self.vocabulary = checkpoint["vocabulary"]
        if not self.vocabulary or len(set(self.vocabulary)) != len(self.vocabulary):
            raise ModelProviderError("Checkpoint vocabulary is invalid.")
        self.to_id = {character: index for index, character in enumerate(self.vocabulary)}
        self.model = build_model(len(self.vocabulary)).to(self.device)
        try:
            self.model.load_state_dict(checkpoint["model_state_dict"], strict=True)
        except Exception as exc:
            raise ModelProviderError("Checkpoint weights do not match the declared architecture.") from exc
        self.model.eval()

    def generate(self, *, system_prompt: str, message: str) -> str:
        if not isinstance(system_prompt, str) or not system_prompt.strip() or len(system_prompt) > MAX_PROMPT_CHARS:
            raise ValueError(f"system_prompt must contain 1–{MAX_PROMPT_CHARS} characters.")
        if not isinstance(message, str) or not message.strip() or len(message) > MAX_PROMPT_CHARS:
            raise ValueError(f"message must contain 1–{MAX_PROMPT_CHARS} characters.")
        torch, _, F = require_torch()
        prompt = f"{system_prompt}\n\nUSER: {message}\nMOCHI:"
        ids = [self.to_id[c] for c in prompt if c in self.to_id]
        if not ids:
            raise ModelProviderError("Prompt contains no characters in the model vocabulary.")
        generated = []
        with torch.inference_mode():
            for _ in range(MAX_GENERATED_TOKENS):
                context = torch.tensor([ids[-BLOCK_SIZE:]], dtype=torch.long, device=self.device)
                logits = self.model(context)[0, -1]
                next_id = int(torch.multinomial(F.softmax(logits, dim=-1), 1).item())
                ids.append(next_id)
                character = self.vocabulary[next_id]
                generated.append(character)
                if character == "\n" and len(generated) > 20:
                    break
        result = "".join(generated).strip()
        return result or "I could not form a response from this checkpoint yet."

"""A tiny GPT that learns to write one character at a time.

1. Install PyTorch:   pip install torch
2. Put some text in input.txt next to this file (a few hundred KB or more is best).
3. Run:               python tiny_llm.py
"""
import sys

import torch
import torch.nn as nn
import torch.nn.functional as F

BLOCK = 64        # how many characters the model can look back at
BATCH = 32        # examples per training step
DIM = 128         # size of each character's internal representation
HEADS = 4
LAYERS = 4
STEPS = 3000
device = "cuda" if torch.cuda.is_available() else "cpu"

# --- Data: turn text into numbers ---
# Optional: python tiny_llm.py https://... or sources.txt adds web text first
if __name__ == "__main__" and len(sys.argv) > 1:
    import stripper
    stripper.main(sys.argv[1:])

with open("input.txt", encoding="utf-8") as f:
    text = f.read()
assert len(text) > 1000, "input.txt needs more text"
chars = sorted(set(text))
to_id = {c: i for i, c in enumerate(chars)}
data = torch.tensor([to_id[c] for c in text])


def get_batch():
    starts = torch.randint(len(data) - BLOCK - 1, (BATCH,)).tolist()
    x = torch.stack([data[i:i + BLOCK] for i in starts])
    y = torch.stack([data[i + 1:i + BLOCK + 1] for i in starts])  # the next characters
    return x.to(device), y.to(device)


# --- The neural network ---
class Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.norm1 = nn.LayerNorm(DIM)
        self.attn = nn.MultiheadAttention(DIM, HEADS, batch_first=True)
        self.norm2 = nn.LayerNorm(DIM)
        self.mlp = nn.Sequential(nn.Linear(DIM, 4 * DIM), nn.GELU(), nn.Linear(4 * DIM, DIM))

    def forward(self, x):
        n = x.size(1)
        # True means "not allowed to look": no peeking at future characters
        mask = torch.triu(torch.ones(n, n, dtype=torch.bool, device=x.device), 1)
        h = self.norm1(x)
        x = x + self.attn(h, h, h, attn_mask=mask, need_weights=False)[0]
        return x + self.mlp(self.norm2(x))


class TinyGPT(nn.Module):
    def __init__(self):
        super().__init__()
        self.token = nn.Embedding(len(chars), DIM)
        self.position = nn.Embedding(BLOCK, DIM)
        self.blocks = nn.Sequential(*[Block() for _ in range(LAYERS)])
        self.norm = nn.LayerNorm(DIM)
        self.head = nn.Linear(DIM, len(chars))

    def forward(self, ids):
        pos = torch.arange(ids.size(1), device=ids.device)
        x = self.token(ids) + self.position(pos)
        return self.head(self.norm(self.blocks(x)))


model = TinyGPT().to(device)


# --- Writing: predict one character, add it, repeat ---
@torch.no_grad()
def generate(prompt, length=500):
    ids = [to_id[c] for c in prompt if c in to_id] or [0]
    for _ in range(length):
        logits = model(torch.tensor([ids[-BLOCK:]], device=device))[0, -1]
        ids.append(torch.multinomial(F.softmax(logits, dim=-1), 1).item())
    return "".join(chars[i] for i in ids)


if __name__ == "__main__":
    # --- Training: guess, measure the error, adjust ---
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4)

    for step in range(STEPS):
        x, y = get_batch()
        loss = F.cross_entropy(model(x).flatten(0, 1), y.flatten())
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        if step % 200 == 0:
            print(f"step {step}: loss {loss.item():.3f}")

    torch.save(model.state_dict(), "tiny_llm.pt")
    model.eval()
    print(generate("The "))

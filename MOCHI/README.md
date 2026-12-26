# MOCHI — model-first architecture

The uppercase `MOCHI/` directory is the canonical home of MOCHI's model:
architecture, training, corpus preparation, checkpoint format and inference
adapter all live in `MOCHI/model/`.

The lowercase `mochi/` package is the host framework around that model. It
provides agent identity and lifecycle, prompt construction, memory, emotions,
permissions, knowledge review, planning and safety boundaries. It does not own
or replace the model. The model implements the framework's narrow
`generate(system_prompt, message)` adapter contract.

## Run

From the repository root, run `MOCHI/MOCHI.bat` or:

```powershell
python -m MOCHI.launch
```

The launcher prepares source text from the files in this directory, checks
whether the corpus changed, trains the local checkpoint if needed, and starts
the loopback server. To retrain deliberately:

```powershell
python -m MOCHI.launch --retrain --steps 3000
```

Install PyTorch for the machine before first launch. The trainer selects CUDA
when available and otherwise uses CPU. The current character-level transformer
is experimental and is not a pretrained reasoning model. Raw books and word
lists are not instruction-tuning data; better assistant behavior requires
curated, licensed conversational examples and evaluation.

## Model layout

- `model/core.py`: architecture.
- `model/provider.py`: safe checkpoint loading and generation adapter.
- `model/corpus.py`: read-only source ingestion and corpus manifest.
- `model/training.py`: training and versioned checkpoint creation.
- `build/mochi_tiny_v1.pt`: generated checkpoint (not committed).

The old top-level model module paths remain as compatibility shims. New code
should import from `MOCHI.model`.

## Host integration

`MOCHI/server.py` constructs the lowercase host framework and injects the
uppercase model adapter. The browser extension talks to this single local
application. The host composes identity and context; the model only generates
text. No shell, filesystem, browser or arbitrary action tools are exposed to
the model. Durable memory is saved only through an explicit save action.

Local mode is the default and sends no prompts off-device. Remote mode is
opt-in through `MOCHI_MODEL_PROVIDER=remote` and the documented
`MOCHI_MODEL_BASE_URL`, `MOCHI_MODEL_NAME` and `MOCHI_MODEL_API_KEY`
environment variables.

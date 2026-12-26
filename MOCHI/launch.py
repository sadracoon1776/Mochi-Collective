"""One-click start: add lessons, retrain if needed, then start the chat."""
import hashlib
import subprocess
import sys
from pathlib import Path

data, model, record = Path("input.txt"), Path("tiny_llm.pt"), Path("trained_on.txt")

text = data.read_text(encoding="utf-8") if data.exists() else ""
lessons = Path("grammar.txt")
if lessons.exists():
    extra = lessons.read_text(encoding="utf-8")
    if extra.strip() not in text:
        text = text.rstrip() + "\n\n" + extra
        data.write_text(text, encoding="utf-8")
        print("Added grammar lessons.")

if not text:
    sys.exit("input.txt is missing or empty.")

fingerprint = hashlib.sha256(text.encode()).hexdigest()
if not model.exists() or not record.exists() or record.read_text() != fingerprint:
    print("Training data changed, so MOCHI is learning. Please wait...")
    subprocess.run([sys.executable, "tiny_llm.py"], check=True)
    record.write_text(fingerprint)

subprocess.run([sys.executable, "chat_server.py"])

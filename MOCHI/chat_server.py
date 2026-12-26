"""Chat mode: type a question, get one answer. Run: python chat_server.py"""
import difflib
import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer

import torch
from tiny_llm import model, chars, to_id, device, BLOCK

model.load_state_dict(torch.load("tiny_llm.pt", map_location=device))
model.eval()


def clean(q):
    return re.sub(r"[^a-z0-9 ]", "", q.lower()).strip()


with open("input.txt", encoding="utf-8") as f:
    KNOWN = {clean(q): q for q in re.findall(r"^Q: (.+)$", f.read(), re.M)}


@torch.no_grad()
def answer(question):
    # Only answer questions close to one in the training file
    match = difflib.get_close_matches(clean(question), list(KNOWN), n=1, cutoff=0.85)
    if not match:
        return "I don't know that yet."
    question = KNOWN[match[0]]
    prompt = f"Q: {question.strip()}\nA:"
    ids = [to_id[c] for c in prompt if c in to_id]
    reply = ""
    while len(reply) < 200:
        logits = model(torch.tensor([ids[-BLOCK:]], device=device))[0, -1]
        ids.append(int(logits.argmax()))  # always take the likeliest character
        reply += chars[ids[-1]]
        if reply.endswith("\n"):  # end of the answer
            break
    return reply.strip()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.headers.get("Content-Type") != "application/json":
            return self.send_error(415)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        out = json.dumps({"text": answer(body["prompt"])}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)


if __name__ == "__main__":
    print("MOCHI chat running at http://127.0.0.1:8000")
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()

"""Run after training: python server.py"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

import torch
from tiny_llm import model, generate, device

model.load_state_dict(torch.load("tiny_llm.pt", map_location=device))
model.eval()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        # Requiring JSON stops ordinary web pages from using your server
        if self.headers.get("Content-Type") != "application/json":
            return self.send_error(415)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        out = json.dumps({"text": generate(body["prompt"], 300)}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)


print("Model running at http://127.0.0.1:8000")
HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()

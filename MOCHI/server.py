"""Local-only HTTP bridge from the browser extension into the MOCHI runtime."""
from __future__ import annotations
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from run import build_runtime
from .local_model_provider import LocalTinyModelAdapter

HOST, PORT, MAX_BODY_BYTES = "127.0.0.1", 8000, 24_000

def build_connected_runtime():
    checkpoint = Path(os.environ.get("MOCHI_LOCAL_CHECKPOINT", str(Path(__file__).resolve().parent / "build" / "mochi_tiny_v1.pt")))
    runtime = build_runtime()
    identity = {"name": "Mochi", "role": "local-first assistant", "specialization": "experimental local language generation"}
    runtime.introduce_agent(agent_id="mochi-local", identity=identity, declared_capabilities=["text_generation"], introduction_source="local_operator_start")
    runtime.evaluate_agent("mochi-local")
    runtime.register_agent(agent_id="mochi-local", identity=identity, adapter=LocalTinyModelAdapter(checkpoint), consent=True, operator_authorized=True)
    return runtime

class MochiHandler(BaseHTTPRequestHandler):
    runtime = None
    def _send_json(self, status, value):
        encoded = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)
    def do_GET(self):
        if self.path != "/health":
            return self._send_json(404, {"error": "not_found"})
        self._send_json(200, {"status": "ready", "agent": "mochi-local", "model": "local-experimental"})
    def do_POST(self):
        if self.path != "/chat":
            return self._send_json(404, {"error": "not_found"})
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            return self._send_json(415, {"error": "content_type_must_be_application_json"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._send_json(400, {"error": "invalid_content_length"})
        if size < 1 or size > MAX_BODY_BYTES:
            return self._send_json(413, {"error": "request_too_large_or_empty"})
        try:
            body = json.loads(self.rfile.read(size).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._send_json(400, {"error": "invalid_json"})
        if not isinstance(body, dict) or set(body) != {"prompt"}:
            return self._send_json(400, {"error": "expected_prompt_field_only"})
        prompt = body["prompt"]
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 20_000:
            return self._send_json(400, {"error": "prompt_must_contain_1_to_20000_characters"})
        try:
            result = self.runtime.dispatch("mochi-local", prompt.strip())
        except Exception:
            return self._send_json(503, {"error": "local_generation_failed"})
        self._send_json(200, {"text": result.get("response", "")})
    def log_message(self, fmt, *args):
        return

def main():
    runtime = build_connected_runtime()
    MochiHandler.runtime = runtime
    port = int(os.environ.get("MOCHI_LOCAL_PORT", str(PORT)))
    if not 1 <= port <= 65535:
        raise ValueError("MOCHI_LOCAL_PORT must be between 1 and 65535.")
    server = HTTPServer((HOST, port), MochiHandler)
    print(f"MOCHI local runtime listening on http://{HOST}:{port}")
    print("Loopback only. No tools or host actions are exposed.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping MOCHI.")
    finally:
        server.server_close()
        runtime.disconnect_agent("mochi-local")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

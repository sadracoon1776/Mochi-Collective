"""Loopback-only HTTP host for the unified MOCHI application."""
from __future__ import annotations

import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from run import build_runtime
from mochi.application import MochiApplication
from mochi.emotions import EmotionStore
from .local_model_provider import LocalTinyModelAdapter
from mochi.model_provider import OpenAICompatibleAdapter

HOST, DEFAULT_PORT, MAX_BODY_BYTES = "127.0.0.1", 8000, 24_000
AGENT_ID = "mochi-local"


def build_application() -> MochiApplication:
    checkpoint = Path(os.environ.get(
        "MOCHI_LOCAL_CHECKPOINT",
        str(Path(__file__).resolve().parent / "build" / "mochi_tiny_v1.pt"),
    ))
    runtime = build_runtime()
    emotions = EmotionStore(Path(runtime.registry_path).parent / "emotions.json")
    application = MochiApplication(runtime, emotions=emotions)
    provider_name = os.environ.get("MOCHI_MODEL_PROVIDER", "local").strip().lower()
    if provider_name == "local":
        adapter = LocalTinyModelAdapter(checkpoint)
        model_label = "local-experimental"
    elif provider_name == "remote":
        adapter = OpenAICompatibleAdapter.from_environment()
        model_label = os.environ.get("MOCHI_MODEL_NAME", "remote-compatible")
    else:
        raise ValueError("MOCHI_MODEL_PROVIDER must be 'local' or 'remote'.")
    application.model_info = {"provider": provider_name, "model": model_label}
    identity = {
        "name": "Mochi",
        "role": "local-first assistant",
        "specialization": "experimental local language generation",
    }
    application.connect_agent(
        agent_id=AGENT_ID,
        identity=identity,
        adapter=adapter,
        consent=True,
        operator_authorized=True,
        declared_capabilities=["text_generation"],
    )
    return application


class MochiHandler(BaseHTTPRequestHandler):
    application: MochiApplication | None = None
    extension_id: str = ""

    def _origin(self) -> str | None:
        origin = self.headers.get("Origin", "")
        if not origin:
            return None
        match = re.fullmatch(r"chrome-extension://([a-p]{32})", origin)
        if not match:
            return ""
        if self.extension_id and match.group(1) != self.extension_id:
            return ""
        return origin

    def _send_json(self, status: int, value: dict):
        encoded = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        origin = self._origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(encoded)

    def _request_allowed(self) -> bool:
        host = self.headers.get("Host", "")
        allowed_hosts = {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }
        if host not in allowed_hosts:
            self._send_json(403, {"error": "invalid_host"})
            return False
        origin = self._origin()
        if origin == "":
            self._send_json(403, {"error": "origin_not_allowed"})
            return False
        return True

    def do_OPTIONS(self):
        if not self._request_allowed():
            return
        origin = self._origin()
        if not origin:
            return self._send_json(403, {"error": "extension_origin_required"})
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "300")
        self.send_header("Vary", "Origin")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if not self._request_allowed():
            return
        path = urlsplit(self.path).path
        if path == "/health":
            return self._send_json(200, {
                "status": "ready",
                "agent": AGENT_ID,
                "model": self.application.model_info["model"],
                "provider": self.application.model_info["provider"],
                "protocol": "MOCHI/1.0",
            })
        if path == "/status":
            return self._send_json(200, self.application.status())
        return self._send_json(404, {"error": "not_found"})

    def do_POST(self):
        if not self._request_allowed():
            return
        if urlsplit(self.path).path != "/chat":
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
        if not isinstance(body, dict) or not set(body).issubset({"prompt", "session_id"}) or "prompt" not in body:
            return self._send_json(400, {"error": "expected_prompt_and_optional_session_id"})
        try:
            result = self.application.chat(
                AGENT_ID, body["prompt"], session_id=body.get("session_id")
            )
        except (ValueError, PermissionError) as exc:
            return self._send_json(400, {"error": str(exc)})
        except Exception:
            # Do not disclose prompts, private state, model internals, or paths.
            return self._send_json(503, {"error": "local_generation_failed"})
        return self._send_json(200, result)

    def log_message(self, fmt, *args):
        # Prompts and responses are deliberately excluded from access logs.
        return


def main() -> int:
    application = build_application()
    MochiHandler.application = application
    MochiHandler.extension_id = os.environ.get("MOCHI_EXTENSION_ID", "").strip()
    port = int(os.environ.get("MOCHI_LOCAL_PORT", str(DEFAULT_PORT)))
    if not 1 <= port <= 65535:
        raise ValueError("MOCHI_LOCAL_PORT must be between 1 and 65535.")
    server = HTTPServer((HOST, port), MochiHandler)
    print(f"MOCHI application listening on http://{HOST}:{port}")
    print(f"Model provider: {application.model_info['provider']} ({application.model_info['model']})")
    print("Conversation continuity is memory-only; durable memories require explicit saving.")
    print("The model has text-generation capability only; no host tools are exposed.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping MOCHI.")
    finally:
        server.server_close()
        application.runtime.disconnect_agent(AGENT_ID)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

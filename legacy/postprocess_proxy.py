from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


APP_DIR = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "VoiceInputHotkey"
LOG_FILE = APP_DIR / "postprocess.log"
AUTH_FILE = Path.home() / ".codex" / "auth.json"
UPSTREAM_URL = "https://api.deepseek.com/chat/completions"
HOST = "127.0.0.1"
PORT = 11435


def log(message: str) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"{timestamp} {message}\n")


def api_key() -> str:
    data = json.loads(AUTH_FILE.read_text(encoding="utf-8"))
    key = data.get("OPENAI_API_KEY", "")
    if not key:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    return key


class Handler(BaseHTTPRequestHandler):
    server_version = "CodexDictationProxy/1.0"

    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path in ("/v1/models", "/models"):
            self.send_json(
                200,
                {
                    "object": "list",
                    "data": [{"id": "deepseek-chat", "object": "model"}],
                },
            )
            return
        if self.path == "/health":
            self.send_json(200, {"status": "ok"})
            return
        self.send_json(404, {"error": {"message": "Not found"}})

    def do_POST(self) -> None:
        if self.path not in ("/v1/chat/completions", "/chat/completions"):
            self.send_json(404, {"error": {"message": "Not found"}})
            return

        started = time.monotonic()
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            payload["model"] = "deepseek-chat"
            payload["stream"] = False

            request = urllib.request.Request(
                UPSTREAM_URL,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                method="POST",
                headers={
                    "Authorization": f"Bearer {api_key()}",
                    "Content-Type": "application/json",
                    "User-Agent": "CodexDictationProxy/1.0",
                },
            )
            with urllib.request.urlopen(request, timeout=60) as response:
                body = response.read()
                status = response.status
                content_type = response.headers.get("Content-Type", "application/json")

            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            elapsed = time.monotonic() - started
            log(f"postprocess ok status={status} elapsed={elapsed:.2f}s")
        except urllib.error.HTTPError as error:
            body = error.read()
            self.send_response(error.code)
            self.send_header("Content-Type", error.headers.get("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            log(f"postprocess upstream error status={error.code}")
        except Exception as error:
            log(f"postprocess failed: {type(error).__name__}")
            self.send_json(502, {"error": {"message": str(error)}})

    def log_message(self, format: str, *args: object) -> None:
        return


def run() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    log(f"service starting on {HOST}:{PORT}")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        log("service stopped")


if __name__ == "__main__":
    run()

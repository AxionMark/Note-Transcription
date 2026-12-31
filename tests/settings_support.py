"""工作台设置和翻译共用的本地测试环境。"""

import json
import tempfile
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from note_transcription import workbench
from tests.http_support import fetch, start_server, stop_server
from tests.provider_support import isolate_providers

HDRS = {"Content-Type": "application/json", "X-NT-Settings": "1"}


class SettingsCase(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory(prefix="nt-settings-")
        self.addCleanup(temp.cleanup)
        self.data_dir = Path(temp.name) / "data"
        self.cwd_dir = Path(temp.name) / "cwd"
        self.data_dir.mkdir()
        self.cwd_dir.mkdir()
        isolate_providers(self, self.cwd_dir)
        self.running = None
        self.addCleanup(self.stop)
        self.restart()

    def stop(self) -> None:
        if self.running:
            stop_server(*self.running)
            self.running = None

    def restart(self) -> None:
        self.stop()
        self.running = start_server(workbench.make_handler(self.data_dir))
        self.base = f"http://127.0.0.1:{self.running[0].server_port}"

    def env_path(self) -> Path:
        return self.data_dir / ".env"

    def get(self, path: str, lang: str = "zh") -> str:
        request = urllib.request.Request(self.base + path, headers={"Cookie": f"nt-lang={lang}"})
        status, _, body = fetch(request)
        self.assertEqual(status, 200, path)
        return body.decode("utf-8")

    def post_json(self, path: str, payload: dict, headers: dict | None = None) -> tuple[int, dict]:
        request = urllib.request.Request(
            self.base + path, data=json.dumps(payload).encode(),
            headers=HDRS if headers is None else headers,
        )
        status, _, body = fetch(request)
        if status >= 400:
            try:
                return status, json.loads(body)
            except ValueError:
                return status, {"message": body.decode("utf-8")}
        return status, json.loads(body)


class FakeAsrServer:
    def __init__(self) -> None:
        self.requests: list[dict] = []

        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                outer.requests.append({
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "content_type": self.headers.get("Content-Type"),
                    "body": body,
                })
                status, payload = 200, {"text": "连接测试回包 OK"}
                if self.path.startswith("/slow/"):
                    time.sleep(1.2)
                elif self.headers.get("Authorization") in {"Bearer wrong-key-xyz", "Bearer revoked-key"}:
                    status, payload = 401, {"error": {"message": "Invalid API key provided"}}
                elif self.path.startswith("/missing/"):
                    status, payload = 404, {"error": {"message": "model not found"}}
                try:
                    raw = json.dumps(payload).encode("utf-8")
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                except (BrokenPipeError, ConnectionAbortedError, OSError):
                    pass

            def log_message(self, *args):
                pass

        self.server, self.thread = start_server(Handler)
        self.port = self.server.server_address[1]

    def url(self, prefix: str = "/v1") -> str:
        return f"http://127.0.0.1:{self.port}{prefix}"

    def close(self) -> None:
        stop_server(self.server, self.thread)


class FakeLlmServer:
    def __init__(self) -> None:
        self.requests: list[dict] = []

        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                except ValueError:
                    parsed = {}
                outer.requests.append({
                    "path": self.path, "auth": self.headers.get("Authorization"),
                    "x_api_key": self.headers.get("x-api-key"),
                    "anthropic_version": self.headers.get("anthropic-version"),
                    "json": parsed, "raw": raw,
                })
                status, payload = 200, None
                model = str(parsed.get("model") or "")
                if self.path.startswith("/slow/"):
                    time.sleep(1.2)
                if self.path.startswith("/model400/"):
                    status = 400
                    payload = {"error": {"message": f"model {model} is not supported"}}
                elif model == "no-such-model" or self.path.startswith("/model404/"):
                    status = 404
                    payload = {"error": {"message": f"Model {model} does not exist"}}
                elif self.headers.get("Authorization") == "Bearer wrong-llm-key" or self.headers.get("x-api-key") == "wrong-llm-key":
                    status = 401
                    payload = {"error": {"message": "invalid credentials"}}
                elif self.path.endswith("/chat/completions"):
                    payload = {"choices": [{"message": {"content": "# OpenAI回包笔记\n\n- 要点 [seg:1]\n"}}]}
                elif self.path.endswith("/messages"):
                    payload = {"content": [{"type": "text", "text": "# Anthropic回包笔记\n\n- 要点 [seg:1]\n"}]}
                else:
                    status, payload = 404, {"error": {"message": "unknown endpoint"}}
                try:
                    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionAbortedError, OSError):
                    pass

            def log_message(self, *args):
                pass

        self.server, self.thread = start_server(Handler)
        self.port = self.server.server_address[1]

    def url(self, prefix: str = "/v1") -> str:
        return f"http://127.0.0.1:{self.port}{prefix}"

    def close(self) -> None:
        stop_server(self.server, self.thread)

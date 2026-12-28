"""nt note 的 Anthropic 接入验收：按 /messages 协议发请求、解析 content 块、出错不毁旧笔记。"""

from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from note_transcription.cli import main
from note_transcription.note import NOTE_FILE
from note_transcription.storage import open_project

TEST_KEY = "sk-ant-fake-local-test-key-9876543210"


class FakeAnthropic:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.reply = "- 选型先看团队熟悉度 [seg:1]"
        self.status = 200
        self.error = {"type": "error", "error": {"type": "invalid_request_error", "message": "模拟服务商故障"}}


FAKE = FakeAnthropic()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass

    def do_POST(self) -> None:  # noqa: N802 - 方法名由 BaseHTTPRequestHandler 规定
        body = self.rfile.read(int(self.headers["Content-Length"]))
        payload = json.loads(body.decode("utf-8"))
        FAKE.requests.append(
            {
                "path": self.path,
                "key": self.headers.get("x-api-key"),
                "version": self.headers.get("anthropic-version"),
                "auth": self.headers.get("Authorization"),
                "payload": payload,
            }
        )
        if FAKE.status != 200:
            self._respond(FAKE.status, FAKE.error)
            return
        self._respond(
            200,
            {
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": payload.get("model", ""),
                "content": [{"type": "text", "text": FAKE.reply}],
                "stop_reason": "end_turn",
            },
        )

    def _respond(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class AnthropicNoteTest(unittest.TestCase):
    def setUp(self) -> None:
        global FAKE
        FAKE = FakeAnthropic()
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-note-ant-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"

        self.video = self.tmp / "讲座.mp4"
        self.video.write_text("占位，note 不需要真的读视频内容", encoding="utf-8")
        self.project = open_project(self.video, self.tmp)
        self.project.write_json(
            "transcript.json",
            {
                "schema_version": 1,
                "segments": [
                    {"index": 1, "start": 0.0, "end": 25.0, "duration": 25.0, "text": "第一段讲选型"},
                    {"index": 2, "start": 25.0, "end": 48.0, "duration": 23.0, "text": "第二段讲部署"},
                ],
                "stats": {"total": 2},
            },
        )
        self.project.write_source(
            {"schema_version": 1, "id": self.project.root.name, "source": {"path": str(self.video)}}
        )

        environ = mock.patch.dict(
            "os.environ",
            {
                "NT_LLM_PROVIDER": "anthropic",
                "NT_LLM_BASE_URL": self.base_url,
                "NT_LLM_API_KEY": TEST_KEY,
            },
            clear=False,
        )
        environ.start()
        self.addCleanup(environ.stop)
        for name in ("NT_LLM_MODEL", "ANTHROPIC_API_KEY", "NT_ASR_API_KEY", "SILICONFLOW_API_KEY"):
            os.environ.pop(name, None)
        cwd_patch = mock.patch("note_transcription.config.Path.cwd", return_value=self.tmp / "空目录")
        cwd_patch.start()
        self.addCleanup(cwd_patch.stop)

    def cli(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([*args, str(self.video), "--data-dir", str(self.tmp)])
        return code, out.getvalue() + err.getvalue()

    def read_note(self) -> str:
        return (self.project.root / NOTE_FILE).read_text(encoding="utf-8")

    def test_note_uses_anthropic_messages_protocol(self):
        FAKE.reply = "- 选型看团队熟悉度 [seg:1]\n- 部署先容器化 [seg:2]"
        code, text = self.cli("note")
        self.assertEqual(code, 0, text)
        note = self.read_note()
        self.assertIn("[00:00](#seg-1)", note)
        self.assertIn("[00:25](#seg-2)", note)
        self.assertNotIn("[seg:", note)

        request = FAKE.requests[0]
        self.assertEqual(request["path"], "/v1/messages")
        self.assertEqual(request["key"], TEST_KEY)
        self.assertEqual(request["version"], "2023-06-01")
        self.assertIsNone(request["auth"], "Anthropic 用 x-api-key，不该同时发 Bearer 头")
        payload = request["payload"]
        self.assertEqual(payload["model"], "claude-sonnet-5-6")
        self.assertIn("视频转写", payload["system"])
        self.assertEqual([message["role"] for message in payload["messages"]], ["user"])
        self.assertIn("[seg:1] 00:00 第一段讲选型", payload["messages"][0]["content"])

    def test_dry_run_shows_messages_endpoint_without_network(self):
        code, text = self.cli("note", "--dry-run")
        self.assertEqual(code, 0, text)
        self.assertIn("claude-sonnet-5-6", text)
        self.assertIn("/v1/messages", text)
        self.assertIn("只出计划，没有联网", text)
        self.assertEqual(FAKE.requests, [])

    def test_service_error_keeps_existing_note_and_hides_key(self):
        (self.project.root / NOTE_FILE).write_text("旧笔记 [00:00](#seg-1)\n", encoding="utf-8")
        before = self.read_note()
        FAKE.status = 400
        code, text = self.cli("note", "--force")
        self.assertEqual(code, 2)
        self.assertIn("笔记生成失败", text)
        self.assertIn("模拟服务商故障", text)
        self.assertNotIn(TEST_KEY, text)
        self.assertEqual(self.read_note(), before)

    def test_unknown_provider_name_is_rejected(self):
        os.environ["NT_LLM_PROVIDER"] = "gemini"
        code, text = self.cli("note")
        self.assertEqual(code, 2)
        self.assertIn("NT_LLM_PROVIDER", text)
        self.assertIn("anthropic", text)
        self.assertEqual(FAKE.requests, [])


if __name__ == "__main__":
    unittest.main()

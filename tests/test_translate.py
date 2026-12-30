"""工单 #33：双语字幕翻译后端协议、确认前零发送、缺配置/缺条保护、译文不落盘。"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import urllib.error
import urllib.request
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from note_transcription import workbench
from note_transcription.storage import open_project, project_id
from unittest import mock
from tests.http_support import start_server, stop_server

CSRF = {"Content-Type": "application/json", "X-NT-Settings": "1"}
LLM_KEY = "sk-trans-test-key-abcdef7788"
S1 = "Source sentence alpha"
S2 = "Source sentence beta"
S3 = "Source sentence gamma"


class FakeLlm:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.next_reply: object = None
        self.status = 200

        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                except ValueError:
                    parsed = {}
                outer.requests.append({"path": self.path, "auth": self.headers.get("Authorization"), "x_api_key": self.headers.get("x-api-key"), "json": parsed})
                status = outer.status
                reply = outer.next_reply
                if reply is None:
                    # 默认按用户消息里的 [key] 编号原样造映射
                    keys = [line.split("]", 1)[0].lstrip("[") for line in str(parsed.get("messages", [{}])[-1].get("content", "")).splitlines() if line.startswith("[")]
                    reply = {k: f"TR::{k}" for k in keys}
                content = reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)
                if self.path.endswith("/messages"):
                    payload = {"content": [{"type": "text", "text": content}]}
                else:
                    payload = {"choices": [{"message": {"content": content}}]}
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionAbortedError, OSError):
                    pass

            def log_message(self, *args):
                pass

        self.server, self.thread = start_server(H)
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def close(self) -> None:
        stop_server(self.server, self.thread)


class TranslateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.data_dir = Path(tempfile.mkdtemp(prefix="nt33-data-"))
        self.cwd_dir = Path(tempfile.mkdtemp(prefix="nt33-cwd-"))
        self._old_env = os.environ.copy()
        self._cwd_patch = mock.patch('note_transcription.config.Path.cwd', return_value=self.cwd_dir)
        self._cwd_patch.start()
        for name in list(os.environ):
            if name.startswith(("NT_ASR", "NT_LLM")) or name in ("SILICONFLOW_API_KEY", "ANTHROPIC_API_KEY"):
                os.environ.pop(name, None)

        src = self.cwd_dir / "翻译验收视频.mp4"
        src.write_bytes(b"fake-video")
        self.pid = project_id(src.resolve())
        self.project = open_project(src, self.data_dir)
        now = "2026-12-30T15:00:00+08:00"
        self.project.write_source({
            "schema_version": 1, "id": self.pid, "created_at": now, "updated_at": now,
            "source": {"path": str(src.resolve()), "file_name": src.name, "size_bytes": src.stat().st_size},
            "media": {"duration_seconds": 30.0, "has_audio": True}, "artifacts": {"playback": {"file": "playback.mp4"}},
        })
        (self.project.root / "playback.mp4").write_bytes(b"fake-playback")
        self.project.write_text("note.md", "# 原笔记不可变 [00:00](#s1)\n")
        self.tr = {
            "schema_version": 2,
            "segments": [{
                "index": 1, "start": 0.0, "end": 15.0, "duration": 15.0, "text": f"{S1} {S2}",
                "sentences": [
                    {"id": 1, "seg": 1, "start": 0.0, "end": 4.0, "text": S1},
                    {"id": 2, "seg": 1, "start": 6.0, "end": 10.0, "text": S2},
                    {"id": 3, "seg": 1, "start": 11.0, "end": 14.0, "text": S3},
                ],
            }],
        }
        self.project.write_json("transcript.json", self.tr)
        self.llm = FakeLlm()
        self.set_openai_env()
        self.server, self.thread = start_server(workbench.make_handler(self.data_dir))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def set_openai_env(self, with_key: bool = True) -> None:
        lines = ["NT_LLM_PROVIDER=openai", f"NT_LLM_BASE_URL={self.llm.base_url}", "NT_LLM_MODEL=trans-model-33"]
        if with_key:
            lines.append(f"NT_LLM_API_KEY={LLM_KEY}")
        (self.data_dir / ".env").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def tearDown(self) -> None:
        stop_server(self.server, self.thread)
        self.llm.close()
        self._cwd_patch.stop()
        os.environ.clear()
        os.environ.update(self._old_env)
        shutil.rmtree(self.data_dir, ignore_errors=True)
        shutil.rmtree(self.cwd_dir, ignore_errors=True)

    def get_json(self, path: str) -> dict:
        with urllib.request.urlopen(self.base + path, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))

    def post_json(self, path: str, payload: dict, headers: dict | None = None) -> tuple[int, dict]:
        req = urllib.request.Request(self.base + path, data=json.dumps(payload).encode(), headers=headers if headers is not None else CSRF, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            exc.close()
            try:
                return exc.code, json.loads(raw)
            except ValueError:
                return exc.code, {'message': raw}

    def test_preview_local_only_and_no_key_leak_and_missing_config_zero_send(self):
        preview = self.get_json(f"/api/{self.pid}/translate-preview?target=en")
        self.assertTrue(preview["ok"])
        self.assertEqual(preview["unitCount"], 3)
        self.assertTrue(preview["bySentence"])
        self.assertEqual(preview["charCount"], len(S1) + len(S2) + len(S3))
        self.assertEqual(preview["targetLabel"], "英语")
        self.assertEqual(preview["model"], "trans-model-33")
        self.assertTrue(preview["hasKey"])
        self.assertEqual(preview["configError"], "")
        self.assertNotIn(LLM_KEY, json.dumps(preview))
        self.assertEqual(self.llm.requests, [], "仅请求预览信息不得调用 LLM")

        self.set_openai_env(with_key=False)
        preview_no_key = self.get_json(f"/api/{self.pid}/translate-preview?target=zh")
        self.assertFalse(preview_no_key["hasKey"])
        self.assertIn("API Key", preview_no_key["configError"])
        status, res = self.post_json(f"/api/{self.pid}/translate", {"targetLang": "zh"})
        self.assertEqual(status, 200)
        self.assertFalse(res["ok"])
        self.assertEqual(res["kind"], "config")
        self.assertEqual(self.llm.requests, [], "缺 key 配置时服务端绝不能发出任何外部请求")

        status, _ = self.post_json(f"/api/{self.pid}/translate", {"targetLang": "en"}, headers={"Content-Type": "application/json"})
        self.assertEqual(status, 403)
        self.assertEqual(self.llm.requests, [], "缺本地校验头的跨站请求不得触发翻译")

    def test_preview_and_send_recheck_the_current_text_at_the_limit(self):
        path = f"/api/{self.pid}/translate"
        target = {"targetLang": "en"}
        preview = path + "-preview?target=en"
        for size in (80_000, 80_001, 0):
            with self.subTest(size=size):
                segment = {"index": 1, "text": "  " + "字" * size}
                self.project.write_json("transcript.json", {"segments": [segment]})
                plan = self.get_json(preview)
                self.assertEqual(plan["charCount"], size)
                _, result = self.post_json(path, target)
                if size == 80_000:
                    self.assertEqual(plan["configError"], "")
                    self.assertTrue(result["ok"])
                    self.project.write_json("transcript.json", {"segments": []})
                    _, changed = self.post_json(path, target)
                    self.assertFalse(changed["ok"])
                else:
                    self.assertFalse(result["ok"])
                    self.assertIn("过长" if size else "没有可翻译", plan["configError"])
                    self.assertEqual(result["message"], plan["configError"])
                self.assertEqual(len(self.llm.requests), 1)

    def test_translate_maps_by_ids_keeps_time_local_and_writes_nothing_to_disk(self):
        before_tree = sorted(str(p.relative_to(self.data_dir)) for p in self.data_dir.rglob("*") if p.is_file())
        tr_before = (self.project.root / "transcript.json").read_bytes()
        note_before = (self.project.root / "note.md").read_bytes()
        self.llm.next_reply = {"s1": "Alpha 译文", "s2": "Beta 译文", "s3": "Gamma 译文", "s999": "多余编号忽略"}

        status, res = self.post_json(f"/api/{self.pid}/translate", {"targetLang": "zh"})
        self.assertEqual(status, 200)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["translations"], {"s1": "Alpha 译文", "s2": "Beta 译文", "s3": "Gamma 译文"})

        self.assertEqual(len(self.llm.requests), 1)
        sent = self.llm.requests[0]
        self.assertEqual(sent["auth"], f"Bearer {LLM_KEY}")
        msgs = sent["json"]["messages"]
        system_prompt = msgs[0]["content"]
        self.assertIn("简体中文", system_prompt)
        self.assertIn("不要输出 Markdown 代码块", system_prompt)
        self.assertIn("时间戳", system_prompt)
        self.assertIn("[s1]", msgs[-1]["content"])
        self.assertIn(S2, msgs[-1]["content"])
        self.assertNotIn("00:06", msgs[-1]["content"], "送给翻译模型的输入不混界面时间戳，只给编号与文本")

        after_tree = sorted(str(p.relative_to(self.data_dir)) for p in self.data_dir.rglob("*") if p.is_file())
        self.assertEqual(after_tree, before_tree, "翻译不得在数据目录或项目目录新增任何文件")
        self.assertEqual((self.project.root / "transcript.json").read_bytes(), tr_before)
        self.assertEqual((self.project.root / "note.md").read_bytes(), note_before)
        self.assertFalse((self.project.root / "note.orig.md").exists())
        for p in self.data_dir.rglob("*"):
            if p.is_file():
                self.assertNotIn("Alpha 译文", p.read_text(encoding="utf-8", errors="ignore"))
        export_text = urllib.request.urlopen(f"{self.base}/export/{self.pid}").read().decode("utf-8")
        self.assertEqual(export_text, (self.project.root / "note.md").read_text(encoding="utf-8"))

    def test_incomplete_and_bad_json_not_returned_as_partial_and_retry_succeeds(self):
        self.llm.next_reply = {"s1": "只有第一句", "s3": "缺第二句"}
        _, r1 = self.post_json(f"/api/{self.pid}/translate", {"targetLang": "en"})
        self.assertFalse(r1["ok"])
        self.assertEqual(r1["kind"], "incomplete")
        self.assertNotIn("translations", r1)
        self.assertIn("1", r1["message"])

        self.llm.next_reply = "这不是 JSON"
        _, r2 = self.post_json(f"/api/{self.pid}/translate", {"targetLang": "en"})
        self.assertFalse(r2["ok"])
        self.assertFalse(r2.get("translations"))

        self.llm.next_reply = "```json\n" + json.dumps({"s1": "one", "s2": "two", "s3": "three"}) + "\n```"
        _, r3 = self.post_json(f"/api/{self.pid}/translate", {"targetLang": "en"})
        self.assertTrue(r3["ok"], r3)
        self.assertEqual(r3["translations"]["s2"], "two")
        self.assertNotIn(LLM_KEY, json.dumps([r1, r2]))

    def test_llm_service_error_scrubs_key_and_anthropic_protocol_works(self):
        self.llm.status = 401
        self.llm.next_reply = {"error": {"message": f"bad key {LLM_KEY}"}}
        _, r1 = self.post_json(f"/api/{self.pid}/translate", {"targetLang": "en"})
        self.assertFalse(r1["ok"])
        self.assertEqual(r1["kind"], "service")
        self.assertNotIn(LLM_KEY, json.dumps(r1), "上游报错回显 key 时也必须脱敏")

        self.llm.status = 200
        # anthropic base_url 不带 /v1 结尾时 endpoint 直接接 /messages
        anth_base = self.llm.base_url[:-3]
        (self.data_dir / ".env").write_text(
            f"NT_LLM_PROVIDER=anthropic\nNT_LLM_BASE_URL={anth_base}\nNT_LLM_MODEL=claude-trans-33\nNT_LLM_API_KEY=anth-key-123456\n",
            encoding="utf-8",
        )
        self.llm.next_reply = {"s1": "英一", "s2": "英二", "s3": "英三"}
        _, r2 = self.post_json(f"/api/{self.pid}/translate", {"targetLang": "en"})
        self.assertTrue(r2["ok"], r2)
        sent = self.llm.requests[-1]
        self.assertTrue(sent["path"].endswith("/messages"))
        self.assertEqual(sent["x_api_key"], "anth-key-123456")
        self.assertIsNone(sent["auth"])

    def test_v1_chunk_translations_keyed_by_seg_and_page_controls_exist(self):
        v1_project = open_project(self.cwd_dir / "翻译验收视频.mp4", self.data_dir)
        v1_project.write_json("transcript.json", {
            "schema_version": 1,
            "segments": [
                {"index": 1, "start": 0.0, "end": 5.0, "duration": 5.0, "text": "片段一"},
                {"index": 3, "start": 6.0, "end": 12.0, "duration": 6.0, "text": "片段三"},
            ],
        })
        preview = self.get_json(f"/api/{self.pid}/translate-preview?target=en")
        self.assertFalse(preview["bySentence"])
        self.assertEqual(preview["unitCount"], 2)
        self.llm.next_reply = {"seg1": "Chunk one", "seg3": "Chunk three"}
        _, res = self.post_json(f"/api/{self.pid}/translate", {"targetLang": "en"})
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["translations"], {"seg1": "Chunk one", "seg3": "Chunk three"})

        with urllib.request.urlopen(self.base + f"/p/{self.pid}") as r:
            zh = r.read().decode("utf-8")
        for s in ('id="cc-bilingual"', 'id="cc-trans-lang"', 'id="cc-trans-retry"', 'id="trans-confirm-dialog"', 'id="trans-line-service"', 'id="trans-confirm-cancel"', 'id="trans-confirm-ok"', "临时保留规则"):
            self.assertIn(s, zh)
        req = urllib.request.Request(self.base + f"/p/{self.pid}", headers={"Cookie": "nt-lang=en"})
        with urllib.request.urlopen(req) as r:
            en = r.read().decode("utf-8")
        for s in ("Translated captions", "Caption language", "Retry translation", "Temporary retention", "Possible cost"):
            self.assertIn(s, en)

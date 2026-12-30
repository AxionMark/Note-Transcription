"""工单 #27：设置页独立配置与测试笔记生成服务（OpenAI 兼容 / Anthropic Messages）。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest import mock

from note_transcription import config, note, workbench
from note_transcription.storage import open_project, project_id
from tests.http_support import start_server, stop_server

ROOT = Path(__file__).resolve().parent.parent
HDRS = {"Content-Type": "application/json", "X-NT-Settings": "1"}
LLM_SECRET = "sk-llm-test-secret-abcdef88"
ASR_SECRET = "sk-asr-untouched-123456"
TRANSCRIPT_TEXT = "项目原话暗号XYZZY不应出现在测试请求里"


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


class LlmSettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.data_dir = Path(tempfile.mkdtemp(prefix="nt27-data-"))
        self.cwd_dir = Path(tempfile.mkdtemp(prefix="nt27-cwd-"))
        self._old_env = os.environ.copy()
        for name in list(os.environ):
            if name.startswith(("NT_ASR", "NT_LLM")) or name in ("SILICONFLOW_API_KEY", "ANTHROPIC_API_KEY"):
                os.environ.pop(name, None)
        self._cwd_patch = mock.patch("note_transcription.config.Path.cwd", return_value=self.cwd_dir)
        self._cwd_patch.start()

        src = self.cwd_dir / "llm设置测试视频.mp4"
        src.write_bytes(b"fake-video-bytes")
        self.pid = project_id(src.resolve())
        self.project = open_project(src, self.data_dir)
        now = "2026-12-30T13:00:00+08:00"
        self.project.write_source({
            "schema_version": 1, "id": self.pid, "created_at": now, "updated_at": now,
            "source": {"path": str(src.resolve()), "file_name": src.name, "size_bytes": src.stat().st_size},
            "media": {"duration_seconds": 20.0, "has_audio": True}, "artifacts": {},
        })
        self.project.write_text("note.md", "# 旧笔记\n")
        self.project.write_json("transcript.json", {
            "schema_version": 1,
            "segments": [
                {"index": 1, "start": 3.0, "end": 9.0, "duration": 6.0, "text": TRANSCRIPT_TEXT + " 第一段"},
                {"index": 2, "start": 10.0, "end": 15.0, "duration": 5.0, "text": "第二段内容"},
            ],
        })

        self.fake_llm = FakeLlmServer()
        self.server, self.thread = start_server(workbench.make_handler(self.data_dir))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        stop_server(self.server, self.thread)
        self.fake_llm.close()
        self._cwd_patch.stop()
        os.environ.clear()
        os.environ.update(self._old_env)
        shutil.rmtree(self.data_dir, ignore_errors=True)
        shutil.rmtree(self.cwd_dir, ignore_errors=True)

    def env_path(self) -> Path:
        return self.data_dir / ".env"

    def get(self, path: str, lang: str = "zh") -> str:
        req = urllib.request.Request(self.base + path, headers={"Cookie": f"nt-lang={lang}"})
        with urllib.request.urlopen(req, timeout=30) as reply:
            return reply.read().decode("utf-8")

    def post_json(self, path: str, payload: dict, headers: dict | None = None) -> tuple[int, dict]:
        req = urllib.request.Request(
            self.base + path, data=json.dumps(payload).encode("utf-8"),
            headers=headers if headers is not None else HDRS, method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as reply:
                return reply.status, json.loads(reply.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            exc.close()
            try:
                return exc.code, json.loads(raw)
            except ValueError:
                return exc.code, {"message": raw}

    def seed_env(self, text: str) -> None:
        self.env_path().write_text(text, encoding="utf-8")

    def asr_lines(self) -> dict[str, str]:
        out = {}
        if self.env_path().is_file():
            for line in self.env_path().read_text(encoding="utf-8").splitlines():
                if line.startswith("NT_ASR") and "=" in line:
                    k, v = line.split("=", 1)
                    out[k] = v
        return out

    def test_page_renders_both_cards_without_secret_echo_in_zh_and_en(self):
        self.seed_env(f"NT_LLM_API_KEY={LLM_SECRET}\nNT_ASR_API_KEY={ASR_SECRET}\n")
        for path in ("/", f"/p/{self.pid}"):
            zh = self.get(path, "zh")
            self.assertIn('id="llm-form"', zh)
            self.assertIn('id="asr-form"', zh)
            self.assertIn('value="openai"', zh)
            self.assertIn('value="anthropic"', zh)
            self.assertIn("笔记生成服务", zh)
            self.assertIn('id="llm-api-key" type="password" value=""', zh)
            self.assertNotIn(LLM_SECRET, zh)
            self.assertNotIn(ASR_SECRET, zh)
            en = self.get(path, "en")
            self.assertIn("Note generation service (LLM)", en)
            self.assertIn("Save note service settings", en)
            self.assertIn("Anthropic Messages (/messages)", en)
            self.assertNotIn("保存笔记服务设置", en)
            self.assertNotIn(LLM_SECRET, en)

    def test_save_roundtrip_preserves_asr_and_default_fallback_rules(self):
        self.seed_env(
            "# keep comment\nNT_ASR_API_KEY=" + ASR_SECRET + "\nNT_ASR_BASE_URL=http://asr.example/v1\nNT_ASR_MODEL=asr-m\nNT_ASR_WORD_TIMESTAMPS=0\n"
        )
        asr_before = self.asr_lines()
        url = self.fake_llm.url("/oai/v1")
        _, r1 = self.post_json("/api/settings/llm", {"api": "openai", "baseUrl": url, "model": "gpt-a", "apiKey": LLM_SECRET})
        self.assertTrue(r1["ok"], r1)
        self.assertNotIn(LLM_SECRET, json.dumps(r1))
        self.assertEqual(self.asr_lines(), asr_before)
        text = self.env_path().read_text(encoding="utf-8")
        self.assertIn("NT_LLM_PROVIDER=openai", text)
        self.assertIn(f"NT_LLM_BASE_URL={url}", text)
        self.assertIn("# keep comment", text)
        self.assertEqual(config.load_llm_provider(self.data_dir).model, "gpt-a")
        self.assertEqual(config.find_api_key(config.load_llm_provider(self.data_dir), self.data_dir)[0], LLM_SECRET)

        # 同协议同地址留空保存只改模型、不丢 key，也不产生重复行
        _, r2 = self.post_json("/api/settings/llm", {"api": "openai", "baseUrl": url, "model": "gpt-b", "apiKey": ""})
        self.assertTrue(r2["ok"], r2)
        text2 = self.env_path().read_text(encoding="utf-8")
        self.assertEqual(text2.count("NT_LLM_API_KEY="), 1)
        self.assertIn(f"NT_LLM_API_KEY={LLM_SECRET}", text2)
        self.assertEqual(self.asr_lines(), asr_before)

        # 默认回退：OpenAI 默认服务商未配 NT_LLM_API_KEY 时可复用 NT_ASR_API_KEY
        self.env_path().write_text(
            self.env_path().read_text(encoding="utf-8").replace(f"NT_LLM_API_KEY={LLM_SECRET}\n", ""),
            encoding="utf-8",
        )
        info_fb = config.llm_settings_info(self.data_dir)
        self.assertTrue(info_fb["hasKey"])
        self.assertIn("NT_ASR_API_KEY", info_fb["keySource"])
        self.assertEqual(config.find_api_key(config.load_llm_provider(self.data_dir), self.data_dir)[0], ASR_SECRET)

    def test_priority_env_and_cwd_override_and_invalid_provider_still_renders_page(self):
        self.post_json("/api/settings/llm", {
            "api": "openai", "baseUrl": self.fake_llm.url("/v1"), "model": "saved-m", "apiKey": LLM_SECRET,
        })
        (self.cwd_dir / ".env").write_text("NT_LLM_MODEL=cwd-llm-model\n", encoding="utf-8")
        info_cwd = config.llm_settings_info(self.data_dir)
        self.assertEqual(info_cwd["model"], "cwd-llm-model")
        self.assertTrue(info_cwd["overridden"])
        self.assertIn("当前目录", info_cwd["modelSource"])

        os.environ["NT_LLM_PROVIDER"] = "anthropic"
        os.environ["NT_LLM_MODEL"] = "env-claude-m"
        info_env = config.llm_settings_info(self.data_dir)
        self.assertEqual(info_env["api"], "anthropic")
        self.assertEqual(info_env["model"], "env-claude-m")
        self.assertTrue(info_env["overridden"])

        os.environ["NT_LLM_PROVIDER"] = "bad-protocol-value"
        page = self.get(f"/p/{self.pid}")
        self.assertIn('id="llm-form"', page)
        self.assertIn('id="llm-config-warning"', page)
        self.assertIn(LLM_SECRET, self.env_path().read_text(encoding="utf-8"))
        self.assertNotIn(LLM_SECRET, page)

    def test_protocol_or_url_change_blank_key_blocked_for_test_and_save(self):
        old_url = self.fake_llm.url("/old/v1")
        self.seed_env(f"NT_LLM_PROVIDER=openai\nNT_LLM_BASE_URL={old_url}\nNT_LLM_API_KEY={LLM_SECRET}\nNT_ASR_API_KEY={ASR_SECRET}\n")
        env_before = self.env_path().read_bytes()

        # 改地址留空测试：不发任何请求
        _, t1 = self.post_json("/api/settings/llm/test", {"api": "openai", "baseUrl": self.fake_llm.url("/new/v1"), "model": "m", "apiKey": ""})
        self.assertFalse(t1["ok"])
        self.assertEqual(t1["kind"], "config")

        # 地址不变但改协议为 anthropic 留空测试：也不代用旧 key（Anthropic 协议发的是 x-api-key）
        _, t2 = self.post_json("/api/settings/llm/test", {"api": "anthropic", "baseUrl": old_url, "model": "m", "apiKey": ""})
        self.assertFalse(t2["ok"])
        self.assertEqual(self.fake_llm.requests, [], "协议或地址变更且未填新凭据时不得向该服务发出任何请求")

        # 保存同样拦截且旧 .env 不变
        _, s1 = self.post_json("/api/settings/llm", {"api": "openai", "baseUrl": self.fake_llm.url("/new/v1"), "model": "m", "apiKey": ""})
        self.assertFalse(s1["ok"])
        self.assertIn("协议或接口地址已变更", s1["message"])
        _, s2 = self.post_json("/api/settings/llm", {"api": "anthropic", "baseUrl": old_url, "model": "m", "apiKey": ""})
        self.assertFalse(s2["ok"])
        self.assertEqual(self.env_path().read_bytes(), env_before)

        # 填了新 key 改协议保存 → 成功且 NT_ASR 不受影响
        _, s3 = self.post_json("/api/settings/llm", {
            "api": "anthropic", "baseUrl": self.fake_llm.url("/anth/v1"), "model": "claude-new", "apiKey": "new-anth-key-42",
        })
        self.assertTrue(s3["ok"], s3)
        text = self.env_path().read_text(encoding="utf-8")
        self.assertIn("NT_LLM_PROVIDER=anthropic", text)
        self.assertIn("NT_LLM_API_KEY=new-anth-key-42", text)
        self.assertIn(f"NT_ASR_API_KEY={ASR_SECRET}", text)

    def test_test_and_save_agree_on_protocol_and_reject_invalid_targets(self):
        url = self.fake_llm.url("/v1")
        self.seed_env(f"NT_LLM_PROVIDER=anthropic\nNT_LLM_BASE_URL={url}\nNT_LLM_API_KEY={LLM_SECRET}\n")
        old_env = self.env_path().read_bytes()
        path = "/api/settings/llm"
        form = {"api": " anthropic ", "baseUrl": url + "/", "model": " m ", "apiKey": ""}
        for change in ({"api": "unknown"}, {"baseUrl": "http://["}, {"model": "m\nextra"}):
            for suffix in ("", "/test"):
                with self.subTest(change=change, suffix=suffix):
                    _, result = self.post_json(path + suffix, {**form, **change, "apiKey": "typed-test-key"})
                    self.assertFalse(result["ok"])
                    self.assertEqual(result["kind"], "config")
        self.assertEqual(self.fake_llm.requests, [])
        _, tested = self.post_json(path + "/test", form)
        self.assertTrue(tested["ok"], tested)
        self.assertEqual(self.fake_llm.requests[-1]["path"], "/v1/messages")
        self.assertEqual(self.env_path().read_bytes(), old_env)
        _, saved = self.post_json(path, form)
        self.assertTrue(saved["ok"], saved)
        self.assertEqual(saved["config"]["api"], "anthropic")
        self.assertEqual(saved["config"]["model"], "m")
        self.assertIn(f"NT_LLM_API_KEY={LLM_SECRET}", self.env_path().read_text(encoding="utf-8"))

    def test_protocol_requests_for_test_are_minimal_and_do_not_touch_env(self):
        self.seed_env(f"NT_ASR_API_KEY={ASR_SECRET}\n")
        env_before = self.env_path().read_bytes()

        _, r1 = self.post_json("/api/settings/llm/test", {
            "api": "openai", "baseUrl": self.fake_llm.url("/openai/v1"), "model": "gpt-mini", "apiKey": "typed-oai-key-1",
        })
        self.assertTrue(r1["ok"], r1)
        self.assertIn("未保存", r1["message"])
        sent1 = self.fake_llm.requests[-1]
        self.assertEqual(sent1["path"], "/openai/v1/chat/completions")
        self.assertEqual(sent1["auth"], "Bearer typed-oai-key-1")
        self.assertEqual(sent1["json"]["max_tokens"], 16)
        self.assertEqual(sent1["json"]["messages"], [{"role": "user", "content": "Reply with OK only."}])
        self.assertNotIn(TRANSCRIPT_TEXT.encode("utf-8"), sent1["raw"], "测试请求绝不能携带项目转写原文")
        self.assertEqual(self.env_path().read_bytes(), env_before)

        self.fake_llm.requests.clear()
        _, r2 = self.post_json("/api/settings/llm/test", {
            "api": "anthropic", "baseUrl": self.fake_llm.url("/anth/v1"), "model": "claude-mini", "apiKey": "typed-anth-key-2",
        })
        self.assertTrue(r2["ok"], r2)
        sent2 = self.fake_llm.requests[-1]
        self.assertEqual(sent2["path"], "/anth/v1/messages")
        self.assertEqual(sent2["x_api_key"], "typed-anth-key-2")
        self.assertEqual(sent2["anthropic_version"], "2023-06-01")
        self.assertIsNone(sent2["auth"], "Anthropic 协议必须走 x-api-key 而非 Bearer 头")
        self.assertEqual(sent2["json"]["max_tokens"], 16)
        self.assertEqual(sent2["json"]["model"], "claude-mini")
        self.assertTrue(all(m["role"] in ("user", "assistant") for m in sent2["json"]["messages"]))
        self.assertNotIn(TRANSCRIPT_TEXT.encode("utf-8"), sent2["raw"])
        self.assertEqual(self.env_path().read_bytes(), env_before)

        # 协议与地址均未变且留空：代用本地已存 LLM key（含回退）测试
        _, r3 = self.post_json("/api/settings/llm", {
            "api": "openai", "baseUrl": self.fake_llm.url("/openai/v1"), "model": "gpt-mini", "apiKey": LLM_SECRET,
        })
        self.assertTrue(r3["ok"])
        self.fake_llm.requests.clear()
        _, r4 = self.post_json("/api/settings/llm/test", {
            "api": "openai", "baseUrl": self.fake_llm.url("/openai/v1"), "model": "gpt-mini", "apiKey": "",
        })
        self.assertTrue(r4["ok"], r4)
        self.assertEqual(self.fake_llm.requests[0]["auth"], f"Bearer {LLM_SECRET}")

    def test_model_unavailable_auth_timeout_and_atomic_save_failure_feedback(self):
        _, model404 = self.post_json("/api/settings/llm/test", {
            "api": "openai", "baseUrl": self.fake_llm.url("/v1"), "model": "no-such-model", "apiKey": LLM_SECRET,
        })
        self.assertFalse(model404["ok"])
        self.assertEqual(model404["kind"], "model")
        self.assertIn("模型不可用", model404["message"])
        self.assertNotIn(LLM_SECRET, json.dumps(model404))

        _, model400 = self.post_json("/api/settings/llm/test", {
            "api": "openai", "baseUrl": self.fake_llm.url("/model400/v1"), "model": "some-model", "apiKey": LLM_SECRET,
        })
        self.assertEqual(model400["kind"], "model")

        _, auth = self.post_json("/api/settings/llm/test", {
            "api": "anthropic", "baseUrl": self.fake_llm.url("/v1"), "model": "claude-x", "apiKey": "wrong-llm-key",
        })
        self.assertEqual(auth["kind"], "auth")
        self.assertIn("鉴权失败", auth["message"])
        self.assertNotIn("wrong-llm-key", json.dumps(auth))

        with mock.patch.object(workbench, "LLM_TEST_TIMEOUT", 0.4):
            _, slow = self.post_json("/api/settings/llm/test", {
                "api": "openai", "baseUrl": self.fake_llm.url("/slow/v1"), "model": "m", "apiKey": LLM_SECRET,
            })
        self.assertEqual(slow["kind"], "timeout", slow)
        self.assertIn("超时", slow["message"])

        # 英文反馈
        req = urllib.request.Request(
            self.base + "/api/settings/llm/test",
            data=json.dumps({"api": "openai", "baseUrl": self.fake_llm.url("/v1"), "model": "no-such-model", "apiKey": LLM_SECRET}).encode(),
            headers={**HDRS, "Cookie": "nt-lang=en"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as reply:
            en_m = json.loads(reply.read().decode())
        self.assertEqual(en_m["kind"], "model")
        self.assertIn("Model unavailable", en_m["message"])

        # 写盘失败保留旧 .env 与无临时文件残留
        self.seed_env("NT_LLM_MODEL=old-m\nNT_ASR_API_KEY=asr-old\n")
        before = self.env_path().read_bytes()
        with mock.patch("note_transcription.config.os.replace", side_effect=OSError("disk full")):
            _, fail = self.post_json("/api/settings/llm", {
                "api": "openai", "baseUrl": self.fake_llm.url("/v1"), "model": "new-m", "apiKey": LLM_SECRET,
            })
        self.assertFalse(fail["ok"])
        self.assertEqual(fail["kind"], "io")
        self.assertEqual(self.env_path().read_bytes(), before)
        self.assertEqual(list(self.data_dir.glob(".env.*.tmp")), [])

    def test_llm_endpoints_require_local_header(self):
        for path in ("/api/settings/llm", "/api/settings/llm/test"):
            status, _ = self.post_json(
                path, {"api": "openai", "baseUrl": self.fake_llm.url(), "model": "m", "apiKey": LLM_SECRET},
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(status, 403)
            self.assertFalse(self.env_path().exists())

    def test_restart_real_note_generation_uses_saved_protocol_and_model_and_keeps_asr(self):
        self.seed_env(f"NT_ASR_API_KEY={ASR_SECRET}\nNT_ASR_BASE_URL=http://asr-keep.example/v1\nNT_ASR_MODEL=asr-keep-model\n")
        asr_provider_before = config.load_provider(self.data_dir)
        asr_lines_before = self.asr_lines()

        cases = [
            ("anthropic", self.fake_llm.url("/anth-real/v1"), "claude-real-gen", "restart-anth-key-321", "x-api-key"),
            ("openai", self.fake_llm.url("/oai-real/v1"), "gpt-real-gen", "restart-oai-key-654", "bearer"),
        ]
        script = (
            "import json, os\n"
            "from pathlib import Path\n"
            "from note_transcription import config, note\n"
            "from note_transcription.storage import open_project\n"
            "d = Path(os.environ['NT_DATA_DIR'])\n"
            "vid = Path(os.environ['TEST_VIDEO'])\n"
            "proj = open_project(vid, d)\n"
            "p = config.load_llm_provider(d)\n"
            "k, _ = config.find_api_key(p, d)\n"
            "n = note.generate(proj, p, k, lang='zh')\n"
            "print(json.dumps({'api': p.api, 'model': p.model, 'md': n.markdown, 'cit': n.citations}))\n"
        )
        clean_env = {k: v for k, v in self._old_env.items() if not k.startswith(("NT_ASR", "NT_LLM")) and k not in ("SILICONFLOW_API_KEY", "ANTHROPIC_API_KEY")}
        clean_env.update({
            "NT_DATA_DIR": str(self.data_dir), "PYTHONPATH": str(ROOT),
            "TEST_VIDEO": str(self.cwd_dir / "llm设置测试视频.mp4"),
        })

        for api, url, model, key, header_kind in cases:
            with self.subTest(api=api):
                _, saved = self.post_json("/api/settings/llm", {"api": api, "baseUrl": url, "model": model, "apiKey": key})
                self.assertTrue(saved["ok"], saved)
                # 重启工作台 HTTP 服务
                stop_server(self.server, self.thread)
                self.server, self.thread = start_server(workbench.make_handler(self.data_dir))
                self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
                page = self.get(f"/p/{self.pid}")
                self.assertIn(model, page)
                self.assertNotIn(key, page)
                self.assertEqual(self.asr_lines(), asr_lines_before)

                self.fake_llm.requests.clear()
                r = subprocess.run([sys.executable, "-c", script], cwd=str(self.cwd_dir), env=clean_env, capture_output=True, text=True, timeout=30)
                self.assertEqual(r.returncode, 0, r.stderr)
                out = json.loads(r.stdout.strip().splitlines()[-1])
                self.assertEqual(out["api"], api)
                self.assertEqual(out["model"], model)
                self.assertIn("[00:03](#seg-1)", out["md"])
                self.assertGreaterEqual(out["cit"], 1)

                self.assertEqual(len(self.fake_llm.requests), 1)
                req = self.fake_llm.requests[0]
                if header_kind == "x-api-key":
                    self.assertTrue(req["path"].endswith("/anth-real/v1/messages"))
                    self.assertEqual(req["x_api_key"], key)
                    self.assertIsNone(req["auth"])
                    self.assertEqual(req["json"]["max_tokens"], 4096)
                    self.assertIn("system", req["json"])
                else:
                    self.assertTrue(req["path"].endswith("/oai-real/v1/chat/completions"))
                    self.assertEqual(req["auth"], f"Bearer {key}")
                    self.assertEqual(req["json"]["max_tokens"], 4096)
                self.assertEqual(req["json"]["model"], model)
                self.assertIn(TRANSCRIPT_TEXT, json.dumps(req["json"], ensure_ascii=False), "真实笔记生成应使用已有转写内容")
                self.assertEqual(config.load_provider(self.data_dir).base_url, asr_provider_before.base_url)

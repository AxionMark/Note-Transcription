"""工单 #26：设置页配置/测试转写服务、密钥边界、优先级与重启生效。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from note_transcription import asr, config, workbench
from note_transcription.storage import open_project, project_id
from tests.http_support import start_server, stop_server

ROOT = Path(__file__).resolve().parent.parent
HDRS = {"Content-Type": "application/json", "X-NT-Settings": "1"}
SAVED_SECRET = "sk-asr-secret-roundtrip-abcdef99"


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

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def url(self, prefix: str = "/v1") -> str:
        return f"http://127.0.0.1:{self.port}{prefix}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


class SettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.data_dir = Path(tempfile.mkdtemp(prefix="nt26-data-"))
        self.cwd_dir = Path(tempfile.mkdtemp(prefix="nt26-cwd-"))
        self._old_env = os.environ.copy()
        for name in list(os.environ):
            if name.startswith(("NT_ASR", "NT_LLM")) or name == "SILICONFLOW_API_KEY":
                os.environ.pop(name, None)
        self._cwd_patch = mock.patch("note_transcription.config.Path.cwd", return_value=self.cwd_dir)
        self._cwd_patch.start()

        src = self.cwd_dir / "原视频不可改名.mp4"
        src.write_bytes(b"fake-video-container-bytes")
        self.pid = project_id(src.resolve())
        project = open_project(src, self.data_dir)
        now = "2026-12-30T12:00:00+08:00"
        project.write_source({
            "schema_version": 1, "id": self.pid, "created_at": now, "updated_at": now,
            "source": {"path": str(src.resolve()), "file_name": src.name, "size_bytes": src.stat().st_size},
            "media": {"duration_seconds": 10.0, "has_audio": False}, "artifacts": {},
        })
        project.write_text("note.md", "# 笔记标题\n\n- 要点 [00:03](#seg-1)\n")
        self.project = project
        self.fake_asr = FakeAsrServer()

        self.server, self.thread = start_server(workbench.make_handler(self.data_dir))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        stop_server(self.server, self.thread)
        self.fake_asr.close()
        self._cwd_patch.stop()
        os.environ.clear()
        os.environ.update(self._old_env)
        import shutil
        shutil.rmtree(self.data_dir, ignore_errors=True)
        shutil.rmtree(self.cwd_dir, ignore_errors=True)

    def get(self, path: str, lang: str = "zh") -> str:
        req = urllib.request.Request(self.base + path, headers={"Cookie": f"nt-lang={lang}"})
        with urllib.request.urlopen(req, timeout=30) as reply:
            return reply.read().decode("utf-8")

    def post_json(self, path: str, payload: dict, headers: dict | None = None) -> tuple[int, dict]:
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers if headers is not None else HDRS,
            method="POST",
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

    def env_path(self) -> Path:
        return self.data_dir / ".env"

    def test_pages_offer_settings_entry_and_panel_without_key_echo(self):
        self.env_path().write_text(f"NT_ASR_API_KEY={SAVED_SECRET}\n", encoding="utf-8")
        for path in ("/", f"/p/{self.pid}"):
            page = self.get(path, "zh")
            self.assertIn('id="open-settings"', page)
            self.assertIn('id="settings-view"', page)
            self.assertNotIn('<span class="disabled">设置</span>', page)
            self.assertIn("转写服务", page)
            self.assertNotIn(SAVED_SECRET, page)
            self.assertIn('id="asr-api-key" type="password" value=""', page)

            en = self.get(path, "en")
            self.assertIn("Transcription service", en)
            self.assertIn("Save transcription settings", en)
            self.assertIn("Test connection", en)
            self.assertNotIn("保存转写设置", en)
            self.assertNotIn(SAVED_SECRET, en)

    def test_save_roundtrip_preserves_llm_and_unrelated_keys_and_keeps_key_on_blank(self):
        self.env_path().write_text(
            "# user comment\nNT_LLM_PROVIDER=openai\nNT_LLM_BASE_URL=https://llm.example/v1\nNT_LLM_MODEL=gpt-6.1-sol\n"
            f"NT_LLM_API_KEY=llm-independent-key\nNT_ASR_API_KEY=old-asr-key-1111\nNT_ASR_WORD_TIMESTAMPS=0\n",
            encoding="utf-8",
        )
        before_llm = config.load_llm_provider(self.data_dir)
        base_url = self.fake_asr.url("/v1")
        status, body = self.post_json("/api/settings/asr", {
            "baseUrl": base_url, "model": "custom-asr-v2", "apiKey": SAVED_SECRET,
        })
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"], body)
        self.assertNotIn(SAVED_SECRET, json.dumps(body))
        text = self.env_path().read_text(encoding="utf-8")
        self.assertIn(f"NT_ASR_API_KEY={SAVED_SECRET}", text)
        self.assertIn(f"NT_ASR_BASE_URL={base_url}", text)
        self.assertIn("NT_ASR_MODEL=custom-asr-v2", text)
        self.assertIn("NT_LLM_API_KEY=llm-independent-key", text)
        self.assertIn("NT_LLM_BASE_URL=https://llm.example/v1", text)
        self.assertIn("# user comment", text)
        self.assertEqual(config.load_llm_provider(self.data_dir), before_llm)
        provider = config.load_provider(self.data_dir)
        self.assertEqual(provider.base_url, base_url)
        self.assertEqual(provider.model, "custom-asr-v2")
        self.assertEqual(provider.label, "自定义服务")
        self.assertEqual(config.find_api_key(provider, self.data_dir)[0], SAVED_SECRET)

        # 同地址留空保存：模型更新，密钥保留
        status, body2 = self.post_json("/api/settings/asr", {
            "baseUrl": base_url, "model": "custom-asr-v3", "apiKey": "",
        })
        self.assertTrue(body2["ok"], body2)
        self.assertIn(f"NT_ASR_API_KEY={SAVED_SECRET}", self.env_path().read_text(encoding="utf-8"))
        self.assertEqual(config.load_provider(self.data_dir).model, "custom-asr-v3")

        # 回到默认服务商预设
        status, body3 = self.post_json("/api/settings/asr", {
            "baseUrl": config.DEFAULT_PROVIDER.base_url, "model": config.DEFAULT_PROVIDER.model, "apiKey": SAVED_SECRET,
        })
        self.assertTrue(body3["ok"])
        default_p = config.load_provider(self.data_dir)
        self.assertEqual(default_p.base_url, config.DEFAULT_PROVIDER.base_url)
        self.assertEqual(default_p.label, "硅基流动")

    def test_changed_base_url_with_blank_key_rejected_and_failed_write_leaves_old_env(self):
        old_env_text = f"NT_ASR_API_KEY={SAVED_SECRET}\nNT_ASR_BASE_URL=http://old.example/v1\n"
        self.env_path().write_text(old_env_text, encoding="utf-8")
        status, body = self.post_json("/api/settings/asr", {
            "baseUrl": self.fake_asr.url("/v2"), "model": "custom-asr-v2", "apiKey": "",
        })
        self.assertFalse(body["ok"])
        self.assertEqual(body["kind"], "config")
        self.assertIn("不会", body["message"])
        self.assertEqual(self.env_path().read_text(encoding="utf-8"), old_env_text)

        with mock.patch("note_transcription.config.os.replace", side_effect=OSError("模拟磁盘满写入失败")):
            status, failed = self.post_json("/api/settings/asr", {
                "baseUrl": self.fake_asr.url("/v1"), "model": "m-new", "apiKey": SAVED_SECRET,
            })
        self.assertFalse(failed["ok"])
        self.assertEqual(failed["kind"], "io")
        self.assertIn("旧配置未被改动", failed["message"])
        self.assertNotIn(SAVED_SECRET, json.dumps(failed))
        self.assertEqual(self.env_path().read_text(encoding="utf-8"), old_env_text)
        self.assertEqual(list(self.data_dir.glob(".env.*.tmp")), [], "失败写盘后不应留下临时文件")

    def test_env_and_cwd_env_take_precedence_and_are_reported_as_sources(self):
        base_url = self.fake_asr.url("/v1")
        _, saved = self.post_json("/api/settings/asr", {
            "baseUrl": base_url, "model": "saved-model", "apiKey": SAVED_SECRET,
        })
        self.assertTrue(saved["ok"])
        self.assertFalse(saved["config"]["overridden"])
        self.assertIn("数据目录", saved["config"]["baseSource"])

        # cwd/.env 优先级高于数据目录 .env
        (self.cwd_dir / ".env").write_text("NT_ASR_MODEL=cwd-model\n", encoding="utf-8")
        info_cwd = config.asr_settings_info(self.data_dir)
        self.assertEqual(info_cwd["model"], "cwd-model")
        self.assertTrue(info_cwd["overridden"])
        self.assertIn("当前目录", info_cwd["modelSource"])

        # 环境变量优先级最高
        os.environ["NT_ASR_BASE_URL"] = "http://env.example/v1"
        os.environ["NT_ASR_MODEL"] = "env-model"
        info_env = config.asr_settings_info(self.data_dir)
        self.assertEqual(info_env["baseUrl"], "http://env.example/v1")
        self.assertEqual(info_env["model"], "env-model")
        self.assertEqual(info_env["baseSource"], "环境变量 NT_ASR_BASE_URL")
        self.assertTrue(info_env["overridden"])

    def test_test_endpoint_protocol_success_no_autosave_and_never_sends_old_key_to_new_url(self):
        tone_bytes = asr.test_tone_audio()[0]
        base_url = self.fake_asr.url("/v1")
        # 先保存一份配置供「地址不变留空复用服务端密钥」测试
        self.assertTrue(self.post_json("/api/settings/asr", {
            "baseUrl": base_url, "model": "saved-model", "apiKey": SAVED_SECRET,
        })[1]["ok"])
        env_before = self.env_path().read_bytes()
        self.fake_asr.requests.clear()

        # 1) 地址不变、密钥框留空：服务端用本地已存密钥测试，.env 不被改写（测试不自动保存）
        status, r1 = self.post_json("/api/settings/asr/test", {
            "baseUrl": base_url, "model": "form-typed-model", "apiKey": "",
        })
        self.assertEqual(status, 200)
        self.assertTrue(r1["ok"], r1)
        self.assertEqual(r1["kind"], "success")
        self.assertIn("未保存", r1["message"])
        self.assertEqual(self.env_path().read_bytes(), env_before)
        self.assertEqual(len(self.fake_asr.requests), 1)
        sent = self.fake_asr.requests[0]
        self.assertEqual(sent["path"], "/v1/audio/transcriptions")
        self.assertEqual(sent["auth"], f"Bearer {SAVED_SECRET}")
        self.assertIn(b'filename="asr-test-tone.wav"', sent["body"])
        self.assertIn(tone_bytes, sent["body"], "发送的音频体必须就是本地合成的测试音")
        self.assertIn(b"form-typed-model", sent["body"])
        self.assertNotIn((self.project.root / "note.md").read_text(encoding="utf-8").encode("utf-8"), sent["body"])

        # 2) 用户填了新密钥测新地址：按表单值发新密钥（测试用表单值，不写盘）
        self.fake_asr.requests.clear()
        _, r2 = self.post_json("/api/settings/asr/test", {
            "baseUrl": self.fake_asr.url("/other/v1"), "model": "new-model", "apiKey": "brand-new-key-222",
        })
        self.assertTrue(r2["ok"], r2)
        self.assertEqual(self.fake_asr.requests[0]["auth"], "Bearer brand-new-key-222")
        self.assertEqual(self.env_path().read_bytes(), env_before, "测试连接绝不能保存配置")

        # 3) 换了新地址却留空密钥：直接返回配置提示，绝不把旧密钥发往新地址
        self.fake_asr.requests.clear()
        _, r3 = self.post_json("/api/settings/asr/test", {
            "baseUrl": self.fake_asr.url("/brand-new-host"), "model": "new-model", "apiKey": "",
        })
        self.assertFalse(r3["ok"])
        self.assertEqual(r3["kind"], "config")
        self.assertEqual(self.fake_asr.requests, [], "地址变更且未填新密钥时一个请求都不能发往新地址")
        self.assertEqual(self.env_path().read_bytes(), env_before)

    def test_test_endpoint_auth_http_config_and_timeout_feedback_and_no_secret_leak(self):
        base = self.fake_asr.url("/v1")
        _, auth = self.post_json("/api/settings/asr/test", {
            "baseUrl": base, "model": "m1", "apiKey": "wrong-key-xyz",
        })
        self.assertFalse(auth["ok"])
        self.assertEqual(auth["kind"], "auth")
        self.assertIn("鉴权失败", auth["message"])
        self.assertNotIn("wrong-key-xyz", json.dumps(auth))

        _, http_err = self.post_json("/api/settings/asr/test", {
            "baseUrl": self.fake_asr.url("/missing/v1"), "model": "m1", "apiKey": SAVED_SECRET,
        })
        self.assertFalse(http_err["ok"])
        self.assertEqual(http_err["kind"], "http")
        self.assertIn("404", http_err["message"])

        _, cfg_err = self.post_json("/api/settings/asr/test", {
            "baseUrl": "ftp://not-http.example/v1", "model": "m1", "apiKey": SAVED_SECRET,
        })
        self.assertFalse(cfg_err["ok"])
        self.assertEqual(cfg_err["kind"], "config")

        _, net_err = self.post_json("/api/settings/asr/test", {
            "baseUrl": "http://127.0.0.1:9/unreachable", "model": "m1", "apiKey": SAVED_SECRET,
        })
        self.assertFalse(net_err["ok"])
        self.assertIn(net_err["kind"], {"network", "timeout"})

        with mock.patch.object(workbench, "ASR_TEST_TIMEOUT", 0.4):
            _, slow = self.post_json("/api/settings/asr/test", {
                "baseUrl": self.fake_asr.url("/slow/v1"), "model": "m1", "apiKey": SAVED_SECRET,
            })
        self.assertFalse(slow["ok"])
        self.assertEqual(slow["kind"], "timeout", slow)
        self.assertIn("超时", slow["message"])
        self.assertNotIn(SAVED_SECRET, json.dumps(slow))

        # 英文反馈同样分类正确且无密钥
        req = urllib.request.Request(
            self.base + "/api/settings/asr/test",
            data=json.dumps({"baseUrl": base, "model": "m1", "apiKey": "wrong-key-xyz"}).encode(),
            headers={**HDRS, "Cookie": "nt-lang=en"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as reply:
            en_auth = json.loads(reply.read().decode())
        self.assertEqual(en_auth["kind"], "auth")
        self.assertIn("Authentication failed", en_auth["message"])

    def test_settings_posts_require_local_header(self):
        for path in ("/api/settings/asr", "/api/settings/asr/test"):
            status, body = self.post_json(
                path, {"baseUrl": self.fake_asr.url(), "model": "m", "apiKey": SAVED_SECRET},
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(status, 403)
            self.assertFalse(self.env_path().exists())

    def test_restart_in_fresh_process_uses_saved_asr_config_and_keeps_llm_independent(self):
        llm_before = config.load_llm_provider(self.data_dir)
        base_url = self.fake_asr.url("/restart/v1")
        self.assertTrue(self.post_json("/api/settings/asr", {
            "baseUrl": base_url, "model": "restart-model", "apiKey": SAVED_SECRET,
        })[1]["ok"])

        # 重启工作台 HTTP 服务：新实例读到同一份配置
        stop_server(self.server, self.thread)
        self.server, self.thread = start_server(workbench.make_handler(self.data_dir))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        page = self.get(f"/p/{self.pid}")
        self.assertIn(base_url, page)
        self.assertNotIn(SAVED_SECRET, page)

        # 再起一个全新 Python 进程（模拟应用重启）走真实 load_provider + find_api_key + asr.transcribe
        self.fake_asr.requests.clear()
        script = (
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "from note_transcription import asr, config\n"
            "d = Path(os.environ['NT_DATA_DIR'])\n"
            "p = config.load_provider(d)\n"
            "k, _ = config.find_api_key(p, d)\n"
            "audio, fn, ct = asr.test_tone_audio()\n"
            "text = asr.transcribe(p, k, audio, fn, ct, attempts=1)\n"
            "print(json.dumps({'base': p.base_url, 'model': p.model, 'text': text, 'llm': config.load_llm_provider(d).model}))\n"
        )
        clean_env = {k: v for k, v in self._old_env.items() if not k.startswith(("NT_ASR", "NT_LLM")) and k != "SILICONFLOW_API_KEY"}
        clean_env.update({
            "NT_DATA_DIR": str(self.data_dir),
            "PYTHONPATH": str(ROOT),
        })
        r = subprocess.run(
            [sys.executable, "-c", script], cwd=str(self.cwd_dir), env=clean_env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["base"], base_url)
        self.assertEqual(out["model"], "restart-model")
        self.assertEqual(out["text"], "连接测试回包 OK")
        self.assertEqual(out["llm"], llm_before.model)
        self.assertEqual(self.fake_asr.requests[-1]["auth"], f"Bearer {SAVED_SECRET}")
        self.assertEqual(self.fake_asr.requests[-1]["path"], "/restart/v1/audio/transcriptions")

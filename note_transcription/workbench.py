"""本地工作台：标准库 HTTP 服务，把已经生成的产物摆进浏览器。见工单 #3。

只监听 127.0.0.1，只做读操作——工作台不接收上传，视频路径也不回给页面。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import urllib.parse
import uuid
from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import asr, config, i18n, jobs, llm, pipeline, tools, translate
from .note import NOTE_FILE, format_clock
from .storage import TRANSCRIPT_FILE, UPLOAD_SUBDIR, VIDEO_SUBDIR, Project, list_projects, project_id

PROJECT_ID = re.compile(r"^[0-9a-f]{12}$")
SERVABLE = {"playback.mp4": "video/mp4", "audio.wav": "audio/wav"}
STATIC = {"app.js": "text/javascript", "style.css": "text/css"}
WEB_DIR = Path(__file__).parent / "web"

MAX_UPLOAD = 2 * 1024**3
UPLOAD_CHUNK = 1024 * 1024
UPLOAD_SUFFIXES = {
    ".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".ts", ".mpg", ".flv", ".wmv",
    ".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg",
}
UNSAFE = re.compile(r"[^\w.\-]+")
ATTRS = {"zh": "zh-CN", "en": "en"}
MAX_NOTE = 200_000
BACKUP_FILE = "note.orig.md"
ASR_TEST_TIMEOUT = 15.0
LLM_TEST_TIMEOUT = 15.0
_SAVE_LOCK = threading.Lock()
_SAVE_REVS: dict[str, int] = {}


def download_name(project: Project) -> str:
    """导出文件跟着视频名，用户不用记项目编号。"""
    record = project.read_source() or {}
    stem = Path((record.get("source") or {}).get("file_name") or project.root.name).stem
    return f"{safe_file_name(stem)}.md"


class UploadAborted(Exception):
    """上传中途出问题，status 是回给浏览器的状态码。"""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def safe_file_name(raw) -> str:
    """只取最后一段路径，中文照常保留，目录和 .. 带不进来。"""
    tail = urllib.parse.unquote(str(raw or "")).replace("\\", "/").rsplit("/", 1)[-1]
    return (UNSAFE.sub("_", tail).strip("._") or "上传的视频")[:80]


def cookie_value(headers, name: str) -> str | None:
    for chunk in (headers.get("Cookie") or "").split(";"):
        key, _, value = chunk.strip().partition("=")
        if key == name:
            return value
    return None


def serve(base_dir: Path, port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    """建好服务但不自己跑：命令行直接 serve_forever，测试另起线程。"""
    server = ThreadingHTTPServer((host, port), make_handler(base_dir))
    # 浏览器会留着 keep-alive 连接；不设守护线程的话，停服务之后进程还吊着不走。
    server.daemon_threads = True
    return server


def make_handler(base_dir: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(WorkbenchHandler):
        root_dir = base_dir

    return Handler


# ---------------------------------------------------------------- 路由


REGISTRY = jobs.Registry()

# 桌面入口启动后挂上的一次会话（工单 #9）。为 None 时页面没有退出按钮。
DESKTOP = None


class WorkbenchHandler(BaseHTTPRequestHandler):
    root_dir: Path
    protocol_version = "HTTP/1.1"
    lang = i18n.DEFAULT

    def log_message(self, *args) -> None:
        pass

    def _copy(self, key: str, **fmt) -> str:
        return i18n.t(key, self.lang, **fmt)

    def _redirect(self, location: str, extra: dict | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802 - 方法名由 BaseHTTPRequestHandler 规定
        """两个写操作：收一个视频文件，或对已导入的项目启动一条本地流水线。"""
        self.lang = i18n.from_request(
            cookie_value(self.headers, i18n.COOKIE), self.headers.get("Accept-Language")
        )
        parts = [urllib.parse.unquote(p) for p in urllib.parse.urlparse(self.path).path.strip("/").split("/")]
        if parts[0] == "api" and len(parts) == 3 and parts[2] == "translate":
            return self._translate_captions(parts[1])
        if parts == ["api", "settings", "asr"]:
            return self._save_asr_settings()
        if parts == ["api", "settings", "asr", "test"]:
            return self._test_asr_settings()
        if parts == ["api", "settings", "llm"]:
            return self._save_llm_settings()
        if parts == ["api", "settings", "llm", "test"]:
            return self._test_llm_settings()
        if parts == ["upload"]:
            return self._upload()
        if parts == ["quit"]:
            return self._quit()
        if len(parts) != 2:
            return self._text(404, self._copy("err.route"))
        if parts[0] == "save":
            return self._save(parts[1])
        if parts[0] != "run":
            return self._text(404, self._copy("err.route"))
        payload = self._body(jobs.MAX_BODY)
        if payload is None:
            return
        project = self._project(parts[1])
        if project is None:
            return self._text(404, self._copy("err.project"))
        record = project.read_source() or {}
        video = (record.get("source") or {}).get("path")
        if not video:
            return self._text(409, self._copy("err.no_source_path"))
        step = str(payload.get("step", ""))
        try:
            job = REGISTRY.start(video, self.root_dir, step, bool(payload.get("force")), self.lang)
        except jobs.JobError as exc:
            return self._text(409, str(exc))
        self._json({"job": job.id, "step": step})

    def _settings_payload(self) -> dict | None:
        # 自定义头会触发 CORS 预检，外站页面发不出带这个头的请求，防本机服务被跨站调用。
        if self.headers.get("X-NT-Settings") != "1":
            self._text(403, self._copy("settings.err_forbidden"))
            return None
        return self._body(64 * 1024)

    def _load_llm_for_translate(self) -> tuple[object | None, str, str]:
        """返回 (provider, api_key, configError)；缺配置时不发起任何外部请求。"""
        try:
            provider = config.load_llm_provider(self.root_dir, lang=self.lang)
        except (ValueError, OSError) as exc:
            return None, "", translate.bad_config_message(str(exc), self.lang)
        api_key = config.find_api_key(provider, self.root_dir, lang=self.lang)[0] or ""
        if not api_key:
            return provider, "", self._copy("trans.err_missing_config")
        if not provider.base_url.startswith(("http://", "https://")):
            return None, "", translate.bad_config_message(provider.base_url, self.lang)
        return provider, api_key, ""

    def _translate_preview(self, pid: str, target: str) -> None:
        project = self._project(pid)
        if project is None:
            return self._text(404, self._copy("err.project"))
        if target not in ("en", "zh"):
            return self._json({"ok": False, "configError": self._copy("trans.err_missing_config")})
        tr = project.read_json(TRANSCRIPT_FILE) or {}
        pairs, by_sentence = translate.load_translation_units(tr)
        char_count = sum(len(text) for _, text in pairs)
        provider, api_key, cfg_err = self._load_llm_for_translate()
        if not pairs:
            cfg_err = cfg_err or self._copy("trans.err_no_units")
        if char_count > translate.MAX_TRANSLATE_CHARS:
            cfg_err = cfg_err or self._copy("trans.err_too_long", chars=char_count, max=translate.MAX_TRANSLATE_CHARS)
        # 只为确认框提供非密钥信息：服务商标签、模型、地址、字数与目标语言；绝不含 api_key
        provider_label = config.provider_label(provider, self.lang) if provider is not None else self._copy("settings.source_none")
        model = provider.model if provider is not None else ""
        base_url = provider.base_url if provider is not None else ""
        has_key_real = bool(api_key)
        self._json(
            {
                "ok": True,
                "target": target,
                "targetLabel": self._copy("cc.lang_en" if target == "en" else "cc.lang_zh"),
                "providerLabel": provider_label,
                "model": model,
                "baseUrl": base_url,
                "hasKey": has_key_real,
                "configError": cfg_err,
                "unitCount": len(pairs),
                "charCount": char_count,
                "bySentence": by_sentence,
            }
        )

    def _translate_captions(self, pid: str) -> None:
        payload = self._settings_payload()
        if payload is None:
            return
        project = self._project(pid)
        if project is None:
            return self._text(404, self._copy("err.project"))
        target = payload.get("targetLang")
        if target not in ("en", "zh"):
            return self._json({"ok": False, "kind": "config", "message": self._copy("trans.err_missing_config")})
        provider, api_key, cfg_err = self._load_llm_for_translate()
        if cfg_err:
            return self._json({"ok": False, "kind": "config", "message": cfg_err})
        tr = project.read_json(TRANSCRIPT_FILE) or {}
        pairs, _ = translate.load_translation_units(tr)
        char_count = sum(len(text) for _, text in pairs)
        if not pairs:
            return self._json({"ok": False, "kind": "config", "message": self._copy("trans.err_no_units")})
        if char_count > translate.MAX_TRANSLATE_CHARS:
            return self._json({"ok": False, "kind": "config", "message": self._copy("trans.err_too_long", chars=char_count, max=translate.MAX_TRANSLATE_CHARS)})
        try:
            reply = llm.chat(
                provider, api_key, translate.build_messages(pairs, target),
                temperature=0.0, timeout=90.0, attempts=1, lang=self.lang,
            )
        except (llm.LlmError, ValueError, OSError) as exc:
            safe_err = str(exc).replace(api_key, "***")[:200]
            return self._json({"ok": False, "kind": "service", "message": self._copy("trans.err_service", error=safe_err)})
        expected_keys = [key for key, _ in pairs]
        mapping, missing = translate.parse_translations(reply, expected_keys)
        if mapping is None:
            message = (
                self._copy("trans.err_format")
                if missing < 0
                else self._copy("trans.err_incomplete", n=missing)
            )
            return self._json({"ok": False, "kind": "incomplete", "message": message})
        # 只回内存 JSON：译文绝不写 transcript.json / note.md / 任何文件或日志
        self._json({"ok": True, "target": target, "translations": mapping, "unitCount": len(mapping)})

    def _save_asr_settings(self) -> None:
        payload = self._settings_payload()
        if payload is None:
            return
        base_url, model, api_key = payload.get("baseUrl"), payload.get("model"), payload.get("apiKey", "")
        if not isinstance(base_url, str) or not isinstance(model, str) or not isinstance(api_key, str):
            return self._json({"ok": False, "kind": "config", "message": self._copy("settings.err_config")})
        base_url, model, api_key = base_url.strip().rstrip("/"), model.strip(), api_key.strip()
        info = config.asr_settings_info(self.root_dir, lang=self.lang)
        parsed = urllib.parse.urlparse(base_url) if base_url else None
        valid = (
            base_url.startswith(("http://", "https://"))
            and bool(parsed and parsed.netloc)
            and bool(model)
            and not any("\n" in v or "\r" in v for v in (base_url, model, api_key))
        )
        if not valid:
            return self._json({"ok": False, "kind": "config", "message": self._copy("settings.err_config")})
        if not api_key:
            if base_url.rstrip("/") != info["baseUrl"].rstrip("/"):
                return self._json(
                    {"ok": False, "kind": "config", "message": self._copy("settings.err_change_needs_key")}
                )
            api_key = None  # 地址没变且留空：保留数据目录 .env 里原有密钥行
        try:
            config.save_asr_env(self.root_dir, base_url, model, api_key)
        except (OSError, ValueError) as exc:
            return self._json(
                {"ok": False, "kind": "io", "message": self._copy("settings.save_failed", detail=str(exc)[:200])}
            )
        self._json({"ok": True, "message": self._copy("settings.saved_ok"), "config": config.asr_settings_info(self.root_dir, lang=self.lang)})

    def _test_asr_settings(self) -> None:
        payload = self._settings_payload()
        if payload is None:
            return
        base_url, model, api_key = payload.get("baseUrl"), payload.get("model"), payload.get("apiKey", "")
        if not isinstance(base_url, str) or not isinstance(model, str) or not isinstance(api_key, str):
            return self._json({"ok": False, "kind": "config", "message": self._copy("settings.err_config")})
        base_url, model, api_key = base_url.strip().rstrip("/"), model.strip(), api_key.strip()
        if not api_key:
            current_base = config.asr_settings_info(self.root_dir, lang=self.lang)["baseUrl"].rstrip("/")
            # 只有地址没变才允许服务端拿本地已配密钥测试；地址变了绝不自动带旧密钥去新地址。
            if base_url.rstrip("/") == current_base:
                try:
                    current_provider = config.load_provider(self.root_dir, lang=self.lang)
                except ValueError:
                    current_provider = config.DEFAULT_PROVIDER
                api_key = config.find_api_key(current_provider, self.root_dir, lang=self.lang)[0] or ""
        provider = config.asr_provider_for(base_url, model)
        self._json(asr.test_connection(provider, api_key, timeout=ASR_TEST_TIMEOUT, lang=self.lang))

    def _save_llm_settings(self) -> None:
        payload = self._settings_payload()
        if payload is None:
            return
        api, base_url, model, api_key = (
            payload.get("api"), payload.get("baseUrl"), payload.get("model"), payload.get("apiKey", "")
        )
        if not isinstance(api, str) or not isinstance(base_url, str) or not isinstance(model, str) or not isinstance(api_key, str):
            return self._json({"ok": False, "kind": "config", "message": self._copy("llm_set.err_config")})
        api, base_url, model, api_key = api.strip(), base_url.strip().rstrip("/"), model.strip(), api_key.strip()
        parsed = urllib.parse.urlparse(base_url) if base_url else None
        if (
            api not in ("openai", "anthropic")
            or not base_url.startswith(("http://", "https://"))
            or not (parsed and parsed.netloc)
            or not model
            or any("\n" in v or "\r" in v for v in (base_url, model, api_key))
        ):
            return self._json({"ok": False, "kind": "config", "message": self._copy("llm_set.err_config")})
        cur = config.llm_settings_info(self.root_dir, lang=self.lang)
        if not api_key:
            if api != cur["api"] or base_url != cur["baseUrl"].rstrip("/"):
                return self._json(
                    {"ok": False, "kind": "config", "message": self._copy("settings.llm_err_change_needs_key")}
                )
            api_key = None
        try:
            config.save_llm_env(self.root_dir, api, base_url, model, api_key)
        except (OSError, ValueError) as exc:
            return self._json(
                {"ok": False, "kind": "io", "message": self._copy("settings.save_failed", detail=str(exc)[:200])}
            )
        self._json({"ok": True, "message": self._copy("settings.llm_saved_ok"), "config": config.llm_settings_info(self.root_dir, lang=self.lang)})

    def _test_llm_settings(self) -> None:
        payload = self._settings_payload()
        if payload is None:
            return
        api, base_url, model, api_key = (
            payload.get("api"), payload.get("baseUrl"), payload.get("model"), payload.get("apiKey", "")
        )
        if not isinstance(api, str) or not isinstance(base_url, str) or not isinstance(model, str) or not isinstance(api_key, str):
            return self._json({"ok": False, "kind": "config", "message": self._copy("llm_set.err_config")})
        base_url, model, api_key = base_url.strip().rstrip("/"), model.strip(), api_key.strip()
        if not api_key:
            cur = config.llm_settings_info(self.root_dir, lang=self.lang)
            # 协议或地址任一变化都不自动代用本地已存凭据；只有完全未变才代用（含现有 ASR key 回退规则）。
            if api == cur["api"] and base_url == cur["baseUrl"].rstrip("/"):
                try:
                    cur_provider = config.load_llm_provider(self.root_dir, lang=self.lang)
                except ValueError:
                    cur_provider = config.llm_provider_for(api, base_url, model)
                api_key = config.find_api_key(cur_provider, self.root_dir, lang=self.lang)[0] or ""
        provider = config.llm_provider_for(api, base_url, model, max_tokens=llm.TEST_MAX_TOKENS)
        self._json(llm.test_connection(provider, api_key, timeout=LLM_TEST_TIMEOUT, lang=self.lang))

    def _upload(self) -> None:
        """视频按内容落在 uploads/<12位哈希>/<原文件名>，同一个文件重复传不会多占一份盘。"""
        name = safe_file_name(self.headers.get("X-File-Name"))
        suffix = Path(name).suffix.lower()
        if suffix not in UPLOAD_SUFFIXES:
            return self._text(
                415, self._copy("err.suffix", suffix=suffix or self._copy("err.no_ext"))
            )
        try:
            length = int(self.headers.get("Content-Length") or "")
        except ValueError:
            length = 0
        if length <= 0:
            self.close_connection = True
            return self._text(411, self._copy("err.no_length"))
        if length > MAX_UPLOAD:
            self.close_connection = True
            return self._text(413, self._copy("err.too_large", mb=MAX_UPLOAD // 1024 // 1024))
        try:
            target = self._receive(name, suffix, length)
        except UploadAborted as exc:
            self.close_connection = True
            return self._text(exc.status, str(exc))
        pid = project_id(target)
        try:
            job = REGISTRY.start(target, self.root_dir, ("import", "prepare"), lang=self.lang)
        except jobs.JobError as exc:
            return self._text(409, str(exc))
        self._json({"job": job.id, "project": pid, "name": name})

    def _receive(self, name: str, suffix: str, length: int) -> Path:
        folder = self.root_dir / UPLOAD_SUBDIR
        folder.mkdir(parents=True, exist_ok=True)
        scratch = folder / f".part-{uuid.uuid4().hex[:8]}"
        digest = hashlib.sha1()
        received = 0
        try:
            with scratch.open("wb") as handle:
                while received < length:
                    block = self.rfile.read(min(UPLOAD_CHUNK, length - received))
                    if not block:
                        raise UploadAborted(
                            400, self._copy("err.cut", got=received, total=length)
                        )
                    digest.update(block)
                    handle.write(block)
                    received += len(block)
            final = self.root_dir / UPLOAD_SUBDIR / digest.hexdigest()[:12] / name
            final.parent.mkdir(parents=True, exist_ok=True)
            if not final.is_file():
                os.replace(scratch, final)
            return final
        except OSError as exc:
            raise UploadAborted(500, self._copy("err.disk", exc=exc)) from exc
        finally:
            scratch.unlink(missing_ok=True)

    def _body(self, limit: int) -> dict | None:
        """读 JSON 请求体，超过上限直接回 413。"""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > limit:
            # 请求体没读完就回包，这条连接不能再留着复用
            self.close_connection = True
            self._text(413, self._copy("err.body_too_long", kb=limit // 1024))
            return None
        raw = self.rfile.read(length) if length else b"{}"
        try:
            parsed = json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._text(400, self._copy("err.not_json"))
            return None
        if not isinstance(parsed, dict):
            self._text(400, self._copy("err.not_object"))
            return None
        return parsed

    def _save(self, pid: str) -> None:
        """只写 note.md 这一个文件；带递增 rev 时拒绝晚到的旧版本覆盖新稿。"""
        project = self._project(pid)
        if project is None:
            return self._text(404, self._copy("err.project"))
        payload = self._body(MAX_NOTE)
        if payload is None:
            return
        text = payload.get("text")
        if not isinstance(text, str):
            return self._text(400, self._copy("err.text_type"))
        if len(text.encode("utf-8")) > MAX_NOTE:
            return self._text(413, self._copy("err.note_too_long", kb=MAX_NOTE // 1024))
        rev = payload.get("rev")
        has_rev = isinstance(rev, (int, float)) and not isinstance(rev, bool)
        with _SAVE_LOCK:
            if has_rev and rev < _SAVE_REVS.get(pid, -1):
                return self._json({"saved": len(text), "stamps": len(TIMELINK.findall(text)), "skipped": "stale"})
            current = read_note(project)
            # 第一次保存前留一份机器生成的原文：笔记是花 key 的额度生成的，误清空了还能从目录里翻回来
            if current and not (project.root / BACKUP_FILE).is_file():
                project.write_text(BACKUP_FILE, current)
            project.write_text(NOTE_FILE, text)
            read_back = read_note(project)
            if read_back != text:
                return self._text(500, self._copy("err.save_mismatch"))
            if has_rev:
                _SAVE_REVS[pid] = rev
        self._json(
            {
                "saved": len(text),
                "stamps": len(TIMELINK.findall(text)),
                "backup": BACKUP_FILE if (project.root / BACKUP_FILE).is_file() else "",
            }
        )

    def _plan(self, pid: str, query: dict) -> None:
        """云端步骤运行前的本地用量预估：只读，不建后台任务，不联网。"""
        project = self._project(pid)
        if project is None:
            return self._text(404, self._copy("err.project"))
        record = project.read_source() or {}
        video = (record.get("source") or {}).get("path")
        if not video:
            return self._text(409, self._copy("err.no_source_path"))
        step = (query.get("step") or [""])[0]
        force = (query.get("force") or ["0"])[0] in {"1", "true", "yes"}
        try:
            plan = pipeline.preview(step, video, self.root_dir, force=force, lang=self.lang)
        except pipeline.UserError as exc:
            return self._text(409, str(exc))
        self._json(plan)

    def _export(self, pid: str) -> None:
        project = self._project(pid)
        text = read_note(project) if project else ""
        if not text:
            return self._text(404, self._copy("err.no_note_export"))
        name = download_name(project)
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/markdown; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        # 中文名走 RFC 5987，filename= 只当兜底
        self.send_header("Content-Disposition", f"attachment; filename=\"note.md\"; filename*=UTF-8''{urllib.parse.quote(name)}")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - 方法名由 BaseHTTPRequestHandler 规定
        path = urllib.parse.urlparse(self.path).path
        self.lang = i18n.from_request(
            cookie_value(self.headers, i18n.COOKIE), self.headers.get("Accept-Language")
        )
        try:
            if path == "/":
                view = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("view", ["notes"])[0]
                return self._page(index_html(self.root_dir, self.lang, view))
            if path.startswith("/lang/"):
                return self._set_lang(path[len("/lang/") :])
            if path.startswith("/static/"):
                return self._static(path[len("/static/") :])
            parts = [urllib.parse.unquote(part) for part in path.strip("/").split("/")]
            if parts[0] == "api" and len(parts) == 3 and parts[2] == "translate-preview":
                target = (urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("target") or [""])[0]
                return self._translate_preview(parts[1], target)
            if parts[0] in {"p", "api"} and len(parts) == 2:
                project = self._project(parts[1])
                if project is None:
                    return self._text(404, self._copy("err.project"))
                if parts[0] == "api":
                    return self._json(api_payload(project, self.lang))
                return self._page(page_html(project, self.lang))
            if parts[0] == "job" and len(parts) == 2:
                job = REGISTRY.get(parts[1])
                if job is None:
                    return self._text(404, self._copy("err.no_job"))
                return self._json(job.snapshot())
            if parts[0] == "plan" and len(parts) == 2:
                query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                return self._plan(parts[1], query)
            if parts[0] == "export" and len(parts) == 2:
                return self._export(parts[1])
            if parts[0] == "media" and len(parts) == 3:
                return self._media(parts[1], parts[2])
            if parts[0] == "thumb" and len(parts) == 2:
                return self._thumb(parts[1])
            return self._text(404, self._copy("err.route"))
        except BrokenPipeError:  # 浏览器提前断开，正常现象
            pass
        except OSError as exc:
            self._text(500, self._copy("err.read_fail", exc=exc))

    def _set_lang(self, raw: str) -> None:
        """语言选择记在 cookie 里，刷新和换页都跟着走。"""
        lang = i18n.resolve(urllib.parse.unquote(raw))
        self._redirect(
            self._origin_page(),
            {"Set-Cookie": f"{i18n.COOKIE}={lang}; Path=/; Max-Age=31536000; SameSite=Lax"},
        )

    def _origin_page(self) -> str:
        """切完语言回到原来那一页。Referer 只借路径，且必须是本站自己有的两种页面。"""
        back = urllib.parse.urlparse(self.headers.get("Referer") or "").path
        parts = [urllib.parse.unquote(part) for part in back.split("/")]
        if parts == ["", ""]:
            return "/"
        if len(parts) == 3 and parts[1] == "p" and PROJECT_ID.match(parts[2]):
            return f"/p/{parts[2]}"
        return "/"

    def _quit(self) -> None:
        """桌面端的退出按钮。令牌只由本机页面带上来：自定义头要先过 CORS 预检，
        别的网站发不出这个请求，服务又只监听 127.0.0.1。"""
        session = DESKTOP
        if session is None:
            return self._text(404, self._copy("err.route"))
        if (self.headers.get("X-NT-Token") or "") != session.token:
            return self._text(403, self._copy("err.bad_token"))
        # 先回话再停服务：shutdown() 会等 serve_forever 让出，卡在处理函数里就停不下来。
        self._text(202, self._copy("js.quitting"))
        threading.Thread(target=session.request_stop, daemon=True).start()

    def _project(self, pid: str) -> Project | None:
        if not PROJECT_ID.match(pid):
            return None
        project = open_project_id(pid, self.root_dir)
        return project if project.source_file.is_file() else None

    def _static(self, name: str) -> None:
        if name not in STATIC:
            return self._text(404, self._copy("err.static"))
        body = (WEB_DIR / name).read_bytes()
        self._send(200, STATIC[name], body, extra={"Cache-Control": "no-store"})

    def _page(self, markup: str) -> None:
        self._send(200, "text/html; charset=utf-8", markup.encode("utf-8"), {"Cache-Control": "no-store"})

    def _json(self, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(200, "application/json; charset=utf-8", body, {"Cache-Control": "no-store"})

    def _text(self, status: int, message: str) -> None:
        body = message.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send(self, status: int, ctype: str, body: bytes, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _media(self, pid: str, name: str) -> None:
        """视频要支持 Range，否则进度条拖不动。"""
        project = self._project(pid)
        if project is None or name not in SERVABLE:
            return self._text(404, self._copy("err.media"))
        target = project.root / name
        if not target.is_file():
            return self._text(404, self._copy("err.media_missing", file=name))
        size = target.stat().st_size
        start, end, status = 0, size - 1, 200
        header = self.headers.get("Range")
        if header:
            bounds = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
            low, high = bounds.groups() if bounds else ("", "")
            if not bounds or (low == "" and high == ""):
                return self._refuse_range(size)
            if low == "":
                start = max(0, size - int(high))
                end = size - 1
            else:
                start = int(low)
                # Range 的收尾是闭区间，bytes=10-19 要给出 10 个字节
                end = min(int(high), size - 1) if high else size - 1
            if start > end or start >= size:
                return self._refuse_range(size)
            status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", SERVABLE[name])
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with target.open("rb") as handle:
            handle.seek(start)
            shutil.copyfileobj(handle, self.wfile, length)

    def _thumb(self, pid: str) -> None:
        """从本地 playback.mp4 抽一帧做侧栏小预览，缓存在数据目录里（不进仓库）。"""
        project = self._project(pid)
        if project is None:
            return self._text(404, self._copy("err.media"))
        playback = project.root / "playback.mp4"
        if not playback.is_file():
            return self._text(404, self._copy("err.media"))
        thumb = project.root / "thumb.jpg"
        if not thumb.is_file() or thumb.stat().st_mtime < playback.stat().st_mtime:
            ffmpeg = tools.which("ffmpeg", self.root_dir)
            if not ffmpeg:
                return self._text(404, self._copy("err.media"))
            tmp = project.root / f".thumb-{uuid.uuid4().hex[:8]}.jpg"
            try:
                done = subprocess.run(
                    [
                        ffmpeg, "-v", "error", "-ss", "1", "-i", str(playback),
                        "-frames:v", "1", "-vf", "scale=160:-2", "-q:v", "6", "-y", str(tmp),
                    ],
                    capture_output=True,
                    timeout=15,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if done.returncode != 0 or not tmp.is_file():
                    tmp.unlink(missing_ok=True)
                    return self._text(404, self._copy("err.media"))
                os.replace(tmp, thumb)
            except (OSError, subprocess.SubprocessError):
                tmp.unlink(missing_ok=True)
                return self._text(404, self._copy("err.media"))
            finally:
                tmp.unlink(missing_ok=True)
        self._send(200, "image/jpeg", thumb.read_bytes(), extra={"Cache-Control": "private, max-age=3600"})

    def _refuse_range(self, size: int) -> None:
        self.send_response(416)
        self.send_header("Content-Range", f"bytes */{size}")
        self.send_header("Content-Length", "0")
        self.end_headers()


# ---------------------------------------------------------------- 页面


def open_project_id(pid: str, base_dir: Path) -> Project:
    return Project(base_dir / VIDEO_SUBDIR / pid)


def _copy(key: str, lang: str, **fmt) -> str:
    return i18n.t(key, lang, **fmt)


def index_html(base_dir: Path, lang: str = i18n.DEFAULT, view: str = "notes") -> str:
    projects = sorted(list_projects(base_dir), key=lambda item: item.root.stat().st_mtime, reverse=True)
    if view == "recent":
        projects = projects[:5]
    rows = []
    for project in projects:
        summary = summarize(project, lang)
        if summary is None:
            continue
        rows.append(
            f'<li data-name=""><a href="/p/{summary["id"]}"><b>{escape(summary["name"])}</b>'
            f'<span>{summary["duration_text"]}</span>'
            f'<em>{escape(summary["stage"])}</em></a></li>'
        )
    body = (
        f'<ul class="list">{"".join(rows)}</ul>'
        if rows
        else f'<p class="empty">{_copy("index.empty", lang)}</p>'
    )
    return _shell(
        _copy("title.index", lang),
        f'<main class="index"><div class="index-top">'
        f'<button type="button" class="sidebar-open" aria-controls="sidebar" aria-expanded="false" aria-label="{_copy("js.sidebar_expand", lang)}">☰</button>'
        f'<h1>{_copy("index.title", lang)}</h1>'
        f"{_lang_link(lang)}{_desk_quit(lang)}</div>{_desk_banner(lang)}{body}</main>",
        lang,
        nav_view=view,
        body_class="index-page",
        base_dir=base_dir,
    )


def import_dialog_html(lang: str) -> str:
    formats = ", ".join(suffix.lstrip(".").upper() for suffix in sorted(UPLOAD_SUFFIXES))
    accept = ",".join(sorted(UPLOAD_SUFFIXES))
    close_label = _copy("import.close", lang)
    mb = MAX_UPLOAD // 1024 // 1024
    return (
        '<dialog id="importer" aria-labelledby="import-title">'
        f'<button type="button" id="import-close" class="dialog-close" aria-label="{close_label}" title="{close_label}">×</button>'
        f'<h2 id="import-title">{_copy("nav.import", lang)}</h2>'
        '<section class="drop" id="drop" tabindex="0" role="button">'
        f'<b>{_copy("index.drop", lang)}</b>'
        f'<span>{_copy("import.choose_hint", lang)}</span>'
        f'<input type="file" id="pick" accept="{accept}" aria-label="{_copy("nav.import", lang)}">'
        '</section><div id="import-progress" hidden>'
        '<progress id="import-meter" max="100" value="0"></progress>'
        '<ol class="import-stages" id="import-stages">'
        f'<li data-stage="upload">{_copy("import.stage_upload", lang)}</li>'
        f'<li data-stage="import">{_copy("step.import", lang)}</li>'
        f'<li data-stage="prepare">{_copy("step.prepare", lang)}</li>'
        '</ol></div>'
        '<output id="up" role="status" aria-live="polite" hidden></output>'
        '<div class="dialog-actions import-recovery" id="import-recovery" hidden>'
        f'<button type="button" id="import-reselect">{_copy("import.reselect", lang)}</button>'
        f'<button type="button" id="import-retry" class="primary">{_copy("import.retry", lang)}</button>'
        '</div>'
        f'<p class="import-note" id="import-formats">{_copy("import.formats", lang, formats=formats, mb=mb)}</p>'
        f'<p class="import-note">{_copy("index.drop_note", lang)}</p>'
        f'<p class="import-note">{_copy("import.cloud_note", lang)}</p>'
        '</dialog>'
    )


def _desk_quit(lang: str) -> str:
    """只有桌面入口起的服务才有退出按钮，`nt serve` 那扇还是靠 Ctrl + C。"""
    if DESKTOP is None:
        return ""
    return f'<button type="button" class="quit" id="quit">{_copy("desk.quit", lang)}</button>'


def _desk_banner(lang: str) -> str:
    """桌面用户不会去跑 doctor，ffmpeg 缺失得在页面上说清楚放哪儿。"""
    if DESKTOP is None or tools.which("ffmpeg"):
        return ""
    folder = escape(str(Path(DESKTOP.base_dir) / tools.TOOL_SUBDIR))
    return f'<p class="warn">{_copy("desk.no_ffmpeg", lang, dir=folder)}</p>'


def page_html(project: Project, lang: str = i18n.DEFAULT) -> str:
    summary = summarize(project, lang)
    api_data = api_payload(project, lang)
    precision = api_data["precision"]
    has_caption = bool(api_data["segments"] or api_data["sentences"])
    export_name = escape(download_name(project), quote=True)
    header_export = (
        f'<a class="header-export" href="/export/{summary["id"]}" data-filename="{export_name}">{_copy("tools.export", lang)}</a>'
        if summary["note_source"] else ""
    )
    note = ""
    if summary["note_html"]:
        note = summary["note_html"]
    elif summary["has_transcript"]:
        note = f'<p class="empty">{_copy("project.empty_note", lang)}</p>'
    else:
        note = f'<p class="empty">{_copy("project.empty_transcript", lang)}</p>'
    note_exists = (project.root / NOTE_FILE).is_file()
    last = REGISTRY.latest(summary["id"])
    last_status = last.status if last else ""
    tools_open = not note_exists or last_status in {"running", "failed"}
    entry_label = _copy("project.reprocess" if note_exists else "project.process_tools", lang)
    compact_text = (
        f"{last.stage} · {last.detail}" if last and last.detail != last.stage else (last.stage if last else summary["stage"])
    )
    job_attrs = ""
    job_body = ""
    if last:
        snap = last.snapshot()
        job_attrs = (
            f' data-job-id="{escape(snap["job"])}" data-job-status="{escape(snap["status"])}"'
            f' data-job-step="{escape(snap["step"])}" data-job-force="{"1" if snap["force"] else "0"}"'
        )
        job_body = job_html(snap, lang)
    next_hint, guide_html, steps_html = step_guide_html(project, note_exists, lang)
    head = (
        f'<header><button type="button" class="sidebar-open" aria-controls="sidebar" aria-expanded="false" aria-label="{_copy("js.sidebar_expand", lang)}">☰</button>'
        f'<a href="/">{_copy("index.title", lang)}</a><i>/</i><b>{escape(summary["name"])}</b>'
        f'<span>{summary["duration_text"]}</span>{header_export}{_lang_link(lang)}</header>'
        f'<details class="run" id="process-tools"{" open" if tools_open else ""}>'
        f'<summary id="tools-summary"><span class="tools-entry">{entry_label}</span>'
        f'<span id="job-compact" role="status" aria-live="polite">{escape(compact_text)}</span></summary>'
        f'<div class="run-body"><p id="next-step-hint" class="next-step-hint">{escape(next_hint)}</p><div class="steps">'
        + steps_html +
        f'<label><input type="checkbox" id="force">{_copy("project.force", lang)}</label>'
        f'</div>{guide_html}<p class="reuse-hint">{_copy("project.reuse_hint", lang)}</p>'
        f'<p class="spend">{_copy("project.spend", lang)}</p>'
        f'<output id="job" class="{escape(last_status)}"{job_attrs}{"" if last else " hidden"}>{job_body}</output></div>'
        "</details>"
    )
    if summary["has_playback"]:
        secs = summary["seconds"]
        max_time = f"{float(secs):.1f}" if isinstance(secs, (int, float)) else "0"
        total_label = clock_text(secs, lang) if isinstance(secs, (int, float)) else "00:00"
        cc_disabled = "" if has_caption else " disabled"
        cc_hint_hidden = " hidden" if has_caption else ""
        video = (
            '<div class="video-box" id="video-box">'
            '<video id="clip" playsinline preload="metadata" '
            f'src="/media/{summary["id"]}/playback.mp4"></video>'
            f'<div class="cc-subtitle" id="cc-subtitle" hidden></div>'
            f'<section class="cc-menu" id="cc-menu" aria-label="{_copy("cc.menu_title", lang)}" hidden>'
            f'<div class="cc-menu-head"><strong>{_copy("cc.menu_title", lang)}</strong>'
            f'<button type="button" class="cc-close" id="cc-close" aria-label="{_copy("cc.close_label", lang)}">×</button></div>'
            f'<label class="cc-option" for="cc-original"><span>{_copy("cc.show_original", lang)}</span>'
            f'<input type="checkbox" id="cc-original"{cc_disabled}></label>'
            '<div class="cc-bilingual-block">'
            f'<label class="cc-option" for="cc-bilingual"><span>{_copy("cc.show_bilingual", lang)}</span>'
            f'<input type="checkbox" id="cc-bilingual"{cc_disabled}></label>'
            f'<button type="button" id="cc-trans-retry" class="cc-retry" hidden>{_copy("trans.retry_btn", lang)}</button>'
            '<p id="cc-trans-status" class="cc-trans-status" role="status" aria-live="polite" hidden></p>'
            f'<label class="cc-lang-label" for="cc-trans-lang"><span>{_copy("cc.target_lang_label", lang)}</span>'
            f'<select id="cc-trans-lang"><option value="en">{_copy("cc.lang_en", lang)}</option><option value="zh">{_copy("cc.lang_zh", lang)}</option></select></label>'
            f'<button type="button" id="cc-save-default-lang" class="cc-save-default">{_copy("cc.set_default_lang", lang)}</button>'
            '<p id="cc-pref-status" class="cc-trans-status pref-status" role="status" aria-live="polite" hidden></p>'
            '</div>'
            f'<p class="cc-hint" id="cc-no-transcript"{cc_hint_hidden}>{_copy("cc.no_transcript_hint", lang)}</p>'
            '</section>'
            f'<div class="player-bar" id="player-bar" role="group" aria-label="{_copy("tools.player_controls", lang)}"'
            f' data-play="{_copy("tools.play", lang)}" data-pause="{_copy("tools.pause", lang)}"'
            f' data-mute="{_copy("tools.mute", lang)}" data-unmute="{_copy("tools.unmute", lang)}"'
            f' data-fullscreen="{_copy("tools.fullscreen", lang)}" data-exit-fullscreen="{_copy("tools.exit_fullscreen", lang)}">'
            f'<input type="range" id="progress" min="0" max="{max_time}" step="0.1" value="0" aria-label="{_copy("tools.seek", lang)}">'
            '<div class="player-bar-row">'
            f'<button id="play" type="button" aria-label="{_copy("tools.play", lang)}">{_copy("tools.play", lang)}</button>'
            f'<span id="time">00:00 / {total_label}</span>'
            f'<button id="speed" type="button" title="{_copy("tools.speed", lang)}" aria-label="{_copy("tools.speed", lang)}">1×</button>'
            f'<button id="mute" type="button" aria-label="{_copy("tools.mute", lang)}" aria-pressed="false">{_copy("tools.mute", lang)}</button>'
            f'<button id="cc-button" type="button" aria-label="{_copy("cc.button_label", lang)}" title="{_copy("cc.button_label", lang)}" aria-controls="cc-menu" aria-expanded="false" aria-haspopup="true">CC</button>'
            f'<button id="fullscreen" type="button" aria-label="{_copy("tools.fullscreen", lang)}" aria-pressed="false">{_copy("tools.fullscreen", lang)}</button>'
            '</div></div></div>'
        )
    else:
        video = f'<p class="empty">{_copy("project.empty_playback", lang)}</p>'
    if summary["note_source"]:
        tools = (
            '<div class="tools">'
            f'<button id="edit">{_copy("tools.edit", lang)}</button>'
            f'<button id="save" hidden>{_copy("tools.save", lang)}</button>'
            f'<output id="save-status" class="save-status" role="status" aria-live="polite" hidden></output>'
            f'<button type="button" id="save-retry" class="retry-save" hidden>{_copy("tools.retry_save", lang)}</button>'
            f'<button id="copy">{_copy("tools.copy", lang)}</button>'
            f'<a class="tools-export" href="/export/{summary["id"]}" data-filename="{export_name}">{_copy("tools.export", lang)}</a>'
            f'<button id="focus" aria-pressed="false">{_copy("tools.focus", lang)}</button>'
            "</div>"
            f'<div id="format" class="format-float" role="toolbar" aria-label="{_copy("tools.format_toolbar", lang)}" hidden>'
            f'<button id="bold" type="button">{_copy("tools.bold", lang)}</button><button id="italic" type="button">{_copy("tools.italic", lang)}</button>'
            f'<button id="clear-format" type="button">{_copy("tools.clear_format", lang)}</button></div>'
            f'<textarea id="editor" hidden spellcheck="false">{escape(summary["note_source"])}</textarea>'
            f'<div id="editor-rich" class="rich-editor" contenteditable="true" hidden>{summary["note_html"]}</div>'
            f'<p class="tip" hidden id="tip">{_copy("tools.edit_tip", lang, backup=BACKUP_FILE)}</p>'
        )
    else:
        tools = ""
    spend_dialog = (
        f'<dialog id="spend-dialog" aria-labelledby="spend-title"><h2 id="spend-title">{_copy("js.spend_title", lang)}</h2>'
        '<ul id="spend-lines" class="spend-lines"></ul>'
        f'<p id="spend-warning" class="spend-warning">{_copy("js.spend_warning", lang)}</p>'
        '<div class="dialog-actions">'
        f'<button type="button" id="spend-cancel">{_copy("js.spend_cancel", lang)}</button>'
        f'<button type="button" id="spend-ok" class="primary">{_copy("js.spend_ok", lang)}</button>'
        "</div></dialog>"
    )
    trans_dialog = (
        f'<dialog id="trans-confirm-dialog" aria-labelledby="trans-confirm-title"><h2 id="trans-confirm-title">{_copy("trans.confirm_title", lang)}</h2>'
        '<ul class="trans-confirm-lines" id="trans-confirm-lines">'
        '<li id="trans-line-service"></li><li id="trans-line-content"></li><li id="trans-line-lang"></li>'
        f'<li>{_copy("trans.cost_line", lang)}</li><li>{_copy("trans.temp_line", lang)}</li>'
        '</ul><div class="dialog-actions">'
        f'<button type="button" id="trans-confirm-cancel">{_copy("js.spend_cancel", lang)}</button>'
        f'<button type="button" id="trans-confirm-ok" class="primary">{_copy("trans.confirm_ok", lang)}</button>'
        "</div></dialog>"
    )
    return _shell(
        f'{summary["name"]} · {i18n.BRAND}',
        f'{head}<main class="split"><section class="player">{video}'
        f'<details id="source"><summary>{_copy("project.source", lang)}</summary>'
        f'<div class="find"><input id="query" type="search" aria-label="{_copy("project.find", lang)}" placeholder="{_copy("project.find", lang)}" autocomplete="off">'
        f'<span id="hits" aria-live="polite"></span><button id="follow" type="button" aria-pressed="true">{_copy("js.follow_on", lang)}</button></div>'
        f'<p class="hint">{precision}</p>'
        '<ol id="lines"></ol>'
        f'<p class="hint transcript-empty" id="transcript-empty" hidden>{_copy("project.no_transcript_match", lang)}</p>'
        "</details>"
        f'</section><section class="note"><p id="note-error" class="note-error" role="alert" hidden></p>{tools}'
        f'<div class="note-tabs" role="tablist" aria-label="{_copy("note_tabs.label", lang)}">'
        f'<button type="button" class="note-tab" id="tab-note" role="tab" aria-selected="true" aria-controls="view">{_copy("note_tabs.note", lang)}</button>'
        f'<button type="button" class="note-tab" id="tab-outline" role="tab" aria-selected="false" aria-controls="outline-panel">{_copy("note_tabs.outline", lang)}</button>'
        f'</div><div id="note-project-title" class="note-project-title" role="heading" aria-level="1">{escape(summary["name"])}</div><div id="view">{note}</div>'
        f'<div id="outline-panel" class="outline-panel" role="tabpanel" aria-labelledby="tab-outline" hidden></div></section></main>'
        f"{spend_dialog}{trans_dialog}"
        f'<dialog id="leave-dialog" aria-labelledby="leave-title"><h2 id="leave-title">{_copy("leave.title", lang)}</h2>'
        f'<p>{_copy("leave.message", lang)}</p><div class="dialog-actions">'
        f'<button type="button" id="leave-stay">{_copy("leave.stay", lang)}</button>'
        f'<button type="button" id="leave-go" class="danger-btn">{_copy("leave.go", lang)}</button>'
        f"</div></dialog>",
        lang,
        body_class="reader-page",
        base_dir=project.root.parent.parent,
        current_pid=summary["id"],
    )


def step_guide_html(project: Project, note_exists: bool, lang: str) -> tuple[str, str, str]:
    record = project.read_source() or {}
    has_audio = bool((record.get("artifacts") or {}).get("audio"))
    has_transcript = (project.root / TRANSCRIPT_FILE).is_file()
    if not has_audio:
        next_step, next_hint = "prepare", _copy("guide.next_prepare", lang)
    elif not has_transcript:
        next_step, next_hint = "transcribe", _copy("guide.next_transcribe", lang)
    elif not note_exists:
        next_step, next_hint = "note", _copy("guide.next_note", lang)
    else:
        next_step, next_hint = "", _copy("guide.all_done", lang)

    spec = [
        ("prepare", False, "step.prepare", "guide.why_prepare", "guide.why_prepare"),
        ("transcribe", not has_audio, "step.transcribe", "guide.next_why_transcribe", "guide.why_need_audio"),
        ("note", not has_transcript, "step.note", "guide.next_why_note", "guide.why_need_transcript"),
    ]
    buttons: list[str] = []
    items: list[str] = []
    for name, blocked, label_key, next_why, blocked_why in spec:
        done = has_audio if name == "prepare" else has_transcript if name == "transcribe" else note_exists
        if blocked:
            tag_key, cls, why = "guide.tag_blocked", "is-blocked", blocked_why
        elif done and name != next_step:
            tag_key, cls, why = "guide.tag_done", "is-done", "guide.why_done"
        elif name == next_step:
            tag_key, cls, why = "guide.tag_next", "is-next", next_why
        else:
            tag_key, cls, why = "guide.tag_ready", "is-ready", next_why
        block_attr = ' data-blocked="1" disabled' if blocked else ""
        buttons.append(f'<button type="button" data-step="{name}"{block_attr}>{_copy(label_key, lang)}</button>')
        items.append(
            f'<li data-guide-step="{name}" class="{cls}">'
            f'<span class="guide-tag">{_copy(tag_key, lang)}</span>'
            f'<span class="guide-why">{_copy(why, lang)}</span></li>'
        )
    guide_html = f'<ul class="step-guide" id="step-guide">{"".join(items)}</ul>'
    return next_hint, guide_html, "".join(buttons)


def job_html(snap: dict, lang: str) -> str:
    items = "".join(f"<li>{escape(str(line))}</li>" for line in (snap.get("log") or []))
    retry = ""
    if snap.get("status") == "failed" and snap.get("step") in jobs.PAGE_STEPS:
        retry_force = "1" if snap.get("force") else "0"
        retry = (
            f' <button type="button" class="retry-step" data-retry-step="{escape(snap["step"])}"'
            f' data-retry-force="{retry_force}">{_copy("js.retry_step", lang)}</button>'
        )
    detail = snap.get("detail") or ""
    return (
        f"<b>{escape(str(snap.get('stage') or ''))}{retry}</b>"
        f"<span>{escape(str(detail))}</span><ul>{items}</ul>"
    )


def api_payload(project: Project, lang: str = i18n.DEFAULT) -> dict:
    transcript = project.read_json(TRANSCRIPT_FILE) or {}
    segments = []
    sentences = []
    for seg in transcript.get("segments", []):
        if str(seg.get("text", "")).strip():
            segments.append(
                {
                    "index": int(seg.get("index", 0)),
                    "start": float(seg.get("start", 0.0)),
                    "end": float(seg.get("end", 0.0)),
                    "text": str(seg.get("text", "")),
                }
            )
        for item in seg.get("sentences") or []:
            if str(item.get("text", "")).strip():
                sentences.append(
                    {
                        "id": int(item.get("id", 0)),
                        "seg": int(item.get("seg", 0)),
                        "start": float(item.get("start", 0.0)),
                        "end": float(item.get("end", 0.0)),
                        "text": str(item.get("text", "")),
                        **({"words": item["words"]} if item.get("words") else {}),
                    }
                )
    return {
        "id": project.root.name,
        "segments": segments,
        "sentences": sentences,
        "precision": _copy(
            "precision.word" if any(s.get("words") for s in sentences)
            else "precision.sentence" if sentences else "precision.chunk", lang
        ),
    }


def summarize(project: Project, lang: str = i18n.DEFAULT) -> dict:
    record = project.read_source() or {}
    media = record.get("media") or {}
    source = record.get("source") or {}
    artifacts = record.get("artifacts") or {}
    seconds = media.get("duration_seconds")
    note_text = read_note(project)
    return {
        "id": project.root.name,
        "name": source.get("file_name") or project.root.name,
        "duration_text": clock_text(seconds, lang),
        "seconds": seconds,
        "has_playback": (project.root / "playback.mp4").is_file(),
        "has_transcript": (project.root / TRANSCRIPT_FILE).is_file(),
        "note_html": markdown_html(note_text) if note_text else "",
        "note_source": note_text,
        "stage": stage(artifacts, bool(note_text), lang),
    }


def stage(artifacts: dict, has_note: bool, lang: str = i18n.DEFAULT) -> str:
    if has_note:
        return _copy("stage.done_note", lang)
    if artifacts.get("transcript"):
        return _copy("stage.transcribed", lang)
    if artifacts.get("audio"):
        return _copy("stage.prepared", lang)
    return _copy("stage.imported", lang)


def clock_text(seconds, lang: str = i18n.DEFAULT) -> str:
    return _copy("stage.duration_unknown", lang) if seconds is None else format_clock(float(seconds))


def read_note(project: Project) -> str:
    path = project.root / NOTE_FILE
    return path.read_text(encoding="utf-8") if path.is_file() else ""


# ---------------------------------------------------------------- Markdown 子集
# 只需要渲染我们自己写出去的 note.md：标题、要点、粗斜体、时间戳链接。
# 全部文本先转义，模型返回什么都不会变成可执行标签。

BLOCK = re.compile(r"^(#{1,4})\s+(.*)$")
BULLET = re.compile(r"^[-*]\s+(.*)$")
# `#seg-N` 跳到片段起点（约 25 秒粒度），`#s-N` 跳到句子起点（工单 #7）。
TIMELINK = re.compile(r"\[([^\]]+)\]\(#(seg|s)-(\d+)\)")


def markdown_html(text: str) -> str:
    out: list[str] = []
    open_list = False

    def close_list() -> None:
        nonlocal open_list
        if open_list:
            out.append("</ul>")
            open_list = False

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            close_list()
            continue
        heading = BLOCK.match(line)
        if heading:
            close_list()
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            continue
        bullet = BULLET.match(line)
        if bullet:
            if not open_list:
                out.append('<ul class="points">')
                open_list = True
            out.append(f"<li>{inline(bullet.group(1))}</li>")
            continue
        close_list()
        out.append(f"<p>{inline(line)}</p>")
    close_list()
    return "".join(out)


def inline(text: str) -> str:
    markup = escape(text, quote=True)

    def stamp(match: re.Match) -> str:
        label, kind, index = match.group(1), match.group(2), match.group(3)
        if not re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", label):
            return escape(label)
        hook = f'data-sent="{index}"' if kind == "s" else f'data-seg="{index}"'
        return f'<a class="stamp" href="#{kind}-{index}" {hook}>{label}</a>'

    markup = TIMELINK.sub(stamp, markup)
    markup = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", markup)
    markup = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", markup)
    return markup


def _lang_link(lang: str) -> str:
    """切换链接永远指向另一种语言，产品名不翻。"""
    other = "en" if lang == "zh" else "zh"
    return f'<a class="lang" href="/lang/{other}" rel="nofollow">{_copy("lang.link", lang)}</a>'


H1_LINE = re.compile(r"^#\s+(.+?)\s*$")
MONTH_SHORT_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def note_title(markdown_text: str) -> str:
    for raw in (markdown_text or "").splitlines():
        match = H1_LINE.match(raw.strip())
        if match:
            text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", match.group(1))
            text = re.sub(r"[*_`]+", "", text).strip()
            if text:
                return text[:120]
    return ""


def project_local_dt(project: Project, record: dict) -> datetime:
    raw = record.get("created_at") or record.get("updated_at")
    if isinstance(raw, str):
        try:
            dt = datetime.fromisoformat(raw)
            return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt
        except ValueError:
            pass
    return datetime.fromtimestamp(project.root.stat().st_mtime)


def history_group_label(dt: datetime, lang: str) -> tuple:
    today = datetime.now().date()
    delta = (today - dt.date()).days
    if delta <= 0:
        return ("today", _copy("history.today", lang))
    if delta == 1:
        return ("yesterday", _copy("history.yesterday", lang))
    if delta < 7:
        return ("week", _copy("history.week", lang))
    label = f"{dt.year}年{dt.month}月" if lang == "zh" else f"{MONTH_SHORT_EN[dt.month - 1]} {dt.year}"
    return (("month", dt.year, dt.month), label)


def sidebar_history_html(base_dir: Path, current_pid: str | None, lang: str) -> str:
    entries = []
    for project in list_projects(base_dir):
        record = project.read_source()
        if record is None:
            continue
        dt = project_local_dt(project, record)
        file_name = (record.get("source") or {}).get("file_name") or project.root.name
        title = note_title(read_note(project)) or file_name
        entries.append((dt, project, title, file_name))
    entries.sort(key=lambda item: item[0], reverse=True)
    if not entries:
        return f'<p class="history-none">{escape(_copy("sidebar.empty", lang))}</p>'

    groups: dict[tuple, tuple[str, list[str]]] = {}
    for dt, project, title, file_name in entries:
        pid = project.root.name
        key, label = history_group_label(dt, lang)
        selected = pid == current_pid
        has_playback = (project.root / "playback.mp4").is_file()
        fallback = '<span class="thumb-fallback" aria-hidden="true">▶</span>'
        img = f'<img src="/thumb/{pid}" alt="" loading="lazy">' if has_playback else ""
        cls = "history-item selected" if selected else "history-item"
        current = ' aria-current="page"' if selected else ""
        search_key = f"{title} {file_name}".lower()
        link = (
            f'<a class="{cls}" href="/p/{pid}"{current} data-search="{escape(search_key)}" title="{escape(title)}">'
            f'<span class="history-thumb">{fallback}{img}</span>'
            f'<span class="history-meta"><b>{escape(title)}</b><small>{escape(clock_text((record.get("media") or {}).get("duration_seconds"), lang))}</small></span>'
            "</a>"
        )
        groups.setdefault(key, (label, []))[1].append(link)

    sections = "".join(
        f'<section class="history-group"><div class="history-date">{escape(label)}</div><div class="history-items">{"".join(links)}</div></section>'
        for label, links in groups.values()
    )
    no_match = _copy("sidebar.no_match", lang)
    return f'{sections}<p class="history-none" id="history-empty" hidden>{escape(no_match)}</p>'


def settings_view_html(base_dir: Path, lang: str = i18n.DEFAULT) -> str:
    info = config.asr_settings_info(base_dir, lang=lang)
    eff_base = escape(info["baseUrl"], quote=True)
    eff_model = escape(info["model"], quote=True)
    override_hidden = "" if info["overridden"] else " hidden"
    warn_hidden = "" if info["warning"] else " hidden"
    sel_zh = ' selected' if info["preset"] == "siliconflow" else ""
    sel_cus = ' selected' if info["preset"] == "custom" else ""
    preview_url = info["baseUrl"].rstrip("/") + "/audio/transcriptions"
    kb = round(len(asr.test_tone_audio()[0]) / 1024)

    def src_pair(src_id: str, value: str) -> str:
        return (
            f'<small>{_copy("settings.source_prefix", lang)}'
            f'<span class="src-val" id="{src_id}">{escape(value)}</span></small>'
        )

    return (
        f'<section id="settings-view" class="preferences" hidden aria-labelledby="settings-title">'
        f'<header class="settings-head"><button type="button" id="settings-back">{_copy("settings.back", lang)}</button></header>'
        f'<h1 id="settings-title">{_copy("settings.title", lang)}</h1>'
        '<div class="settings-card" id="settings-trans-pref-card">'
        f'<h3>{_copy("settings.trans_pref_section", lang)}</h3>'
        '<label class="cc-lang-label pref-select-row" for="settings-trans-lang">'
        f'<span>{_copy("settings.trans_pref_label", lang)}</span>'
        f'<select id="settings-trans-lang"><option value="en">{_copy("cc.lang_en", lang)}</option><option value="zh">{_copy("cc.lang_zh", lang)}</option></select></label>'
        f'<p class="hint">{_copy("settings.trans_pref_hint", lang)}</p>'
        f'<p class="hint pref-storage-note">{_copy("settings.trans_pref_storage_hint", lang)}</p>'
        '<p id="settings-trans-pref-status" class="cc-trans-status pref-status" role="status" aria-live="polite" hidden></p>'
        '</div>'
        f'<h2>{_copy("settings.asr_section", lang)}</h2>'
        f'<p class="hint">{_copy("settings.llm_note", lang)}</p>'
        f'<div class="settings-card">'
        f'<h3>{_copy("settings.effective_title", lang)}</h3>'
        '<dl class="settings-eff">'
        f'<div><dt>{_copy("settings.provider_name", lang)}</dt><dd id="asr-eff-provider">{escape(info["providerLabel"])}</dd></div>'
        f'<div><dt>{_copy("settings.base_label", lang)}</dt><dd id="asr-eff-base">{escape(info["baseUrl"])}</dd>'
        f'{src_pair("asr-eff-base-src", info["baseSource"])}</div>'
        f'<div><dt>{_copy("settings.model_label", lang)}</dt><dd id="asr-eff-model">{escape(info["model"])}</dd>'
        f'{src_pair("asr-eff-model-src", info["modelSource"])}</div>'
        f'<div><dt>{_copy("settings.key_label", lang)}</dt><dd id="asr-eff-key">{escape(info["keyMask"])}</dd>'
        f'{src_pair("asr-eff-key-src", info["keySource"])}</div>'
        "</dl>"
        f'<p id="asr-override-note" class="settings-warning"{override_hidden}>{_copy("settings.override_note", lang)}</p>'
        f'<p id="asr-config-warning" class="settings-status error"{warn_hidden}>{escape(info["warning"])}</p>'
        "</div>"
        f'<form id="asr-form" class="settings-card" data-effective-base="{eff_base}" '
        f'data-default-base="{escape(config.DEFAULT_PROVIDER.base_url, quote=True)}" '
        f'data-default-model="{escape(config.DEFAULT_PROVIDER.model, quote=True)}" data-timeout="{int(ASR_TEST_TIMEOUT)}" '
        f'data-seconds="{int(asr.TEST_AUDIO_SECONDS)}" data-kb="{kb}">'
        f'<label for="asr-preset">{_copy("settings.preset_label", lang)}</label>'
        f'<select id="asr-preset"><option value="siliconflow"{sel_zh}>{_copy("settings.preset_siliconflow", lang)}</option>'
        f'<option value="custom"{sel_cus}>{_copy("settings.preset_custom", lang)}</option></select>'
        f'<div class="settings-fields">'
        f'<label for="asr-base-url">{_copy("settings.base_label", lang)}</label>'
        f'<input id="asr-base-url" type="url" value="{eff_base}" autocomplete="off" spellcheck="false">'
        f'<label for="asr-model">{_copy("settings.model_label", lang)}</label>'
        f'<input id="asr-model" type="text" value="{eff_model}" autocomplete="off" spellcheck="false">'
        f'<label for="asr-api-key">{_copy("settings.key_label", lang)}</label>'
        f'<input id="asr-api-key" type="password" value="" placeholder="{_copy("js.settings_ph_keep_key", lang)}" autocomplete="new-password" spellcheck="false">'
        "</div>"
        '<div class="settings-actions">'
        f'<button type="button" id="asr-save" class="primary">{_copy("settings.save_btn", lang)}</button>'
        f'<button type="button" id="asr-test">{_copy("settings.test_btn", lang)}</button>'
        "</div>"
        f'<p id="asr-test-plan" class="settings-plan">{_copy("js.settings_test_plan", lang, url=escape(preview_url, quote=True), seconds=int(asr.TEST_AUDIO_SECONDS), kb=kb, model=escape(info["model"], quote=True))}</p>'
        f'<p class="settings-warning">{_copy("settings.storage_note", lang)}</p>'
        '<p id="asr-status" class="settings-status" role="status" aria-live="polite" hidden></p>'
        f'<p class="hint">{_copy("settings.precedence_note", lang)}</p>'
        "</form>" + _llm_settings_block(base_dir, lang) + "</section>"
    )


def _llm_settings_block(base_dir: Path, lang: str) -> str:
    info = config.llm_settings_info(base_dir, lang=lang)
    provider = config.llm_provider_for(info["api"], info["baseUrl"], info["model"])
    test_url = llm.endpoint(provider)
    kb_chars = len(llm.TEST_PROMPT)
    defaults_json = escape(json.dumps(info["defaults"], ensure_ascii=False), quote=True)
    sel_openai = ' selected' if info["api"] == "openai" else ""
    sel_anth = ' selected' if info["api"] == "anthropic" else ""
    override_hidden = "" if info["overridden"] else " hidden"
    warn_hidden = "" if info["warning"] else " hidden"

    def src_span(src_id: str, text: str) -> str:
        return (
            f'<small>{_copy("settings.source_prefix", lang)}'
            f'<span class="src-val" id="{src_id}">{escape(text)}</span></small>'
        )

    return (
        f'<h2 class="llm-section-head">{_copy("settings.llm_section", lang)}</h2>'
        f'<p class="hint">{_copy("settings.llm_card_hint", lang)}</p>'
        '<div class="settings-card">'
        f'<h3>{_copy("settings.effective_title", lang)}</h3>'
        '<dl class="settings-eff">'
        f'<div><dt>{_copy("settings.llm_api_label", lang)}</dt><dd id="llm-eff-api">{escape(info["apiLabel"])}</dd>'
        f'{src_span("llm-eff-api-src", info["apiSource"])}</div>'
        f'<div><dt>{_copy("settings.base_label", lang)}</dt><dd id="llm-eff-base">{escape(info["baseUrl"])}</dd>'
        f'{src_span("llm-eff-base-src", info["baseSource"])}</div>'
        f'<div><dt>{_copy("settings.model_label", lang)}</dt><dd id="llm-eff-model">{escape(info["model"])}</dd>'
        f'{src_span("llm-eff-model-src", info["modelSource"])}</div>'
        f'<div><dt>{_copy("settings.key_label", lang)}</dt><dd id="llm-eff-key">{escape(info["keyMask"])}</dd>'
        f'{src_span("llm-eff-key-src", info["keySource"])}</div>'
        '</dl>'
        f'<p id="llm-override-note" class="settings-warning"{override_hidden}>{_copy("settings.override_note", lang)}</p>'
        f'<p id="llm-config-warning" class="settings-status error"{warn_hidden}>{escape(info["warning"])}</p>'
        '</div>'
        f'<form id="llm-form" class="settings-card" data-effective-api="{info["api"]}" '
        f'data-effective-base="{escape(info["baseUrl"], quote=True)}" data-defaults="{defaults_json}" '
        f'data-timeout="{int(LLM_TEST_TIMEOUT)}" data-test-chars="{kb_chars}" data-max-tokens="{llm.TEST_MAX_TOKENS}">'
        f'<label for="llm-api">{_copy("settings.llm_api_label", lang)}</label>'
        f'<select id="llm-api"><option value="openai"{sel_openai}>{_copy("settings.llm_api_openai", lang)}</option>'
        f'<option value="anthropic"{sel_anth}>{_copy("settings.llm_api_anthropic", lang)}</option></select>'
        '<div class="settings-fields">'
        f'<label for="llm-base-url">{_copy("settings.base_label", lang)}</label>'
        f'<input id="llm-base-url" type="url" value="{escape(info["baseUrl"], quote=True)}" autocomplete="off" spellcheck="false">'
        f'<label for="llm-model">{_copy("settings.model_label", lang)}</label>'
        f'<input id="llm-model" type="text" value="{escape(info["model"], quote=True)}" autocomplete="off" spellcheck="false">'
        f'<label for="llm-api-key">{_copy("settings.key_label", lang)}</label>'
        f'<input id="llm-api-key" type="password" value="" placeholder="{_copy("js.llm_ph_keep_key", lang)}" autocomplete="new-password" spellcheck="false">'
        '</div>'
        '<div class="settings-actions">'
        f'<button type="button" id="llm-save" class="primary">{_copy("settings.llm_save_btn", lang)}</button>'
        f'<button type="button" id="llm-test">{_copy("settings.test_btn", lang)}</button>'
        '</div>'
        f'<p id="llm-test-plan" class="settings-plan">{_copy("js.llm_test_plan", lang, url=escape(test_url, quote=True), chars=kb_chars, model=escape(info["model"], quote=True), maxTokens=llm.TEST_MAX_TOKENS)}</p>'
        f'<p class="settings-warning">{_copy("settings.storage_note", lang)}</p>'
        '<p id="llm-status" class="settings-status" role="status" aria-live="polite" hidden></p>'
        f'<p class="hint">{_copy("settings.llm_fallback_note", lang)}</p>'
        '</form>'
    )


def _shell(
    title: str,
    body: str,
    lang: str = i18n.DEFAULT,
    nav_view: str = "notes",
    body_class: str = "",
    *,
    base_dir: Path | None = None,
    current_pid: str | None = None,
) -> str:
    chosen = i18n.resolve(lang)
    data = {"lang": chosen, "copy": i18n.client_copy(chosen)}
    if DESKTOP is not None:
        # 退出令牌只交给本机页面：服务只听 127.0.0.1，别的网站读不到这段脚本。
        data["quit"] = DESKTOP.token
    boot = json.dumps(data, ensure_ascii=False)
    active = {"notes": "", "recent": "", "all": ""}
    active[nav_view if nav_view in active else "notes"] = ' class="selected"'
    history = (
        '<div class="history-scroll"><nav class="history-nav" aria-label="'
        + _copy("sidebar.history_label", lang)
        + '">'
        + sidebar_history_html(base_dir, current_pid, lang)
        + "</nav></div>"
        if base_dir is not None
        else ""
    )
    search = (
        '<div class="sidebar-search">'
        f'<input type="search" id="history-query" placeholder="{_copy("index.search", lang)}" aria-label="{_copy("index.search", lang)}" autocomplete="off">'
        "<kbd>Ctrl K</kbd></div>"
        if base_dir is not None
        else ""
    )
    sidebar = (
        f'<aside class="sidebar" id="sidebar" aria-label="{_copy("nav.label", lang)}">'
        f'<div class="brand"><a href="/"><strong>{escape(i18n.BRAND)}</strong></a>'
        f'<button type="button" class="sidebar-toggle" aria-label="{_copy("js.sidebar_collapse", lang)}">‹</button></div>'
        f'<a class="import-link" href="/">＋ {_copy("nav.import", lang)}</a>'
        '<nav class="sidebar-nav">'
        f'<a{active["notes"]} href="/">{_copy("index.title", lang)}</a>'
        f'<a{active["recent"]} href="/?view=recent">{_copy("nav.recent", lang)}</a>'
        f'<a{active["all"]} href="/?view=all">{_copy("nav.videos", lang)}</a>'
        f'<a class="settings-link" id="open-settings" href="#settings">{_copy("nav.settings", lang)}</a>'
        f'</nav>{search}{history}</aside>'
    )
    settings_panel = settings_view_html(base_dir, lang) if base_dir is not None else ""
    return (
        f'<!doctype html><html lang="{ATTRS[chosen]}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)}</title><link rel=\"stylesheet\" href=\"/static/style.css\">"
        f'</head><body class="{escape(body_class)}">{sidebar}<div class="sidebar-shade" aria-hidden="true"></div>'
        f'<div class="app-main">{body}{settings_panel}</div>{import_dialog_html(chosen)}<script>window.NT={boot};</script>'
        '<script src="/static/app.js"></script></body></html>'
    )

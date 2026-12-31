"""帧记本地工作台。"""

from __future__ import annotations

import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import asr, config, i18n, jobs, llm, pipeline, translate, uploads
from .note import NOTE_FILE
from .storage import project_id
from .pages import index_html
from .project_page import page_html
from .web_http import LocalHandler, cookie_value
from .web_notes import BACKUP_FILE, TIMELINK, api_payload, download_name, note_version, read_note, record_project_open

MAX_NOTE = 200_000
_SAVE_LOCK = threading.Lock()
_SAVE_REVS: dict[str, int] = {}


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


class WorkbenchHandler(LocalHandler):
    def do_POST(self) -> None:  # noqa: N802 - 方法名由 BaseHTTPRequestHandler 规定
        self.lang = i18n.from_request(
            cookie_value(self.headers, i18n.COOKIE), self.headers.get("Accept-Language")
        )
        parts = [urllib.parse.unquote(p) for p in urllib.parse.urlparse(self.path).path.strip("/").split("/")]
        if parts[0] == "api" and len(parts) == 3 and parts[2] == "translate":
            return self._translate_captions(parts[1])
        match parts:
            case ["api", "settings", "asr" | "llm" as kind]:
                return self._settings(kind, test=False)
            case ["api", "settings", "asr" | "llm" as kind, "test"]:
                return self._settings(kind, test=True)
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
        captions = translate.load_caption_text(project, self.lang)
        provider, api_key, cfg_err = self._load_llm_for_translate()
        # 只为确认框提供非密钥信息：服务商标签、模型、地址、字数与目标语言；绝不含 api_key
        provider_label = config.provider_label(provider, self.lang) if provider is not None else self._copy("settings.source_none")
        model = provider.model if provider is not None else ""
        base_url = provider.base_url if provider is not None else ""
        self._json(
            {
                "ok": True,
                "target": target,
                "targetLabel": self._copy("cc.lang_en" if target == "en" else "cc.lang_zh"),
                "providerLabel": provider_label,
                "model": model,
                "baseUrl": base_url,
                "hasKey": bool(api_key),
                "configError": cfg_err or captions.error,
                "unitCount": len(captions.pairs),
                "charCount": captions.char_count,
                "bySentence": captions.by_sentence,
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
        captions = translate.load_caption_text(project, self.lang)
        if captions.error:
            return self._json({"ok": False, "kind": "config", "message": captions.error})
        try:
            reply = llm.chat(
                provider, api_key, translate.build_messages(captions.pairs, target),
                temperature=0.0, timeout=90.0, attempts=1, lang=self.lang,
            )
        except (llm.LlmError, ValueError, OSError) as exc:
            safe_err = str(exc).replace(api_key, "***")[:200]
            return self._json({"ok": False, "kind": "service", "message": self._copy("trans.err_service", error=safe_err)})
        expected_keys = [key for key, _ in captions.pairs]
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

    def _settings(self, kind: str, *, test: bool) -> None:
        payload = self._settings_payload()
        if payload is None:
            return
        try:
            provider, key = config.settings_candidate(self.root_dir, kind, payload, test=test, lang=self.lang)
        except ValueError as exc:
            return self._json({"ok": False, "kind": "config", "message": str(exc)})
        except OSError:
            return self._json({"ok": False, "kind": "io", "message": self._copy("settings.err_config")})

        is_llm = isinstance(provider, config.LlmProvider)
        if test:
            if is_llm:
                result = llm.test_connection(provider, key, timeout=llm.TEST_TIMEOUT, lang=self.lang)
            else:
                result = asr.test_connection(provider, key, timeout=asr.TEST_TIMEOUT, lang=self.lang)
            return self._json(result)

        try:
            config.save_settings(self.root_dir, provider, key)
        except (OSError, ValueError) as exc:
            return self._json(
                {"ok": False, "kind": "io", "message": self._copy("settings.save_failed", detail=str(exc)[:200])}
            )
        info = config.llm_settings_info if is_llm else config.asr_settings_info
        message = self._copy("settings.llm_saved_ok" if is_llm else "settings.saved_ok")
        self._json({"ok": True, "message": message, "config": info(self.root_dir, lang=self.lang)})

    def _upload(self) -> None:
        """视频按内容落在 uploads/<12位哈希>/<原文件名>，同一个文件重复传不会多占一份盘。"""
        name = uploads.safe_file_name(self.headers.get("X-File-Name"))
        suffix = Path(name).suffix.lower()
        if suffix not in uploads.UPLOAD_SUFFIXES:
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
        if length > uploads.MAX_UPLOAD:
            self.close_connection = True
            return self._text(413, self._copy("err.too_large", mb=uploads.MAX_UPLOAD // 1024 // 1024))
        try:
            target = uploads.receive(self.rfile, self.root_dir, name, length, self.lang)
        except uploads.UploadAborted as exc:
            self.close_connection = True
            return self._text(exc.status, str(exc))
        pid = project_id(target)
        try:
            job = REGISTRY.start(target, self.root_dir, ("import", "prepare"), lang=self.lang)
        except jobs.JobError as exc:
            return self._text(409, str(exc))
        self._json({"job": job.id, "project": pid, "name": name})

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
        base = payload.get("base")
        with _SAVE_LOCK:
            current = read_note(project)
            if isinstance(base, str) and base != note_version(current):
                return self._text(409, self._copy("err.note_conflict"))
            if not isinstance(base, str) and has_rev and rev < _SAVE_REVS.get(pid, -1):
                return self._json(
                    {"saved": len(text), "stamps": len(TIMELINK.findall(text)), "skipped": "stale", "version": note_version(current)}
                )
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
                "version": note_version(read_back),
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
                return self._page(index_html(self.root_dir, self.lang, view, desktop=DESKTOP))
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
                record_project_open(self.root_dir, parts[1])
                return self._page(page_html(
                    project, self.lang, last=REGISTRY.latest(project.root.name), desktop=DESKTOP,
                ))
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

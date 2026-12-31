"""本地 HTTP 请求解析、响应、媒体流和缩略图。"""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from . import i18n, tools
from .brand import APP_ICON
from .storage import VIDEO_SUBDIR, Project

PROJECT_ID = re.compile(r"^[0-9a-f]{12}$")
SERVABLE = {"playback.mp4": "video/mp4", "audio.wav": "audio/wav"}
STATIC = {
    "app.js": ("text/javascript", (
        "app.js", "jobs.js", "import-history.js", "index-search.js", "home-import.js", "import-errors.js", "editor.js", "format-export.js", "note-conflict.js", "settings.js", "captions.js",
    )),
    "style.css": ("text/css", ("controls.css", "style.css", "reader.css")),
}
WEB_DIR = Path(__file__).parent / "web"


def cookie_value(headers, name: str) -> str | None:
    for chunk in (headers.get("Cookie") or "").split(";"):
        key, _, value = chunk.strip().partition("=")
        if key == name:
            return value
    return None


class LocalHandler(BaseHTTPRequestHandler):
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

    def _set_lang(self, raw: str) -> None:
        """语言选择记在 cookie 里，刷新和换页都跟着走。"""
        lang = i18n.resolve(urllib.parse.unquote(raw))
        self._redirect(
            self._origin_page(),
            {"Set-Cookie": f"{i18n.COOKIE}={lang}; Path=/; Max-Age=31536000; SameSite=Lax"},
        )

    def _origin_page(self) -> str:
        """切完语言回到原来那一页。Referer 只借路径，且必须是本站自己有的两种页面。"""
        back = urllib.parse.urlparse(self.headers.get("Referer") or "")
        parts = [urllib.parse.unquote(part) for part in back.path.split("/")]
        if parts == ["", ""]:
            return "/?" + back.query if back.query in ("view=all", "view=recent") else "/"
        if len(parts) == 3 and parts[1] == "p" and PROJECT_ID.match(parts[2]):
            return f"/p/{parts[2]}"
        return "/"

    def _project(self, pid: str) -> Project | None:
        if not PROJECT_ID.match(pid):
            return None
        project = Project(self.root_dir / VIDEO_SUBDIR / pid)
        return project if project.source_file.is_file() else None

    def _static(self, name: str) -> None:
        if name == "app.svg":
            return self._send(200, "image/svg+xml", APP_ICON.encode(), extra={"Cache-Control": "no-store"})
        if name not in STATIC:
            return self._text(404, self._copy("err.static"))
        mime, parts = STATIC[name]
        body = b"\n".join((WEB_DIR / part).read_bytes() for part in parts)
        self._send(200, mime, body, extra={"Cache-Control": "no-store"})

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
            remaining = length
            while remaining:
                block = handle.read(min(remaining, 64 * 1024))
                if not block:
                    self.close_connection = True
                    break
                self.wfile.write(block)
                remaining -= len(block)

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

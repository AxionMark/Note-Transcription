"""本地工作台：标准库 HTTP 服务，把已经生成的产物摆进浏览器。见工单 #3。

只监听 127.0.0.1，只做读操作——工作台不接收上传，视频路径也不回给页面。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import urllib.parse
import uuid
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import jobs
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
PRECISION_TEXT = "跳转对齐到片段起点，一段大约 25 秒，不是逐字时间。"
SENTENCE_PRECISION = (
    "跳转对齐到句子起点，时间由本地按字数和静音点推算，一段里能落到具体某一句；"
    "没有句级结果时自动回到片段起点。"
)
MAX_NOTE = 200_000
BACKUP_FILE = "note.orig.md"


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


def serve(base_dir: Path, port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    """建好服务但不自己跑：命令行直接 serve_forever，测试另起线程。"""
    return ThreadingHTTPServer((host, port), make_handler(base_dir))


def make_handler(base_dir: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(WorkbenchHandler):
        root_dir = base_dir

    return Handler


# ---------------------------------------------------------------- 路由


REGISTRY = jobs.Registry()


class WorkbenchHandler(BaseHTTPRequestHandler):
    root_dir: Path
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass

    def do_POST(self) -> None:  # noqa: N802 - 方法名由 BaseHTTPRequestHandler 规定
        """两个写操作：收一个视频文件，或对已导入的项目启动一条本地流水线。"""
        parts = [urllib.parse.unquote(p) for p in urllib.parse.urlparse(self.path).path.strip("/").split("/")]
        if parts == ["upload"]:
            return self._upload()
        if len(parts) != 2:
            return self._text(404, "没有这个地址。")
        if parts[0] == "save":
            return self._save(parts[1])
        if parts[0] != "run":
            return self._text(404, "没有这个地址。")
        payload = self._body(jobs.MAX_BODY)
        if payload is None:
            return
        project = self._project(parts[1])
        if project is None:
            return self._text(404, "没有这个项目编号。")
        record = project.read_source() or {}
        video = (record.get("source") or {}).get("path")
        if not video:
            return self._text(409, "source.json 里没有源文件路径，重新导入一次。")
        step = str(payload.get("step", ""))
        try:
            job = REGISTRY.start(video, self.root_dir, step, bool(payload.get("force")))
        except jobs.JobError as exc:
            return self._text(409, str(exc))
        self._json({"job": job.id, "step": step})

    def _upload(self) -> None:
        """视频按内容落在 uploads/<12位哈希>/<原文件名>，同一个文件重复传不会多占一份盘。"""
        name = safe_file_name(self.headers.get("X-File-Name"))
        suffix = Path(name).suffix.lower()
        if suffix not in UPLOAD_SUFFIXES:
            return self._text(415, f"{suffix or '没有扩展名'} 不是能处理的媒体，支持 mp4、mov、mkv、webm、mp3、wav 这些。")
        try:
            length = int(self.headers.get("Content-Length") or "")
        except ValueError:
            length = 0
        if length <= 0:
            self.close_connection = True
            return self._text(411, "浏览器没给出文件大小，换 Chrome 或 Edge 再传一次。")
        if length > MAX_UPLOAD:
            self.close_connection = True
            return self._text(413, f"文件超过 {MAX_UPLOAD // 1024 // 1024} MB 上限，先剪短一些再传。")
        try:
            target = self._receive(name, suffix, length)
        except UploadAborted as exc:
            self.close_connection = True
            return self._text(exc.status, str(exc))
        pid = project_id(target)
        try:
            job = REGISTRY.start(target, self.root_dir, ("import", "prepare"))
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
                        raise UploadAborted(400, f"连接断了，只收到 {received} / {length} 字节，重新传一次。")
                    digest.update(block)
                    handle.write(block)
                    received += len(block)
            final = self.root_dir / UPLOAD_SUBDIR / digest.hexdigest()[:12] / name
            final.parent.mkdir(parents=True, exist_ok=True)
            if not final.is_file():
                os.replace(scratch, final)
            return final
        except OSError as exc:
            raise UploadAborted(500, f"写到磁盘失败：{exc}") from exc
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
            self._text(413, f"笔记太长了（上限 {limit // 1024} KB），先切成几段再存。")
            return None
        raw = self.rfile.read(length) if length else b"{}"
        try:
            parsed = json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._text(400, "请求体不是 JSON。")
            return None
        if not isinstance(parsed, dict):
            self._text(400, "请求体要是一个对象。")
            return None
        return parsed

    def _save(self, pid: str) -> None:
        """只写 note.md 这一个文件，路径由 12 位项目号算出来。"""
        project = self._project(pid)
        if project is None:
            return self._text(404, "没有这个项目编号。")
        payload = self._body(MAX_NOTE)
        if payload is None:
            return
        text = payload.get("text")
        if not isinstance(text, str):
            return self._text(400, "text 要是一段文本。")
        if len(text.encode("utf-8")) > MAX_NOTE:
            return self._text(413, f"笔记太长了（上限 {MAX_NOTE // 1024} KB）。")
        current = read_note(project)
        # 第一次保存前留一份机器生成的原文：笔记是花 key 的额度生成的，误清空了还能从目录里翻回来
        if current and not (project.root / BACKUP_FILE).is_file():
            project.write_text(BACKUP_FILE, current)
        project.write_text(NOTE_FILE, text)
        read_back = read_note(project)
        if read_back != text:
            return self._text(500, "写完读回来的内容不一致，笔记没存住。")
        self._json(
            {
                "saved": len(text),
                "stamps": len(TIMELINK.findall(text)),
                "backup": BACKUP_FILE if (project.root / BACKUP_FILE).is_file() else "",
            }
        )

    def _export(self, pid: str) -> None:
        project = self._project(pid)
        text = read_note(project) if project else ""
        if not text:
            return self._text(404, "还没有 note.md。先运行 nt note，或在页面上点「生成笔记」。")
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
        try:
            if path == "/":
                return self._page(index_html(self.root_dir))
            if path.startswith("/static/"):
                return self._static(path[len("/static/") :])
            parts = [urllib.parse.unquote(part) for part in path.strip("/").split("/")]
            if parts[0] in {"p", "api"} and len(parts) == 2:
                project = self._project(parts[1])
                if project is None:
                    return self._text(404, "没有这个项目编号。")
                if parts[0] == "api":
                    return self._json(api_payload(project))
                return self._page(page_html(project))
            if parts[0] == "job" and len(parts) == 2:
                job = REGISTRY.get(parts[1])
                if job is None:
                    return self._text(404, "没有这个任务，可能已经结束了。")
                return self._json(job.snapshot())
            if parts[0] == "export" and len(parts) == 2:
                return self._export(parts[1])
            if parts[0] == "media" and len(parts) == 3:
                return self._media(parts[1], parts[2])
            return self._text(404, "没有这个地址。")
        except BrokenPipeError:  # 浏览器提前断开，正常现象
            pass
        except OSError as exc:
            self._text(500, f"读取失败：{exc}")

    def _project(self, pid: str) -> Project | None:
        if not PROJECT_ID.match(pid):
            return None
        project = open_project_id(pid, self.root_dir)
        return project if project.source_file.is_file() else None

    def _static(self, name: str) -> None:
        if name not in STATIC:
            return self._text(404, "没有这个静态文件。")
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
            return self._text(404, "没有这个文件。")
        target = project.root / name
        if not target.is_file():
            return self._text(404, f"还没生成 {name}。先运行 nt prepare。")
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

    def _refuse_range(self, size: int) -> None:
        self.send_response(416)
        self.send_header("Content-Range", f"bytes */{size}")
        self.send_header("Content-Length", "0")
        self.end_headers()


# ---------------------------------------------------------------- 页面


def open_project_id(pid: str, base_dir: Path) -> Project:
    return Project(base_dir / VIDEO_SUBDIR / pid)


def index_html(base_dir: Path) -> str:
    rows = []
    for project in list_projects(base_dir):
        summary = summarize(project)
        if summary is None:
            continue
        rows.append(
            f'<li><a href="/p/{summary["id"]}"><b>{escape(summary["name"])}</b>'
            f'<span>{summary["duration_text"]}</span>'
            f'<em>{escape(summary["stage"])}</em></a></li>'
        )
    body = (
        f'<ul class="list">{"".join(rows)}</ul>'
        if rows
        else '<p class="empty">还没有笔记。把视频拖进上面的框，或点「选择文件」。</p>'
    )
    drop = (
        '<section class="drop" id="drop" tabindex="0" role="button">'
        "<b>把视频拖到这里</b>"
        "<span>只在本机转码与切片，不会传到任何远端。</span>"
        '<input type="file" id="pick" accept="video/*,audio/*,.mkv,.ts">'
        "</section>"
        '<output id="up" hidden></output>'
    )
    return _shell(
        "帧记 · 我的笔记",
        f'<main class="index"><h1>我的笔记</h1>{drop}{body}</main><script src="/static/app.js"></script>',
    )


def page_html(project: Project) -> str:
    summary = summarize(project)
    precision = api_payload(project)["precision"]
    note = ""
    if summary["note_html"]:
        note = summary["note_html"]
    elif summary["has_transcript"]:
        note = '<p class="empty">还没有 note.md。运行 <code>nt note "视频路径"</code> 生成。</p>'
    else:
        note = '<p class="empty">还没有 transcript.json。运行 <code>nt transcribe "视频路径"</code> 生成。</p>'
    head = (
        f'<header><a href="/">我的笔记</a><i>/</i><b>{escape(summary["name"])}</b>'
        f'<span>{summary["duration_text"]}</span></header>'
        '<div class="run"><div class="steps">'
        '<button data-step="prepare">准备素材</button>'
        '<button data-step="transcribe">转写</button>'
        '<button data-step="note">生成笔记</button>'
        '<label><input type="checkbox" id="force">覆盖已有结果</label>'
        "</div><p class=\"spend\">转写与生成笔记会调用云端服务，花你 key 的额度；准备素材只在本机跑 ffmpeg。</p>"
        '<output id="job" hidden></output></div>'
    )
    video = (
        '<video id="clip" controls playsinline preload="metadata" '
        f'src="/media/{summary["id"]}/playback.mp4"></video>'
        if summary["has_playback"]
        else '<p class="empty">还没有 playback.mp4。运行 <code>nt prepare "视频路径"</code> 生成。</p>'
    )
    if summary["note_source"]:
        tools = (
            '<div class="tools">'
            '<button id="edit">编辑笔记</button><button id="save" hidden>保存</button>'
            f'<a href="/export/{summary["id"]}">下载 Markdown</a>'
            '<button id="focus">专注模式</button>'
            "</div>"
            f'<textarea id="editor" hidden spellcheck="false">{escape(summary["note_source"])}</textarea>'
            '<p class="tip" hidden id="tip">保存只改 note.md，第一次保存会把原文留成 '
            f'<code>{BACKUP_FILE}</code>。时间标记写成 <code>[00:18](#s-7)</code>（句子）或 '
            "<code>[00:18](#seg-2)</code>（片段）这样才会变成能点的按钮。</p>"
        )
    else:
        tools = ""
    return _shell(
        f'{summary["name"]} · 帧记',
        f"{head}<main class=\"split\"><section class=\"player\">{video}"
        '<details id="source"><summary>转写原文</summary>'
        f'<div class="find"><input id="query" type="search" placeholder="在原文里找关键词" autocomplete="off">'
        f'<span id="hits"></span></div>'
        f'<p class="hint">{precision}</p>'
        '<ol id="lines"></ol>'
        "</details>"
        f"</section><section class=\"note\">{tools}<div id=\"view\">{note}</div></section></main>"
        "<script src=\"/static/app.js\"></script>",
    )


def api_payload(project: Project) -> dict:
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
                    }
                )
    return {
        "id": project.root.name,
        "segments": segments,
        "sentences": sentences,
        "precision": SENTENCE_PRECISION if sentences else PRECISION_TEXT,
    }


def summarize(project: Project) -> dict:
    record = project.read_source() or {}
    media = record.get("media") or {}
    source = record.get("source") or {}
    artifacts = record.get("artifacts") or {}
    seconds = media.get("duration_seconds")
    note_text = read_note(project)
    return {
        "id": project.root.name,
        "name": source.get("file_name") or project.root.name,
        "duration_text": clock_text(seconds),
        "seconds": seconds,
        "has_playback": (project.root / "playback.mp4").is_file(),
        "has_transcript": (project.root / TRANSCRIPT_FILE).is_file(),
        "note_html": markdown_html(note_text) if note_text else "",
        "note_source": note_text,
        "stage": stage(artifacts, bool(note_text)),
    }


def stage(artifacts: dict, has_note: bool) -> str:
    if has_note:
        return "已生成笔记"
    if artifacts.get("transcript"):
        return "已转写，未生成笔记"
    if artifacts.get("audio"):
        return "已准备素材，未转写"
    return "仅导入"


def clock_text(seconds) -> str:
    return "时长未知" if seconds is None else format_clock(float(seconds))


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


def _shell(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>{escape(title)}</title><link rel=\"stylesheet\" href=\"/static/style.css\">"
        f"</head><body>{body}</body></html>"
    )

"""项目摘要、笔记渲染、导出与历史记录。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import datetime
from html import escape
from pathlib import Path

from . import i18n
from .note import NOTE_FILE, format_clock
from .storage import TRANSCRIPT_FILE, Project, list_projects
from .i18n import t as _copy
from .uploads import safe_file_name

BACKUP_FILE = "note.orig.md"
RECENT_FILE = "recent.json"
_RECENT_LOCK = threading.Lock()


def record_project_open(base_dir: Path, pid: str) -> None:
    """记录一次实际打开项目：最近打开的排最前、去重并落盘，重启后仍保持顺序（工单 #43）。"""
    with _RECENT_LOCK:
        path = base_dir / RECENT_FILE
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
        except (ValueError, OSError):
            raw = []
        ids = [x for x in raw if isinstance(x, str) and x != pid] if isinstance(raw, list) else []
        ids.insert(0, pid)
        try:
            base_dir.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(ids[:50], ensure_ascii=False) + "\n", encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass


def recent_project_ids(base_dir: Path) -> list[str]:
    path = base_dir / RECENT_FILE
    try:
        raw = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    except (ValueError, OSError):
        return []
    return [x for x in raw if isinstance(x, str)] if isinstance(raw, list) else []


def download_name(project: Project) -> str:
    """导出文件跟着视频名，用户不用记项目编号。"""
    record = project.read_source() or {}
    stem = Path((record.get("source") or {}).get("file_name") or project.root.name).stem
    return f"{safe_file_name(stem)}.md"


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


def _project_info(project: Project, record: dict, note_text: str, lang: str) -> dict:
    media = record.get("media") or {}
    source = record.get("source") or {}
    artifacts = record.get("artifacts") or {}
    seconds = media.get("duration_seconds")
    return {
        "id": project.root.name,
        "name": source.get("file_name") or project.root.name,
        "title": note_title(note_text),
        "duration_text": clock_text(seconds, lang),
        "seconds": seconds,
        "has_playback": (project.root / "playback.mp4").is_file(),
        "has_note": bool(note_text),
        "stage": stage(artifacts, bool(note_text), lang),
    }


def summarize(project: Project, lang: str = i18n.DEFAULT) -> dict:
    note_text = read_note(project)
    return {
        **_project_info(project, project.read_source() or {}, note_text, lang),
        "has_transcript": (project.root / TRANSCRIPT_FILE).is_file(),
        "note_html": markdown_html(note_text) if note_text else "",
        "note_source": note_text,
        "note_version": note_version(note_text),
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


def note_version(text: str) -> str:
    """笔记正文的乐观锁版本：内容变了哈希就变，不依赖客户端时钟先后。"""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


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


def history_entries(base_dir: Path, lang: str) -> list[dict]:
    entries = []
    for project in list_projects(base_dir):
        record = project.read_source()
        if record is None:
            continue
        entries.append({
            **_project_info(project, record, read_note(project), lang),
            "created": project_local_dt(project, record),
            "modified": project.root.stat().st_mtime,
        })
    return sorted(entries, key=lambda item: item["created"], reverse=True)


def sidebar_history_html(entries: list[dict], current_pid: str | None, lang: str) -> str:
    if not entries:
        return f'<p class="history-none">{escape(_copy("sidebar.empty", lang))}</p>'

    groups: dict[tuple, tuple[str, list[str]]] = {}
    for item in entries:
        pid = item["id"]
        file_name = item["name"]
        title = item["title"] or file_name
        key, label = history_group_label(item["created"], lang)
        selected = pid == current_pid
        fallback = '<span class="thumb-fallback" aria-hidden="true">▶</span>'
        img = f'<img src="/thumb/{pid}" alt="" loading="lazy">' if item["has_playback"] else ""
        cls = "history-item selected" if selected else "history-item"
        current = ' aria-current="page"' if selected else ""
        search_key = f"{title} {file_name}".lower()
        link = (
            f'<a class="{cls}" href="/p/{pid}"{current} data-search="{escape(search_key)}" title="{escape(title)}">'
            f'<span class="history-thumb">{fallback}{img}</span>'
            f'<span class="history-meta"><b>{escape(title)}</b><small>{escape(item["duration_text"])}</small></span>'
            "</a>"
        )
        groups.setdefault(key, (label, []))[1].append(link)

    sections = "".join(
        f'<section class="history-group"><div class="history-date">{escape(label)}</div><div class="history-items">{"".join(links)}</div></section>'
        for label, links in groups.values()
    )
    no_match = _copy("sidebar.no_match", lang)
    return f'{sections}<p class="history-none" id="history-empty" hidden>{escape(no_match)}</p>'

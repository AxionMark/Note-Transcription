"""工作台首页、导入对话框和共享页面框架。"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

from . import i18n, tools, uploads
from .storage import list_projects
from .i18n import t as _copy
from .settings_page import settings_view_html
from .web_notes import recent_project_ids, sidebar_history_html, summarize

ATTRS = {"zh": "zh-CN", "en": "en"}


def index_html(base_dir: Path, lang: str = i18n.DEFAULT, view: str = "notes", *, desktop=None) -> str:
    projects = sorted(list_projects(base_dir), key=lambda item: item.root.stat().st_mtime, reverse=True)
    rank = {pid: index for index, pid in enumerate(recent_project_ids(base_dir))}
    projects.sort(key=lambda item: (0, rank[item.root.name]) if item.root.name in rank else (1, 0))
    if view == "recent":
        projects = projects[:5]
    rows = []
    for project in projects:
        summary = summarize(project, lang)
        if summary is None:
            continue
        keywords = f"{summary['title']} {summary['name']}".strip().lower()
        status_class = ' class="ready"' if summary["note_source"] else ""
        rows.append(
            f'<li data-name="{escape(summary["name"], quote=True)}" data-keywords="{escape(keywords, quote=True)}">'
            f'<a href="/p/{summary["id"]}"><b>{escape(summary["name"])}</b>'
            f'<span>{summary["duration_text"]}</span>'
            f'<em{status_class}>{escape(summary["stage"])}</em></a></li>'
        )
    no_match = f'<p class="empty" id="index-no-match" hidden>{escape(_copy("sidebar.no_match", lang))}</p>' if rows else ""
    body = (
        f'<ul class="list" id="index-list">{"".join(rows)}</ul>{no_match}' 
        if rows
        else f'<section class="drop index-empty-drop" id="index-drop" tabindex="0" role="button" aria-label="{_copy("nav.import", lang)}">'
        f'<b>{_copy("index.drop", lang)}</b>'
        f'<span>{_copy("import.choose_hint", lang)}</span>'
        f'<button type="button" class="primary index-choose-btn" data-inline-choose>{_copy("index.choose_file", lang)}</button>'
        "</section>"
        f'<p class="empty">{_copy("index.empty", lang)}</p>'
    )
    return shell(
        _copy("title.index", lang),
        f'<main class="index"><div class="index-top">'
        f'<button type="button" class="sidebar-open" aria-controls="sidebar" aria-expanded="false" aria-label="{_copy("js.sidebar_expand", lang)}">☰</button>'
        f'<h1>{_copy("index.title", lang)}</h1>'
        f"{lang_link(lang)}{_desk_quit(lang, desktop)}</div>{_desk_banner(lang, desktop)}{body}</main>",
        lang,
        desktop=desktop,
        nav_view=view,
        body_class="index-page",
        base_dir=base_dir,
    )


def import_dialog_html(lang: str) -> str:
    formats = ", ".join(suffix.lstrip(".").upper() for suffix in sorted(uploads.UPLOAD_SUFFIXES))
    accept = ",".join(sorted(uploads.UPLOAD_SUFFIXES))
    close_label = _copy("import.close", lang)
    mb = uploads.MAX_UPLOAD // 1024 // 1024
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


def _desk_quit(lang: str, desktop) -> str:
    """只有桌面入口起的服务才有退出按钮，`nt serve` 那扇还是靠 Ctrl + C。"""
    if desktop is None:
        return ""
    return f'<button type="button" class="quit" id="quit">{_copy("desk.quit", lang)}</button>'


def _desk_banner(lang: str, desktop) -> str:
    """桌面用户不会去跑 doctor，ffmpeg 缺失得在页面上说清楚放哪儿。"""
    if desktop is None or tools.which("ffmpeg"):
        return ""
    folder = escape(str(Path(desktop.base_dir) / tools.TOOL_SUBDIR))
    return f'<p class="warn">{_copy("desk.no_ffmpeg", lang, dir=folder)}</p>'


def lang_link(lang: str) -> str:
    """切换链接永远指向另一种语言，产品名不翻。"""
    other = "en" if lang == "zh" else "zh"
    return f'<a class="lang" href="/lang/{other}" rel="nofollow">{_copy("lang.link", lang)}</a>'


def shell(
    title: str,
    body: str,
    lang: str = i18n.DEFAULT,
    nav_view: str = "notes",
    body_class: str = "",
    *,
    base_dir: Path | None = None,
    current_pid: str | None = None,
    desktop=None,
) -> str:
    chosen = i18n.resolve(lang)
    data = {"lang": chosen, "copy": i18n.client_copy(chosen)}
    if desktop is not None:
        # 退出令牌只交给本机页面：服务只听 127.0.0.1，别的网站读不到这段脚本。
        data["quit"] = desktop.token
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
        '<link rel="icon" type="image/svg+xml" href="/static/app.svg">'
        f"<title>{escape(title)}</title><link rel=\"stylesheet\" href=\"/static/style.css\">"
        f'</head><body class="{escape(body_class)}">{sidebar}<div class="sidebar-shade" aria-hidden="true"></div>'
        f'<div class="app-main">{body}{settings_panel}</div>{import_dialog_html(chosen)}<script>window.NT={boot};</script>'
        '<script src="/static/app.js"></script></body></html>'
    )

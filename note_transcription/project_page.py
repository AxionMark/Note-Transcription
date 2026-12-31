"""项目阅读页、处理步骤和任务进度。"""

from __future__ import annotations

from html import escape

from . import i18n, jobs
from .note import NOTE_FILE
from .storage import TRANSCRIPT_FILE, Project
from .i18n import t as _copy
from .pages import lang_link, shell
from .web_notes import BACKUP_FILE, api_payload, clock_text, download_name, summarize


def page_html(project: Project, lang: str, *, last: jobs.Job | None, desktop) -> str:
    summary = summarize(project, lang)
    api_data = api_payload(project, lang)
    precision = api_data["precision"]
    has_caption = bool(api_data["segments"] or api_data["sentences"])
    export_name = escape(download_name(project), quote=True)
    header_export = (
        f'<a class="header-export" href="/export/{summary["id"]}" data-filename="{export_name}">{_copy("tools.export", lang)}</a>'
        if summary["note_source"] else ""
    )
    note_exists = (project.root / NOTE_FILE).is_file()
    note = ""
    if summary["note_html"]:
        note = summary["note_html"]
    elif note_exists:
        note = "<p><br></p>"
    elif summary["has_transcript"]:
        note = f'<p class="empty">{_copy("project.empty_note", lang)}</p>'
    else:
        note = f'<p class="empty">{_copy("project.empty_transcript", lang)}</p>'
    conflict_bar = (
        f'<div id="conflict-bar" class="conflict-bar" role="status" hidden>'
        f'<p class="conflict-text"><strong>{_copy("conflict.title", lang)}</strong>'
        f'<span>{_copy("conflict.message", lang)}</span></p>'
        f'<div class="conflict-actions">'
        f'<button type="button" id="conflict-copy">{_copy("tools.copy", lang)}</button>'
        f'<button type="button" id="conflict-download">{_copy("tools.export", lang)}</button>'
        f'<button type="button" id="conflict-reload">{_copy("conflict.reload", lang)}</button>'
        "</div></div>"
        if note_exists else ""
    )
    reload_dialog = (
        f'<dialog id="conflict-reload-dialog" aria-labelledby="conflict-reload-title">'
        f'<h2 id="conflict-reload-title">{_copy("conflict.reload_title", lang)}</h2>'
        f'<p>{_copy("conflict.reload_message", lang)}</p><div class="dialog-actions">'
        f'<button type="button" id="conflict-reload-cancel">{_copy("js.spend_cancel", lang)}</button>'
        f'<button type="button" id="conflict-reload-confirm" class="danger-btn">{_copy("conflict.reload_confirm", lang)}</button>'
        "</div></dialog>"
        if note_exists else ""
    )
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
    no_audio = (project.read_source() or {}).get("media", {}).get("has_audio") is False
    head = (
        f'<header><button type="button" class="sidebar-open" aria-controls="sidebar" aria-expanded="false" aria-label="{_copy("js.sidebar_expand", lang)}">☰</button>'
        f'<a href="/">{_copy("index.title", lang)}</a><i>/</i><b>{escape(summary["name"])}</b>'
        f'<span>{summary["duration_text"]}</span>{header_export}{lang_link(lang)}</header>'
        f'<details class="run" id="process-tools"{" open" if tools_open else ""}>'
        f'<summary id="tools-summary"><span class="tools-entry">{entry_label}</span>'
        f'<span id="job-compact" role="status" aria-live="polite">{escape(compact_text)}</span></summary>'
        f'<div class="run-body"><div class="next-step-head"><p id="next-step-hint" class="next-step-hint">{escape(next_hint)}</p>'
        f'<button type="button" class="change-video" data-open-import{" hidden" if not no_audio else ""}>{_copy("guide.reselect_video", lang)}</button></div><div class="steps">'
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
    if note_exists:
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
    return shell(
        f'{summary["name"]} · {i18n.BRAND}',
        f'{head}<main class="split"><section class="player">{video}'
        f'<details id="source"><summary>{_copy("project.source", lang)}</summary>'
        f'<div class="find"><input id="query" type="search" aria-label="{_copy("project.find", lang)}" placeholder="{_copy("project.find", lang)}" autocomplete="off">'
        f'<span id="hits" aria-live="polite"></span><button id="follow" type="button" aria-pressed="true">{_copy("js.follow_on", lang)}</button></div>'
        f'<p class="hint">{precision}</p>'
        '<ol id="lines"></ol>'
        f'<p class="hint transcript-empty" id="transcript-empty" hidden>{_copy("project.no_transcript_match", lang)}</p>'
        "</details>"
        f'</section><section class="note" data-note-version="{summary["note_version"]}" data-note-exists="{1 if note_exists else 0}"><p id="note-error" class="note-error" role="alert" hidden></p>{conflict_bar}{tools}'
        f'<div class="note-tabs" role="tablist" aria-label="{_copy("note_tabs.label", lang)}">'
        f'<button type="button" class="note-tab" id="tab-note" role="tab" aria-selected="true" aria-controls="view">{_copy("note_tabs.note", lang)}</button>'
        f'<button type="button" class="note-tab" id="tab-outline" role="tab" aria-selected="false" aria-controls="outline-panel">{_copy("note_tabs.outline", lang)}</button>'
        f'</div><div id="note-project-title" class="note-project-title" role="heading" aria-level="1">{escape(summary["name"])}</div><div id="view">{note}</div>'
        f'<div id="outline-panel" class="outline-panel" role="tabpanel" aria-labelledby="tab-outline" hidden></div></section></main>'
        f"{spend_dialog}{trans_dialog}{reload_dialog}"
        f'<dialog id="leave-dialog" aria-labelledby="leave-title"><h2 id="leave-title">{_copy("leave.title", lang)}</h2>'
        f'<p>{_copy("leave.message", lang)}</p><div class="dialog-actions">'
        f'<button type="button" id="leave-stay">{_copy("leave.stay", lang)}</button>'
        f'<button type="button" id="leave-go" class="danger-btn">{_copy("leave.go", lang)}</button>'
        f"</div></dialog>",
        lang,
        body_class="reader-page",
        base_dir=project.root.parent.parent,
        current_pid=summary["id"],
        desktop=desktop,
    )


def step_guide_html(project: Project, note_exists: bool, lang: str) -> tuple[str, str, str]:
    record = project.read_source() or {}
    artifacts = record.get("artifacts") or {}
    has_audio = bool(artifacts.get("audio"))
    no_audio_track = (record.get("media") or {}).get("has_audio") is False
    has_transcript = (project.root / TRANSCRIPT_FILE).is_file()
    if no_audio_track:
        next_step, next_hint = "", _copy("guide.no_audio_track", lang)
    elif not has_audio:
        next_step, next_hint = "prepare", _copy("guide.next_prepare", lang)
    elif not has_transcript:
        next_step, next_hint = "transcribe", _copy("guide.next_transcribe", lang)
    elif not note_exists:
        next_step, next_hint = "note", _copy("guide.next_note", lang)
    else:
        next_step, next_hint = "", _copy("guide.all_done", lang)

    spec = [
        ("prepare", False, "step.prepare", "guide.why_prepare", "guide.why_prepare"),
        ("transcribe", not has_audio, "step.transcribe", "guide.next_why_transcribe", "guide.no_audio_why" if no_audio_track else "guide.why_need_audio"),
        ("note", not has_transcript, "step.note", "guide.next_why_note", "guide.why_need_transcript"),
    ]
    buttons: list[str] = []
    items: list[str] = []
    for name, blocked, label_key, next_why, blocked_why in spec:
        done = (bool(artifacts.get("playback")) or has_audio) if name == "prepare" else has_transcript if name == "transcribe" else note_exists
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

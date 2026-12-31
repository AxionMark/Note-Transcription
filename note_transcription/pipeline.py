"""本地视频的导入、准备素材、转写和笔记生成。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import llm
from .config import (
    LlmProvider,
    describe_key,
    describe_key_search,
    find_api_key,
    load_llm_provider,
    load_provider,
    provider_label,
)
from .i18n import DEFAULT, t
from .note import NOTE_FILE, NoteError, format_clock, generate as generate_note, load_units
from .probe import ProbeError, probe
from .storage import TRANSCRIPT_FILE, Project, build_record, now_stamp, open_project
from .transcode import TranscodeError, artifacts_exist, prepare
from .transcribe import Chunk, Plan, TranscribeError, build_plan, cached_indices
from .transcribe import run as run_transcribe

NOTE_BACKUP = "note.prev.md"


class UserError(Exception):
    """用户可以自己修正的错误。kind 用于界面区分可解释的特定失败（如视频不可读）。"""

    def __init__(self, message: str, kind: str = "") -> None:
        super().__init__(message)
        self.kind = kind


Reporter = Callable[[str], None]


def preview(
    step: str,
    video: str | Path,
    base_dir: Path,
    *,
    force: bool = False,
    lang: str = DEFAULT,
) -> dict:
    """只读估算云步骤会发送什么和多少用量，不查 key、不联网、不建任务。"""
    video_path = _resolve_video(video, lang)
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(t("err.not_imported", lang, video=video_path))

    if step == "transcribe":
        if not (record.get("artifacts") or {}).get("audio"):
            raise UserError(t("err.no_audio_ready", lang, video=video_path))
        try:
            provider = load_provider(base_dir, lang=lang)
            plan = build_plan(project, provider, lang)
        except ValueError as exc:
            raise UserError(str(exc)) from exc
        except TranscribeError as exc:
            raise UserError(str(exc)) from exc
        cached = cached_indices(project, provider, plan, force=force, lang=lang)
        upload_seconds = sum(chunk.duration for chunk in plan.chunks if chunk.index not in cached)
        return {
            "step": "transcribe",
            "force": force,
            "label": provider_label(provider, lang),
            "model": provider.model,
            "url": f"{provider.base_url}/audio/transcriptions",
            "duration": round(plan.duration, 1),
            "total": len(plan.chunks),
            "cached": len(cached),
            "upload": len(plan.chunks) - len(cached),
            "size": format_size(int(upload_seconds * plan.fmt.bytes_per_second)),
            "fmt": plan.fmt.name,
        }

    if step == "note":
        note_file = project.root / NOTE_FILE
        note_exists = note_file.is_file()
        if not (project.root / TRANSCRIPT_FILE).is_file():
            raise UserError(t("err.no_transcript", lang, video=video_path))
        try:
            provider = load_llm_provider(base_dir, lang=lang)
        except ValueError as exc:
            raise UserError(str(exc)) from exc
        try:
            level, chosen = load_units(project, lang)
        except NoteError as exc:
            raise UserError(str(exc)) from exc
        return {
            "step": "note",
            "force": force,
            "label": provider_label(provider, lang),
            "model": provider.model,
            "url": llm.endpoint(provider),
            "level": level,
            "count": len(chosen),
            "chars": sum(len(unit["text"]) for unit in chosen),
            "note_exists": note_exists,
            "backup": NOTE_BACKUP,
        }

    raise UserError(t("pl.unknown_step", lang, step=step))


def run(
    step: str,
    video: str | Path,
    base_dir: Path,
    report: Reporter,
    *,
    force: bool = False,
    dry_run: bool = False,
    progress: Reporter | None = None,
    lang: str = DEFAULT,
) -> None:
    """执行一个处理步骤，把提示和片段进度交给本次调用的接收方。"""
    video_path = _resolve_video(video, lang)
    match step:
        case "import":
            _import(video_path, base_dir, report, lang)
        case "prepare":
            _prepare(video_path, base_dir, report, force, lang)
        case "transcribe":
            _transcribe(video_path, base_dir, report, force, dry_run, progress or report, lang)
        case "note":
            _note(video_path, base_dir, report, force, dry_run, lang)
        case _:
            raise ValueError(t("pl.unknown_step", lang, step=step))


def format_duration(seconds: float | None, lang: str = DEFAULT) -> str:
    return t("pl.unknown", lang) if seconds is None else format_clock(seconds)


def _resolve_video(raw: str | Path, lang: str = DEFAULT) -> Path:
    path = Path(raw).expanduser()
    if not path.exists():
        raise UserError(t("err.file_missing", lang, path=path))
    path = path.resolve()
    if not path.is_file():
        raise UserError(t("err.not_file", lang, path=path))
    return path


def _import(video_path: Path, base_dir: Path, report: Reporter, lang: str) -> None:
    try:
        info = probe(video_path, lang=lang)
    except ProbeError as exc:
        raise UserError(str(exc), kind="unreadable_video") from exc

    project: Project = open_project(video_path, base_dir)
    existing = project.read_source()
    if existing is None and project.root.exists() and any(project.root.iterdir()):
        raise UserError(t("err.no_source", lang, root=project.root))

    stat = video_path.stat()
    record = build_record(video_path, info, stat, project.root, existing)
    project.write_source(record)

    if project.read_source() != record:
        raise UserError(t("err.mismatch", lang, file=project.source_file))

    media = record["media"]
    artifacts = record.get("artifacts") or {}
    prepared = [entry["file"] for entry in (artifacts.get("playback"), artifacts.get("audio")) if entry]
    report(t("pl.reimported" if existing else "pl.imported", lang, name=video_path.name))
    report(t("pl.id", lang, id=record["id"]))
    report(t("pl.duration", lang, value=format_duration(media["duration_seconds"], lang)))
    if media["width"] and media["height"]:
        report(
            t(
                "pl.frame",
                lang,
                w=media["width"],
                h=media["height"],
                codec=media["video_codec"],
            )
        )
    else:
        report(t("pl.frame_none", lang, codec=media["video_codec"]))
    report(t("pl.sound", lang, codec=media["audio_codec"] or t("pl.none", lang)))
    report(t("pl.artifacts", lang, files=", ".join(prepared)) if prepared else t("pl.artifacts_none", lang))
    report(t("pl.record", lang, path=project.source_file))
    report(t("pl.readback", lang))
    if not media["has_audio"]:
        report(t("pl.no_audio", lang))


def _prepare(video_path: Path, base_dir: Path, report: Reporter, force: bool, lang: str) -> None:
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(t("err.not_imported", lang, video=video_path))

    if not force and artifacts_exist(record, project.root):
        report(t("pl.skip_prepare", lang))
        report(t("pl.dir", lang, root=project.root))
        return

    try:
        info = probe(video_path, lang=lang)
    except ProbeError as exc:
        raise UserError(str(exc), kind="unreadable_video") from exc

    report(t("pl.preparing", lang, name=video_path.name))
    try:
        prepared = prepare(video_path, project.root, info, lang)
    except TranscodeError as exc:
        raise UserError(t("err.transcode", lang, exc=exc)) from exc

    playback = prepared.playback
    record = build_record(video_path, info, video_path.stat(), project.root, record)
    record["artifacts"] = {"playback": playback, "audio": prepared.audio}
    project.write_source(record)
    if project.read_source() != record:
        raise UserError(t("err.mismatch", lang, file=project.source_file))

    report(t("pl.prepared", lang, name=video_path.name, secs=prepared.elapsed_seconds))
    report(
        t(
            "pl.playback",
            lang,
            file=playback["file"],
            size=format_size(playback["size_bytes"]),
            vmode=playback["video_mode"],
            amode=playback["audio_mode"] or t("pl.none", lang),
        )
    )
    if prepared.audio:
        report(
            t(
                "pl.audio",
                lang,
                file=prepared.audio["file"],
                size=format_size(prepared.audio["size_bytes"]),
                rate=prepared.audio["sample_rate"],
            )
        )
    else:
        report(t("pl.audio_none", lang))
    report(t("pl.dir", lang, root=project.root))


def _report_plan(provider, plan: Plan, report: Reporter, lang: str) -> None:
    seconds = sum(chunk.duration for chunk in plan.chunks)
    report(t("pl.provider", lang, label=provider_label(provider, lang), model=provider.model))
    report(t("pl.upload_to", lang, url=f"{provider.base_url}/audio/transcriptions"))
    report(
        t(
            "pl.audio_file",
            lang,
            file=plan.audio.name,
            duration=format_duration(plan.duration, lang),
            size=format_size(plan.audio.stat().st_size),
        )
    )
    report(
        t(
            "pl.chunks",
            lang,
            count=len(plan.chunks),
            avg=f"{seconds / len(plan.chunks):.1f}",
        )
    )
    report(
        t(
            "pl.estimate",
            lang,
            size=format_size(int(seconds * plan.fmt.bytes_per_second)),
            describe=plan.fmt.describe,
        )
    )
    edges = " → ".join(f"{chunk.end:.1f}" for chunk in plan.chunks[:6])
    if len(plan.chunks) > 6:
        edges += " → …"
    report(t("pl.cuts", lang, edges=edges))


def _transcribe(
    video_path: Path,
    base_dir: Path,
    report: Reporter,
    force: bool,
    dry_run: bool,
    progress: Reporter,
    lang: str,
) -> None:
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(t("err.not_imported", lang, video=video_path))
    if not (record.get("artifacts") or {}).get("audio"):
        raise UserError(t("err.no_audio_ready", lang, video=video_path))

    provider = load_provider(base_dir, lang=lang)
    report(t("pl.transcribing", lang, name=video_path.name))
    try:
        if dry_run:
            _report_plan(provider, build_plan(project, provider, lang), report, lang)
            report(t("pl.dry_run", lang))
            return
        api_key, key_source = find_api_key(provider, base_dir, lang=lang)
        if api_key is None:
            where = (
                t("pl.create_at", lang, page=provider.key_page)
                if provider.key_page
                else t("pl.create_generic", lang)
            )
            raise UserError(
                t(
                    "pl.no_asr_key",
                    lang,
                    search=describe_key_search(provider, base_dir, lang=lang),
                    env=base_dir / ".env",
                    name=provider.key_names[0],
                    where=where,
                )
            )

        def announce(plan: Plan) -> None:
            _report_plan(provider, plan, report, lang)
            report(t("pl.key", lang, desc=describe_key(api_key, lang), src=key_source) + "\n")

        def report_chunk(finished: int, total: int, chunk: Chunk, from_cache: bool) -> None:
            mark = t("pl.from_cache" if from_cache else "pl.uploaded", lang)
            progress(t("pl.progress", lang, done=finished, total=total, index=chunk.index, mark=f"{mark:<6}"))

        result = run_transcribe(
            project,
            provider,
            api_key,
            force=force,
            on_progress=report_chunk,
            on_plan=announce,
            lang=lang,
        )
    except TranscribeError as exc:
        report("")
        raise UserError(str(exc)) from exc

    stats = result.stats
    transcript = project.root / TRANSCRIPT_FILE
    record["updated_at"] = now_stamp()
    record.setdefault("artifacts", {})[
        "transcript"
    ] = {
        "file": TRANSCRIPT_FILE,
        "size_bytes": transcript.stat().st_size,
        "segments": stats.total,
        "model": provider.model,
        "transcribed_at": now_stamp(),
    }
    project.write_source(record)

    report(t("pl.transcribed", lang, name=video_path.name, secs=stats.elapsed_seconds))
    report(
        t(
            "pl.segments",
            lang,
            total=stats.total,
            up=stats.uploaded,
            cached=stats.cached,
            empty=stats.empty,
        )
    )
    report(t("pl.sent", lang, size=format_size(stats.bytes_sent)))
    report(t("pl.file", lang, path=transcript, size=format_size(transcript.stat().st_size)))
    first = next((segment["text"] for segment in result.segments if segment["text"]), "")
    report(t("pl.head", lang, text=first[:36] if first else t("pl.head_none", lang)))


def _report_note_plan(
    provider: LlmProvider, level: str, chosen: list[dict], report: Reporter, lang: str
) -> None:
    chars = sum(len(unit["text"]) for unit in chosen)
    report(t("pl.provider", lang, label=provider_label(provider, lang), model=provider.model))
    report(t("pl.send_to", lang, url=llm.endpoint(provider)))
    report(
        t("pl.units_sentence" if level == "sentence" else "pl.units_chunk", lang, count=len(chosen))
    )
    report(t("pl.chars", lang, count=chars))


def _note(video_path: Path, base_dir: Path, report: Reporter, force: bool, dry_run: bool, lang: str) -> None:
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(t("err.not_imported", lang, video=video_path))
    if not (project.root / TRANSCRIPT_FILE).is_file():
        raise UserError(t("err.no_transcript", lang, video=video_path))
    note_file = project.root / NOTE_FILE
    if note_file.exists() and not force:
        raise UserError(t("err.note_exists", lang, file=note_file))

    try:
        provider = load_llm_provider(base_dir, lang=lang)
    except ValueError as exc:
        raise UserError(str(exc)) from exc
    report(t("pl.generating_note", lang, name=video_path.name))
    try:
        level, chosen = load_units(project, lang)
        if dry_run:
            _report_note_plan(provider, level, chosen, report, lang)
            report(t("pl.dry_run", lang))
            return
        api_key, key_source = find_api_key(provider, base_dir, lang=lang)
        if api_key is None:
            where = (
                t("pl.create_at", lang, page=provider.key_page)
                if provider.key_page
                else t("pl.create_llm_generic", lang)
            )
            example = t(
                "pl.example.anthropic" if provider.api == "anthropic" else "pl.example.openai", lang
            )
            fallback = (
                t("pl.llm_alt", lang, name=provider.key_names[1])
                if provider.api == "anthropic"
                else t("pl.llm_fallback", lang, name=provider.key_names[1])
            )
            raise UserError(
                t(
                    "pl.no_llm_key",
                    lang,
                    search=describe_key_search(provider, base_dir, lang=lang),
                    env=base_dir / ".env",
                    name=provider.key_names[0],
                    example=example,
                    fallback=fallback,
                    where=where,
                )
            )
        _report_note_plan(provider, level, chosen, report, lang)
        report(t("pl.key", lang, desc=describe_key(api_key, lang), src=key_source) + "\n")
        result = generate_note(project, provider, api_key, lang)
    except llm.LlmError as exc:
        raise UserError(t("err.note_failed", lang, exc=exc)) from exc
    except NoteError as exc:
        raise UserError(str(exc)) from exc

    backed_up = note_file.is_file()
    if backed_up:
        project.write_text(NOTE_BACKUP, note_file.read_text(encoding="utf-8"))
    project.write_text(NOTE_FILE, result.markdown)
    if backed_up:
        report(t("pl.backup_note", lang, name=NOTE_BACKUP))
    record["updated_at"] = now_stamp()
    record.setdefault("artifacts", {})[
        "note"
    ] = {
        "file": NOTE_FILE,
        "size_bytes": note_file.stat().st_size,
        "citations": result.citations,
        "model": provider.model,
        "generated_at": now_stamp(),
    }
    project.write_source(record)

    report(t("pl.note_done", lang, name=video_path.name))
    report(t("pl.stamps", lang, count=result.citations))
    report(t("pl.file", lang, path=note_file, size=format_size(note_file.stat().st_size)))
    head = next((line for line in result.markdown.splitlines() if line.strip()), "")
    report(t("pl.first_line", lang, text=head[:40] if head else t("pl.first_line_empty", lang)))
    for warning in result.warnings:
        report(t("pl.warning", lang, text=warning))


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024.0
        if value < 1024:
            return f"{value:.1f} {unit}"
    return f"{value:.1f} PB"

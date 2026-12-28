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
)
from .note import NOTE_FILE, NoteError, generate as generate_note, load_segments
from .probe import ProbeError, probe
from .storage import TRANSCRIPT_FILE, Project, build_record, now_stamp, open_project
from .transcode import TranscodeError, artifacts_exist, prepare
from .transcribe import Chunk, Plan, TranscribeError, build_plan
from .transcribe import run as run_transcribe


class UserError(Exception):
    """用户可以自己修正的错误。"""


Reporter = Callable[[str], None]


def run(
    step: str,
    video: str | Path,
    base_dir: Path,
    report: Reporter,
    *,
    force: bool = False,
    dry_run: bool = False,
    progress: Reporter | None = None,
) -> None:
    """执行一个处理步骤，把提示和片段进度交给本次调用的接收方。"""
    video_path = _resolve_video(video)
    match step:
        case "import":
            _import(video_path, base_dir, report)
        case "prepare":
            _prepare(video_path, base_dir, report, force)
        case "transcribe":
            _transcribe(video_path, base_dir, report, force, dry_run, progress or report)
        case "note":
            _note(video_path, base_dir, report, force, dry_run)
        case _:
            raise ValueError(f"不认识的步骤 {step}")


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "未知"
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _resolve_video(raw: str | Path) -> Path:
    path = Path(raw).expanduser()
    if not path.exists():
        raise UserError(f"文件不存在：{path}")
    path = path.resolve()
    if not path.is_file():
        raise UserError(f"这不是一个文件：{path}")
    return path


def _import(video_path: Path, base_dir: Path, report: Reporter) -> None:
    try:
        info = probe(video_path)
    except ProbeError as exc:
        raise UserError(str(exc)) from exc

    project: Project = open_project(video_path, base_dir)
    existing = project.read_source()
    if existing is None and project.root.exists() and any(project.root.iterdir()):
        raise UserError(f"项目目录已存在但没有可读取的 source.json：{project.root}")

    stat = video_path.stat()
    record = build_record(video_path, info, stat, project.root, existing)
    project.write_source(record)

    if project.read_source() != record:
        raise UserError(f"写入后读回的内容不一致：{project.source_file}")

    media = record["media"]
    artifacts = record.get("artifacts") or {}
    prepared = [entry["file"] for entry in (artifacts.get("playback"), artifacts.get("audio")) if entry]
    report(f"{'重新导入' if existing else '已导入'} {video_path.name}")
    report(f"  项目编号  {record['id']}")
    report(f"  时长      {format_duration(media['duration_seconds'])}")
    if media["width"] and media["height"]:
        report(f"  画面      {media['width']}x{media['height']} ({media['video_codec']})")
    else:
        report(f"  画面      无视频尺寸 ({media['video_codec']})")
    report(f"  声音      {media['audio_codec'] or '无'}")
    report(f"  产物      {', '.join(prepared) if prepared else '尚未转码'}")
    report(f"  记录      {project.source_file}")
    report("  读回校验  一致")
    if not media["has_audio"]:
        report("  提示      该视频没有音频轨，后续转写会拿不到内容。")


def _prepare(video_path: Path, base_dir: Path, report: Reporter, force: bool) -> None:
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(f'这个视频还没导入。先运行：nt import "{video_path}"')

    if not force and artifacts_exist(record, project.root):
        report(f"素材已准备好，跳过。要重新生成加 --force")
        report(f"  目录      {project.root}")
        return

    try:
        info = probe(video_path)
    except ProbeError as exc:
        raise UserError(str(exc)) from exc

    report(f"正在准备 {video_path.name} 的播放与转写素材…")
    try:
        prepared = prepare(video_path, project.root, info)
    except TranscodeError as exc:
        raise UserError(f"转码失败：{exc}") from exc

    playback = prepared.playback
    record = build_record(video_path, info, video_path.stat(), project.root, record)
    record["artifacts"] = {"playback": playback, "audio": prepared.audio}
    project.write_source(record)
    if project.read_source() != record:
        raise UserError(f"写入后读回的内容不一致：{project.source_file}")

    report(f"已准备 {video_path.name}（{prepared.elapsed_seconds} 秒）")
    report(
        f"  播放      {playback['file']}  {format_size(playback['size_bytes'])}"
        f"  视频 {playback['video_mode']} / 音频 {playback['audio_mode'] or '无'}"
    )
    if prepared.audio:
        report(
            f"  转写      {prepared.audio['file']}  {format_size(prepared.audio['size_bytes'])}"
            f"  {prepared.audio['sample_rate']} Hz 单声道"
        )
    else:
        report("  转写      无音频轨，没有生成 wav。")
    report(f"  目录      {project.root}")


def _report_plan(provider, plan: Plan, report: Reporter) -> None:
    seconds = sum(chunk.duration for chunk in plan.chunks)
    report(f"  服务商    {provider.label}  {provider.model}")
    report(f"  上传到    {provider.base_url}/audio/transcriptions")
    report(f"  音频      {plan.audio.name}  {format_duration(plan.duration)}  {format_size(plan.audio.stat().st_size)}")
    report(f"  切片      {len(plan.chunks)} 段  平均 {seconds / len(plan.chunks):.1f} 秒/段  静音点优先")
    report(f"  预计上传  {format_size(int(seconds * plan.fmt.bytes_per_second))}  {plan.fmt.describe}")
    edges = " → ".join(f"{chunk.end:.1f}" for chunk in plan.chunks[:6])
    if len(plan.chunks) > 6:
        edges += " → …"
    report(f"  切点      {edges}")


def _transcribe(video_path: Path, base_dir: Path, report: Reporter, force: bool, dry_run: bool, progress: Reporter) -> None:
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(f'这个视频还没导入。先运行：nt import "{video_path}"')
    if not (record.get("artifacts") or {}).get("audio"):
        raise UserError(f'音频素材没准备好，或源文件已换过。先运行：nt prepare "{video_path}"')

    provider = load_provider(base_dir)
    report(f"转写 {video_path.name}")
    try:
        if dry_run:
            _report_plan(provider, build_plan(project, provider), report)
            report("\n只出计划，没有联网。")
            return
        api_key, key_source = find_api_key(provider, base_dir)
        if api_key is None:
            where = f"去 {provider.key_page} 建一个" if provider.key_page else "在你配置的转写服务里建一个"
            data_env = base_dir / ".env"
            raise UserError(
                f"没找到转写用的 API key。{describe_key_search(provider, base_dir)}"
                f"在数据目录的 {data_env} 里写一行 {provider.key_names[0]}=sk-你的key 最稳，"
                f"在任何目录运行都读得到（完整示例见仓库里的 .env.example）；{where}。"
            )

        def announce(plan: Plan) -> None:
            _report_plan(provider, plan, report)
            report(f"  API key   {describe_key(api_key)}  来源 {key_source}\n")

        def report_chunk(finished: int, total: int, chunk: Chunk, from_cache: bool) -> None:
            mark = "读缓存" if from_cache else "已上传"
            progress(f"  转写中 {finished}/{total} 段  第 {chunk.index} 段 {mark:<6}")

        result = run_transcribe(
            project,
            provider,
            api_key,
            force=force,
            on_progress=report_chunk,
            on_plan=announce,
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

    report(f"\n已转写 {video_path.name}（{stats.elapsed_seconds} 秒）")
    report(f"  片段      {stats.total} 段  新上传 {stats.uploaded}  复用缓存 {stats.cached}  空白 {stats.empty}")
    report(f"  实际上传  {format_size(stats.bytes_sent)}")
    report(f"  文件      {transcript}  {format_size(transcript.stat().st_size)}")
    first = next((segment["text"] for segment in result.segments if segment["text"]), "")
    report(f"  开头      {first[:36] if first else '（没识别出文字）'}")


def _report_note_plan(provider: LlmProvider, segments: list[dict], report: Reporter) -> None:
    used = [segment for segment in segments if segment["text"].strip()]
    chars = sum(len(segment["text"]) for segment in used)
    report(f"  服务商    {provider.label}  {provider.model}")
    report(f"  发送到    {llm.endpoint(provider)}")
    report(f"  片段      {len(used)}/{len(segments)} 段有文本")
    report(f"  送出字数  {chars} 字")


def _note(video_path: Path, base_dir: Path, report: Reporter, force: bool, dry_run: bool) -> None:
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(f'这个视频还没导入。先运行：nt import "{video_path}"')
    if not (project.root / TRANSCRIPT_FILE).is_file():
        raise UserError(f'还没有转写结果。先运行：nt transcribe "{video_path}"')
    note_file = project.root / NOTE_FILE
    if note_file.exists() and not force:
        raise UserError(f"笔记已存在：{note_file}。要重写加 --force。")

    try:
        provider = load_llm_provider(base_dir)
    except ValueError as exc:
        raise UserError(str(exc)) from exc
    report(f"生成笔记 {video_path.name}")
    try:
        segments = load_segments(project)
        if dry_run:
            _report_note_plan(provider, segments, report)
            report("\n只出计划，没有联网。")
            return
        api_key, key_source = find_api_key(provider, base_dir)
        if api_key is None:
            where = (
                f"去 {provider.key_page} 建一个"
                if provider.key_page
                else "在你配置的语言模型服务里建一个"
            )
            example = "sk-ant-你的key" if provider.api == "anthropic" else "sk-你的key"
            if provider.api == "anthropic":
                fallback = f"（也可以写进 {provider.key_names[1]}）"
            else:
                fallback = f"，没有单独的模型 key 就复用转写那把（{provider.key_names[1]}）"
            raise UserError(
                f"没找到语言模型用的 API key。{describe_key_search(provider, base_dir)}"
                f"在数据目录的 {base_dir / '.env'} 里写一行 {provider.key_names[0]}={example}{fallback}，{where}。"
            )
        _report_note_plan(provider, segments, report)
        report(f"  API key   {describe_key(api_key)}  来源 {key_source}\n")
        result = generate_note(project, provider, api_key)
    except llm.LlmError as exc:
        raise UserError(f"笔记生成失败：{exc}\n已有的笔记和转写原文都没有被动过。") from exc
    except NoteError as exc:
        raise UserError(str(exc)) from exc

    project.write_text(NOTE_FILE, result.markdown)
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

    report(f"已生成笔记 {video_path.name}")
    report(f"  时间标记  {result.citations} 处")
    report(f"  文件      {note_file}  {format_size(note_file.stat().st_size)}")
    head = next((line for line in result.markdown.splitlines() if line.strip()), "")
    report(f"  首行      {head[:40] if head else '（空）'}")
    for warning in result.warnings:
        report(f"  提示      {warning}")


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024.0
        if value < 1024:
            return f"{value:.1f} {unit}"
    return f"{value:.1f} PB"

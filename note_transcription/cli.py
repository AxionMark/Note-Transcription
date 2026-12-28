"""命令行入口。"""

from __future__ import annotations

import argparse
import os
import sys
import unicodedata
from pathlib import Path

from . import __version__
from . import llm
from . import workbench
from .config import (
    LlmProvider,
    describe_key,
    describe_key_search,
    find_api_key,
    load_llm_provider,
    load_provider,
)
from .doctor import run as run_checks
from .note import NOTE_FILE, NoteError, generate as generate_note, load_segments
from .probe import ProbeError, probe
from .storage import TRANSCRIPT_FILE, Project, build_record, data_dir, now_stamp, open_project
from .transcode import TranscodeError, artifacts_exist, prepare
from .transcribe import Chunk, Plan, TranscribeError, build_plan
from .transcribe import run as run_transcribe


class UserError(Exception):
    """用户可以自己修正的错误。"""


DATA_DIR_HELP = (
    f"数据目录，默认 {os.path.join('~', '.note-transcription')}（可用环境变量 NT_DATA_DIR 覆盖）"
)


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "未知"
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def resolve_video_arg(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.exists():
        raise UserError(f"文件不存在：{path}")
    path = path.resolve()
    if not path.is_file():
        raise UserError(f"这不是一个文件：{path}")
    return path


def cmd_import(args: argparse.Namespace) -> int:
    video_path = resolve_video_arg(args.video)
    base_dir = data_dir(args.data_dir)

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
    print(f"{'重新导入' if existing else '已导入'} {video_path.name}")
    print(f"  项目编号  {record['id']}")
    print(f"  时长      {format_duration(media['duration_seconds'])}")
    if media["width"] and media["height"]:
        print(f"  画面      {media['width']}x{media['height']} ({media['video_codec']})")
    else:
        print(f"  画面      无视频尺寸 ({media['video_codec']})")
    print(f"  声音      {media['audio_codec'] or '无'}")
    print(f"  产物      {', '.join(prepared) if prepared else '尚未转码'}")
    print(f"  记录      {project.source_file}")
    print("  读回校验  一致")
    if not media["has_audio"]:
        print("  提示      该视频没有音频轨，后续转写会拿不到内容。")
    return 0


def cmd_prepare(args: argparse.Namespace) -> int:
    video_path = resolve_video_arg(args.video)
    base_dir = data_dir(args.data_dir)
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(f'这个视频还没导入。先运行：nt import "{video_path}"')

    if not args.force and artifacts_exist(record, project.root):
        print(f"素材已准备好，跳过。要重新生成加 --force")
        print(f"  目录      {project.root}")
        return 0

    try:
        info = probe(video_path)
    except ProbeError as exc:
        raise UserError(str(exc)) from exc

    print(f"正在准备 {video_path.name} 的播放与转写素材…")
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

    print(f"已准备 {video_path.name}（{prepared.elapsed_seconds} 秒）")
    print(
        f"  播放      {playback['file']}  {format_size(playback['size_bytes'])}"
        f"  视频 {playback['video_mode']} / 音频 {playback['audio_mode'] or '无'}"
    )
    if prepared.audio:
        print(
            f"  转写      {prepared.audio['file']}  {format_size(prepared.audio['size_bytes'])}"
            f"  {prepared.audio['sample_rate']} Hz 单声道"
        )
    else:
        print("  转写      无音频轨，没有生成 wav。")
    print(f"  目录      {project.root}")
    return 0


def _progress_line(finished: int, total: int, chunk: Chunk, from_cache: bool) -> None:
    mark = "读缓存" if from_cache else "已上传"
    sys.stdout.write(f"\r  转写中 {finished}/{total} 段  第 {chunk.index} 段 {mark:<6}")
    sys.stdout.flush()


def _print_plan(provider, plan: Plan) -> None:
    seconds = sum(chunk.duration for chunk in plan.chunks)
    print(f"  服务商    {provider.label}  {provider.model}")
    print(f"  上传到    {provider.base_url}/audio/transcriptions")
    print(f"  音频      {plan.audio.name}  {format_duration(plan.duration)}  {format_size(plan.audio.stat().st_size)}")
    print(f"  切片      {len(plan.chunks)} 段  平均 {seconds / len(plan.chunks):.1f} 秒/段  静音点优先")
    print(f"  预计上传  {format_size(int(seconds * plan.fmt.bytes_per_second))}  {plan.fmt.describe}")
    edges = " → ".join(f"{chunk.end:.1f}" for chunk in plan.chunks[:6])
    if len(plan.chunks) > 6:
        edges += " → …"
    print(f"  切点      {edges}")


def cmd_transcribe(args: argparse.Namespace) -> int:
    video_path = resolve_video_arg(args.video)
    base_dir = data_dir(args.data_dir)
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(f'这个视频还没导入。先运行：nt import "{video_path}"')
    if not (record.get("artifacts") or {}).get("audio"):
        raise UserError(f'音频素材没准备好，或源文件已换过。先运行：nt prepare "{video_path}"')

    provider = load_provider(base_dir)
    print(f"转写 {video_path.name}")
    try:
        if args.dry_run:
            _print_plan(provider, build_plan(project, provider))
            print("\n只出计划，没有联网。")
            return 0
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
            _print_plan(provider, plan)
            print(f"  API key   {describe_key(api_key)}  来源 {key_source}\n")

        result = run_transcribe(
            project,
            provider,
            api_key,
            force=args.force,
            on_progress=_progress_line,
            on_plan=announce,
        )
    except TranscribeError as exc:
        print()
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

    print(f"\n已转写 {video_path.name}（{stats.elapsed_seconds} 秒）")
    print(f"  片段      {stats.total} 段  新上传 {stats.uploaded}  复用缓存 {stats.cached}  空白 {stats.empty}")
    print(f"  实际上传  {format_size(stats.bytes_sent)}")
    print(f"  文件      {transcript}  {format_size(transcript.stat().st_size)}")
    first = next((segment["text"] for segment in result.segments if segment["text"]), "")
    print(f"  开头      {first[:36] if first else '（没识别出文字）'}")
    return 0


def _print_note_plan(provider: LlmProvider, segments: list[dict]) -> None:
    used = [segment for segment in segments if segment["text"].strip()]
    chars = sum(len(segment["text"]) for segment in used)
    print(f"  服务商    {provider.label}  {provider.model}")
    print(f"  发送到    {llm.endpoint(provider)}")
    print(f"  片段      {len(used)}/{len(segments)} 段有文本")
    print(f"  送出字数  {chars} 字")


def cmd_note(args: argparse.Namespace) -> int:
    video_path = resolve_video_arg(args.video)
    base_dir = data_dir(args.data_dir)
    project = open_project(video_path, base_dir)
    record = project.read_source()
    if record is None:
        raise UserError(f'这个视频还没导入。先运行：nt import "{video_path}"')
    if not (project.root / TRANSCRIPT_FILE).is_file():
        raise UserError(f'还没有转写结果。先运行：nt transcribe "{video_path}"')
    note_file = project.root / NOTE_FILE
    if note_file.exists() and not args.force:
        raise UserError(f"笔记已存在：{note_file}。要重写加 --force。")

    try:
        provider = load_llm_provider(base_dir)
    except ValueError as exc:
        raise UserError(str(exc)) from exc
    print(f"生成笔记 {video_path.name}")
    try:
        segments = load_segments(project)
        if args.dry_run:
            _print_note_plan(provider, segments)
            print("\n只出计划，没有联网。")
            return 0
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
        _print_note_plan(provider, segments)
        print(f"  API key   {describe_key(api_key)}  来源 {key_source}\n")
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

    print(f"已生成笔记 {video_path.name}")
    print(f"  时间标记  {result.citations} 处")
    print(f"  文件      {note_file}  {format_size(note_file.stat().st_size)}")
    head = next((line for line in result.markdown.splitlines() if line.strip()), "")
    print(f"  首行      {head[:40] if head else '（空）'}")
    for warning in result.warnings:
        print(f"  提示      {warning}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    base_dir = data_dir(args.data_dir)
    server = workbench.serve(base_dir, args.port)
    port = server.server_address[1]
    print(f"工作台已就绪  http://127.0.0.1:{port}")
    print(f"  数据目录  {base_dir}")
    print("  本机      只监听 127.0.0.1，拖进来的视频留在数据目录里，不传到任何远端。")
    print("  停止      Ctrl + C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        server.server_close()
    return 0


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024.0
        if value < 1024:
            return f"{value:.1f} {unit}"
    return f"{value:.1f} PB"


def cmd_doctor(args: argparse.Namespace) -> int:
    checks = run_checks(data_dir(args.data_dir))
    print("帧记 环境检查\n")
    name_width = max(_display_width(check.name) for check in checks)
    blocked = [c for c in checks if not c.ok and not c.blocks_transcribe]
    pending = [c for c in checks if not c.ok and c.blocks_transcribe]

    for check in checks:
        mark = "✓" if check.ok else ("!" if check.blocks_transcribe else "✗")
        print(f"  {mark} {_pad(check.name, name_width)}  {check.detail}")
        if not check.ok and check.hint:
            print(f"      → {check.hint}")

    if blocked:
        print(f"\n还有 {len(blocked)} 项要处理，先按上面的提示来。")
        return 1
    if pending:
        print(f"\n可以导入和转码。转写还差：{'、'.join(c.name for c in pending)}")
        return 0
    print("\n全部通过，可以开始导入视频。")
    return 0


def _display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def _pad(text: str, width: int) -> str:
    return text + " " * max(0, width - _display_width(text))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nt",
        description="帧记：把本地视频转成带时间戳、可溯源的 Markdown 笔记",
        epilog="未安装为命令时，用 python -m note_transcription 替代 nt。",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    imp = sub.add_parser("import", help="导入本地视频，把来源信息写入 source.json")
    imp.add_argument("video", help="本地视频文件路径")
    imp.add_argument("--data-dir", help=DATA_DIR_HELP)
    imp.set_defaults(handler=cmd_import)

    prep = sub.add_parser("prepare", help="转码出浏览器可播的 mp4 和转写用的 wav")
    prep.add_argument("video", help="已导入的本地视频文件路径")
    prep.add_argument("--data-dir", help=DATA_DIR_HELP)
    prep.add_argument("--force", action="store_true", help="产物已存在时仍然重新转码")
    prep.set_defaults(handler=cmd_prepare)

    doc = sub.add_parser("doctor", help="检查 Python、ffmpeg、数据目录和 API key 是否就位")
    doc.add_argument("--data-dir", help=DATA_DIR_HELP)
    doc.set_defaults(handler=cmd_doctor)

    transcribe = sub.add_parser("transcribe", help="切片上传转写，写出 transcript.json")
    transcribe.add_argument("video", help="已导入的本地视频文件路径")
    transcribe.add_argument("--data-dir", help=DATA_DIR_HELP)
    transcribe.add_argument("--force", action="store_true", help="忽略缓存，所有片段重新上传")
    transcribe.add_argument("--dry-run", action="store_true", help="只打印切片计划，不联网")
    transcribe.set_defaults(handler=cmd_transcribe)

    note = sub.add_parser("note", help="把转写交给语言模型生成 note.md，时间标记由程序填写")
    note.add_argument("video", help="已转写的本地视频文件路径")
    note.add_argument("--data-dir", help=DATA_DIR_HELP)
    note.add_argument("--force", action="store_true", help="已有 note.md 时仍然重写")
    note.add_argument("--dry-run", action="store_true", help="只打印将发送的内容，不联网")
    note.set_defaults(handler=cmd_note)

    serve = sub.add_parser("serve", help="在本地浏览器打开工作台：视频与笔记并排，点时间戳回看")
    serve.add_argument("--data-dir", help=DATA_DIR_HELP)
    serve.add_argument("--port", type=int, default=8765, help="监听端口，填 0 让系统分配")
    serve.set_defaults(handler=cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except UserError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

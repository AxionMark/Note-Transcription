"""命令行入口。"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .probe import ProbeError, probe
from .storage import Project, build_record, data_dir, open_project


class UserError(Exception):
    """用户可以自己修正的错误。"""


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

    created_at = (existing or {}).get("created_at")
    stat = video_path.stat()
    record = build_record(video_path, info, stat, project.root, created_at)
    project.write_source(record)

    if project.read_source() != record:
        raise UserError(f"写入后读回的内容不一致：{project.source_file}")

    media = record["media"]
    print(f"{'重新导入' if existing else '已导入'} {video_path.name}")
    print(f"  项目编号  {record['id']}")
    print(f"  时长      {format_duration(media['duration_seconds'])}")
    if media["width"] and media["height"]:
        print(f"  画面      {media['width']}x{media['height']} ({media['video_codec']})")
    else:
        print(f"  画面      无视频尺寸 ({media['video_codec']})")
    print(f"  声音      {media['audio_codec'] or '无'}")
    print(f"  记录      {project.source_file}")
    print("  读回校验  一致")
    if not media["has_audio"]:
        print("  提示      该视频没有音频轨，后续转写会拿不到内容。")
    return 0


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
    imp.add_argument(
        "--data-dir",
        help=f"数据目录，默认 {os.path.join('~', '.note-transcription')}（可用环境变量 NT_DATA_DIR 覆盖）",
    )
    imp.set_defaults(handler=cmd_import)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except UserError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

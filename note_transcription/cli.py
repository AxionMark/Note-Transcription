"""命令行入口。"""

from __future__ import annotations

import argparse
import sys
import unicodedata
from . import __version__, desktop, pipeline, workbench
from .doctor import run as run_checks
from .storage import DATA_DIR_HELP, data_dir




def _progress_line(message: str) -> None:
    sys.stdout.write("\r" + message)
    sys.stdout.flush()


def cmd_pipeline(args: argparse.Namespace) -> int:
    pipeline.run(
        args.command,
        args.video,
        data_dir(args.data_dir),
        print,
        force=getattr(args, "force", False),
        dry_run=getattr(args, "dry_run", False),
        progress=_progress_line,
    )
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


def cmd_desktop(args: argparse.Namespace) -> int:
    """桌面入口交给 desktop.main 守着，参数按命令行原样传下去。"""
    argv = ["--data-dir", str(data_dir(args.data_dir))]
    if args.port:
        argv += ["--port", str(args.port)]
    if args.no_browser:
        argv.append("--no-browser")
    return desktop.main(argv)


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
    imp.set_defaults(handler=cmd_pipeline)

    prep = sub.add_parser("prepare", help="转码出浏览器可播的 mp4 和转写用的 wav")
    prep.add_argument("video", help="已导入的本地视频文件路径")
    prep.add_argument("--data-dir", help=DATA_DIR_HELP)
    prep.add_argument("--force", action="store_true", help="产物已存在时仍然重新转码")
    prep.set_defaults(handler=cmd_pipeline)

    doc = sub.add_parser("doctor", help="检查 Python、ffmpeg、数据目录和 API key 是否就位")
    doc.add_argument("--data-dir", help=DATA_DIR_HELP)
    doc.set_defaults(handler=cmd_doctor)

    transcribe = sub.add_parser("transcribe", help="切片上传转写，写出 transcript.json")
    transcribe.add_argument("video", help="已导入的本地视频文件路径")
    transcribe.add_argument("--data-dir", help=DATA_DIR_HELP)
    transcribe.add_argument("--force", action="store_true", help="忽略缓存，所有片段重新上传")
    transcribe.add_argument("--dry-run", action="store_true", help="只打印切片计划，不联网")
    transcribe.set_defaults(handler=cmd_pipeline)

    note = sub.add_parser("note", help="把转写交给语言模型生成 note.md，时间标记由程序填写")
    note.add_argument("video", help="已转写的本地视频文件路径")
    note.add_argument("--data-dir", help=DATA_DIR_HELP)
    note.add_argument("--force", action="store_true", help="已有 note.md 时仍然重写")
    note.add_argument("--dry-run", action="store_true", help="只打印将发送的内容，不联网")
    note.set_defaults(handler=cmd_pipeline)

    serve = sub.add_parser("serve", help="在本地浏览器打开工作台：视频与笔记并排，点时间戳回看")
    serve.add_argument("--data-dir", help=DATA_DIR_HELP)
    serve.add_argument("--port", type=int, default=8765, help="监听端口，填 0 让系统分配")
    serve.set_defaults(handler=cmd_serve)

    desktop = sub.add_parser("desktop", help="桌面入口：起本机工作台并打开浏览器，再点一次不会起第二个")
    desktop.add_argument("--data-dir", help=DATA_DIR_HELP)
    desktop.add_argument("--port", type=int, default=0, help="监听端口，默认 0 由系统分配")
    desktop.add_argument("--no-browser", action="store_true", help="只起服务，不打开浏览器")
    desktop.set_defaults(handler=cmd_desktop)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except pipeline.UserError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

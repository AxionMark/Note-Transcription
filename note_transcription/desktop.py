"""桌面入口：双击就起本机工作台并打开浏览器，用户不用碰命令行（工单 #9）。

只监听 127.0.0.1，数据目录和 `nt serve` 是同一个，所以老项目的 `source.json`
在桌面里直接就能重新打开。页面右上角多一个「退出桌面应用」，靠一次性令牌停下
服务，省得用户去任务管理器找人。
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import urllib.request
import webbrowser
from dataclasses import dataclass
from http.server import ThreadingHTTPServer
from pathlib import Path

from . import storage, tools, workbench
from .storage import data_dir
from .tools import TOOL_SUBDIR

RUN_FILE = "desktop.json"
PROBE_TIMEOUT = 1.5
HOST = "127.0.0.1"


@dataclass
class Session:
    base_dir: Path
    server: ThreadingHTTPServer
    token: str
    record: Path

    @property
    def port(self) -> int:
        return self.server.server_address[1]

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}/"

    def write_record(self) -> None:
        # 令牌不落盘：第二个实例只要知道端口就能复用，退出用不上它。
        payload = {"port": self.port, "pid": os.getpid(), "started": storage.now_stamp()}
        self.record.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def request_stop(self) -> None:
        """页面上的退出按钮走到这里；`serve_forever` 在另一个线程，能正常让出。"""
        self.server.shutdown()

    def close(self) -> None:
        self.server.server_close()
        self.record.unlink(missing_ok=True)


def run_file(base_dir: Path) -> Path:
    return Path(base_dir) / RUN_FILE


def alive(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=PROBE_TIMEOUT) as reply:
            return reply.status == 200
    except Exception:  # 端口没人应答、超时、连接被拒，都当成上一次的服务已经不在了
        return False


def running_url(base_dir: Path) -> str | None:
    """上一次起的桌面服务还活着就复用它，别起第二个服务抢同一批文件。"""
    record = run_file(base_dir)
    try:
        port = int(json.loads(record.read_text(encoding="utf-8"))["port"])
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        record.unlink(missing_ok=True)
        return None
    url = f"http://{HOST}:{port}/"
    if alive(url):
        return url
    record.unlink(missing_ok=True)
    return None


def open_page(url: str) -> bool:
    try:
        return bool(webbrowser.open(url))
    except Exception:  # 没有可用的浏览器（无桌面会话、被安全策略挡住）
        return False


def ffmpeg_state(base_dir: Path) -> tuple[str | None, str]:
    """返回（ffmpeg 路径，该提示的一句话）。桌面用户不会去跑 doctor。"""
    exe = tools.which("ffmpeg", base_dir)
    if exe:
        return exe, ""
    return None, str(Path(base_dir) / TOOL_SUBDIR)


def start(base_dir: Path | None = None, *, port: int = 0, open_browser: bool = True) -> Session:
    """起服务并接管工作台，供 `nt desktop` 和打包后的入口共用。"""
    base = Path(base_dir) if base_dir is not None else data_dir()
    base.mkdir(parents=True, exist_ok=True)
    session = Session(base, workbench.serve(base, port), secrets.token_urlsafe(16), run_file(base))
    # 先挂上会话再报端口：第二个实例一探测到服务就能确定这一份已经完整起来了。
    workbench.DESKTOP = session
    session.write_record()
    if open_browser:
        open_page(session.url)
    return session


def help_lines(session: Session) -> list[str]:
    _, missing_dir = ffmpeg_state(session.base_dir)
    lines = [
        f"帧记桌面版已启动  {session.url}",
        f"  数据目录  {session.base_dir}",
        "  退出      网页右上角的「退出桌面应用」，或结束本进程",
    ]
    if missing_dir:
        lines.append(f"  提醒      没找到 ffmpeg，装一次或把 ffmpeg.exe / ffprobe.exe 放进 {missing_dir}")
    return lines


def main(argv: list[str] | None = None) -> int:
    """`nt desktop`：起本机服务、打开浏览器，然后一直守着。"""
    import argparse

    parser = argparse.ArgumentParser(prog="nt-desktop", description="帧记桌面入口：起本机工作台并打开浏览器")
    parser.add_argument("--data-dir", help=storage.DATA_DIR_HELP)
    parser.add_argument("--no-browser", action="store_true", help="只起服务，不打开浏览器")
    parser.add_argument("--port", type=int, default=0, help="固定监听端口，默认 0 由系统分配")
    args = parser.parse_args(argv)

    base = data_dir(args.data_dir)
    reuse = running_url(base)
    if reuse:
        print(f"帧记已经在跑了  {reuse}")
        open_page(reuse)
        return 0

    session = start(base, port=args.port, open_browser=not args.no_browser)
    for line in help_lines(session):
        print(line)
    try:
        session.server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        workbench.DESKTOP = None
        session.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

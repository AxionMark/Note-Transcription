"""打包后的桌面入口（工单 #9）：双击就起本机工作台，不带命令行窗口。

窗口化跑起来之后 stdout 可能不存在，help_lines 那几行会写不出去，出问题也看不见；
这里把输出接到数据目录的 desktop.log，顺带充当崩溃日志——用户没有终端。
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path


def _log_path() -> Path:
    from note_transcription.storage import data_dir

    base = data_dir()
    base.mkdir(parents=True, exist_ok=True)
    return base / "desktop.log"


def _redirect_output() -> None:
    if sys.stdout is not None:
        return
    try:
        handle = _log_path().open("a", encoding="utf-8", newline="\n")
    except OSError:
        return
    sys.stdout = sys.stderr = handle


def _report(exc: BaseException) -> None:
    detail = f"启动失败 {type(exc).__name__}: {exc}"
    path = ""
    try:
        log = _log_path()
        with log.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(f"\n{detail}\n{traceback.format_exc()}")
        path = f"\n\n详情写在 {log}"
    except OSError:
        pass
    if sys.platform != "win32":
        return
    import ctypes

    ctypes.windll.user32.MessageBoxW(0, f"帧记起不来了：{exc}{path}", "帧记", 0x10)


def main() -> int:
    try:
        _redirect_output()
        from note_transcription import desktop

        return desktop.main()
    except Exception as exc:  # 双击没反应是最难查的故障，宁可弹个框
        _report(exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

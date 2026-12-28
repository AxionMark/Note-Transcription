"""环境自检：把新用户第一次跑起来会踩的坑集中在这里报出来（决策记录第 8 节）。"""

from __future__ import annotations

import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import KEY_NAME, describe_key, find_api_key


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    hint: str = ""
    blocks_transcribe: bool = False


def _text(command: list[str], timeout: int = 30) -> str:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        check=False,
    )
    return (result.stdout or "") + (result.stderr or "")


def _first_line(raw: str) -> str:
    for line in raw.splitlines():
        if line.strip():
            return line.strip()
    return "无输出"


def _version(raw: str) -> str:
    line = _first_line(raw)
    if not line:
        return "未知"
    return line.split()[-1] if "version" not in line else line.split()[2]


def _has_encoder(encoders: str, name: str) -> bool:
    return re.search(rf"^\s*\S{{6}}\s+{re.escape(name)}\b", encoders, re.M) is not None


def _check_python() -> Check:
    current = ".".join(str(part) for part in sys.version_info[:3])
    supported = sys.version_info >= (3, 10)
    return Check(
        "Python",
        supported,
        f"{current}（{platform.python_implementation()}）",
        "" if supported else "帧记需要 Python 3.10 或更高版本，装好后重开终端再跑一次。",
    )


def _check_binary(tool: str) -> Check:
    exe = shutil.which(tool)
    if exe is None:
        return Check(tool, False, "不在 PATH 里", "安装 ffmpeg 后重开终端，确认 ffmpeg -version 能跑。")
    raw = _text([exe, "-version"], timeout=15)
    return Check(tool, True, f"{_version(raw)}  {exe}")


def _check_encoders() -> list[Check]:
    exe = shutil.which("ffmpeg")
    if exe is None:
        return [Check("编码器", False, "ffmpeg 缺失，跳过检查", "先装 ffmpeg。")]
    encoders = _text([exe, "-hide_banner", "-encoders"], timeout=60)
    checks = []
    for name, why in (
        ("libx264", "浏览器播放要转成 H.264"),
        ("aac", "浏览器播放要转成 AAC"),
    ):
        found = _has_encoder(encoders, name)
        checks.append(
            Check(
                f"编码器 {name}",
                found,
                "可用" if found else "这个 ffmpeg 构建里没有",
                "" if found else "换一个带 x264 的构建，Windows 可用 gyan.dev 或 BtbN 的 full 版。",
            )
        )
    return checks


def _check_data_dir(base_dir: Path) -> Check:
    probe_file = base_dir / ".doctor-write-test"
    try:
        base_dir.mkdir(parents=True, exist_ok=True)
        probe_file.write_text("ok", encoding="utf-8")
        probe_file.unlink()
    except OSError as exc:
        return Check("数据目录", False, f"{base_dir} 写不了：{exc}", "换个位置：设置环境变量 NT_DATA_DIR。")
    projects = len(list((base_dir / "videos").glob("*/source.json"))) if (base_dir / "videos").is_dir() else 0
    return Check("数据目录", True, f"{base_dir}（已导入 {projects} 个视频）")


def _check_key(base_dir: Path) -> Check:
    value, source = find_api_key(base_dir)
    if value is None:
        return Check(
            KEY_NAME,
            False,
            "没找到",
            "去 https://console.groq.com/keys 建一个 key，照 .env.example 复制成 .env 填进去。只影响转写。",
            blocks_transcribe=True,
        )
    return Check(KEY_NAME, True, f"{describe_key(value)}  来源 {source}")


def run(base_dir: Path) -> list[Check]:
    checks = [
        _check_python(),
        _check_binary("ffmpeg"),
        _check_binary("ffprobe"),
        *_check_encoders(),
        _check_data_dir(base_dir),
        _check_key(base_dir),
    ]
    return checks

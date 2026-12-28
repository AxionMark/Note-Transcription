"""环境自检：把新用户第一次跑起来会踩的坑集中在这里报出来（决策记录第 8 节）。"""

from __future__ import annotations

import platform
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import tools
from .config import Provider, describe_key, describe_key_search, find_api_key, load_provider
from .transcode import encoder_available, list_encoders
from .transcribe import chunk_format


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
    exe = tools.which(tool)
    if exe is None:
        return Check(
            tool,
            False,
            "PATH 和常见安装目录都没找到",
            "安装 ffmpeg 后重开终端，确认 ffmpeg -version 能跑；"
            "不想改 PATH 就把 ffmpeg.exe 和 ffprobe.exe 放进数据目录的 tools 子目录。",
        )
    raw = _text([exe, "-version"], timeout=15)
    return Check(tool, True, f"{_version(raw)}  {exe}")


def _check_encoders() -> list[Check]:
    exe = tools.which("ffmpeg")
    if exe is None:
        return [Check("编码器", False, "ffmpeg 缺失，跳过检查", "先装 ffmpeg。")]
    encoders = list_encoders()
    checks = []
    for name in ("libx264", "aac"):
        found = encoder_available(encoders, name)
        checks.append(
            Check(
                f"编码器 {name}",
                found,
                "可用" if found else "这个 ffmpeg 构建里没有",
                "" if found else "换一个带 x264 的构建，Windows 可用 gyan.dev 或 BtbN 的 full 版。",
            )
        )
    checks.append(_check_upload_format(encoders))
    return checks


def _check_upload_format(encoders: str) -> Check:
    """没有 lame 也能转写，只是流量大几倍，值得单独说一声。"""
    fmt = chunk_format(encoder_available(encoders, "libmp3lame"))
    return Check(
        "切片上传格式",
        True,
        f"{fmt.describe}  预计 {fmt.megabytes_per_hour} MB/小时",
        "" if fmt.name == "mp3" else "装带 lame 的 ffmpeg（gyan.dev 或 BtbN 的 full 版）能省下这么多流量。",
    )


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


def _check_provider(provider: Provider) -> Check:
    reachable = provider.base_url.startswith(("http://", "https://"))
    if not reachable:
        return Check(
            "转写服务",
            False,
            f"接口地址不合法：{provider.base_url}",
            "NT_ASR_BASE_URL 要写成 http:// 或 https:// 开头的完整地址。",
            blocks_transcribe=True,
        )
    megabytes = provider.max_bytes // (1024 * 1024)
    minutes = provider.max_seconds // 60
    return Check(
        "转写服务",
        True,
        f"{provider.label}  {provider.model}  {provider.base_url}  单次上限 {megabytes} MB/{minutes} 分钟",
    )


def _check_key(base_dir: Path, provider: Provider) -> Check:
    value, source = find_api_key(provider, base_dir)
    if value is None:
        where = (
            f"去 {provider.key_page} 建一个 key"
            if provider.key_page
            else "在你配置的转写服务里建一个 key"
        )
        return Check(
            "转写 API key",
            False,
            "没找到",
            f"{describe_key_search(provider, base_dir)}{where}，在 {base_dir / '.env'} 里写一行 "
            f"{provider.key_names[0]}=sk-你的key（完整示例见仓库里的 .env.example），"
            "这个位置在任何目录运行都读得到。只影响转写。",
            blocks_transcribe=True,
        )
    return Check("转写 API key", True, f"{describe_key(value)}  来源 {source}")


def run(base_dir: Path) -> list[Check]:
    provider = load_provider(base_dir)
    checks = [
        _check_python(),
        _check_binary("ffmpeg"),
        _check_binary("ffprobe"),
        *_check_encoders(),
        _check_data_dir(base_dir),
        _check_provider(provider),
        _check_key(base_dir, provider),
    ]
    return checks

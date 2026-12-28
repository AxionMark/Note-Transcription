"""本机 ffmpeg / ffprobe 的查找。

命令行用户通常已经把它放进 PATH；桌面用户未必——用 winget 或绿色包装完，PATH
经常没刷新。桌面入口靠这里多翻几个安装器常放的目录，实在找不到才让用户去装
（工单 #9：不内置 ffmpeg）。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

# 数据目录下的这个子目录留给用户自己放 exe，指引里会写它。
TOOL_SUBDIR = "tools"

# 装完不改 PATH 时最可能的落点，按「更像用户刚装的」排序。
_WIN_PACKAGES = "Microsoft/WinGet/Packages"

# 数据目录由 storage.data_dir() 报进来，好让 <数据目录>/tools 这个手动落点生效。
_search_dir: Path | None = None


def set_search_dir(base_dir: Path | None) -> None:
    global _search_dir
    _search_dir = Path(base_dir) if base_dir is not None else None


def _dedupe(dirs: list[Path]) -> list[Path]:
    seen: set[str] = set()
    out: list[Path] = []
    for folder in dirs:
        key = str(folder).casefold() if os.name == "nt" else str(folder)
        if key not in seen:
            seen.add(key)
            out.append(folder)
    return out


def extra_dirs(base_dir: Path | None = None) -> list[Path]:
    """PATH 之外还要翻的目录。不存在的会被滤掉，所以这个函数可以随时调。"""
    dirs: list[Path] = []
    for root in (base_dir, _search_dir):
        if root is not None:
            dirs.append(Path(root) / TOOL_SUBDIR)
    if os.name != "nt":
        return [folder for folder in dirs if folder.is_dir()]

    local = os.environ.get("LOCALAPPDATA")
    home = Path.home()
    if local:
        root = Path(local)
        dirs.append(root / "Microsoft" / "WinGet" / "Links")
        dirs.extend(sorted(root.glob(f"{_WIN_PACKAGES}/Gyan.FFmpeg*/ffmpeg*/bin")))
        dirs.extend(sorted(root.glob(f"{_WIN_PACKAGES}/*/bin")))
    dirs.append(home / "scoop" / "apps" / "ffmpeg" / "current" / "bin")
    for name in ("ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(name)
        if root:
            dirs.append(Path(root) / "ffmpeg" / "bin")
    program_data = os.environ.get("ProgramData")
    if program_data:
        dirs.append(Path(program_data) / "chocolatey" / "bin")
    dirs.append(Path(os.environ.get("SystemDrive", "C:")) / "ffmpeg" / "bin")
    return [folder for folder in _dedupe(dirs) if folder.is_dir()]


def which(name: str, base_dir: Path | None = None) -> str | None:
    """先认 PATH，再认 extra_dirs。找到就回绝对路径，找不到回 None。"""
    found = shutil.which(name)
    if found:
        return found
    for folder in extra_dirs(base_dir):
        hit = shutil.which(name, path=str(folder))
        if hit:
            return hit
    return None


def in_path(name: str) -> bool:
    return shutil.which(name) is not None


def describe(name: str, exe: str | None) -> str:
    """给 doctor 和桌面提示用的一句话说清是从哪儿找到的。"""
    if exe is None:
        return "missing"
    if in_path(name):
        return "PATH"
    return str(Path(exe).parent)

"""本地上传文件命名、分块接收与按内容去重。"""

from __future__ import annotations

import hashlib
import os
import re
import urllib.parse
import uuid
from pathlib import Path

from . import i18n
from .storage import UPLOAD_SUBDIR

MAX_UPLOAD = 2 * 1024**3
UPLOAD_CHUNK = 1024 * 1024
UPLOAD_SUFFIXES = {
    ".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".ts", ".mpg", ".flv", ".wmv",
    ".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg",
}
UNSAFE = re.compile(r"[^\w.\-]+")


class UploadAborted(Exception):
    """上传中途出问题，status 是回给浏览器的状态码。"""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def safe_file_name(raw) -> str:
    """只取最后一段路径，中文照常保留，目录和 .. 带不进来。"""
    tail = urllib.parse.unquote(str(raw or "")).replace("\\", "/").rsplit("/", 1)[-1]
    return (UNSAFE.sub("_", tail).strip("._") or "上传的视频")[:80]


def receive(stream, base_dir: Path, name: str, length: int, lang: str) -> Path:
    folder = base_dir / UPLOAD_SUBDIR
    folder.mkdir(parents=True, exist_ok=True)
    scratch = folder / f".part-{uuid.uuid4().hex[:8]}"
    digest = hashlib.sha1()
    received = 0
    try:
        with scratch.open("wb") as handle:
            while received < length:
                block = stream.read(min(UPLOAD_CHUNK, length - received))
                if not block:
                    raise UploadAborted(
                        400, i18n.t("err.cut", lang, got=received, total=length)
                    )
                digest.update(block)
                handle.write(block)
                received += len(block)
        final = folder / digest.hexdigest()[:12] / name
        final.parent.mkdir(parents=True, exist_ok=True)
        if not final.is_file():
            os.replace(scratch, final)
        return final
    except OSError as exc:
        raise UploadAborted(500, i18n.t("err.disk", lang, exc=exc)) from exc
    finally:
        scratch.unlink(missing_ok=True)

"""数据落盘：用户数据目录、项目目录与 source.json。"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import tools
from .probe import MediaInfo

SCHEMA_VERSION = 1
DATA_DIR_ENV = "NT_DATA_DIR"
SOURCE_FILE = "source.json"
TRANSCRIPT_FILE = "transcript.json"
VIDEO_SUBDIR = "videos"
UPLOAD_SUBDIR = "uploads"

DATA_DIR_HELP = (
    f"数据目录，默认 {os.path.join('~', '.note-transcription')}（可用环境变量 NT_DATA_DIR 覆盖）"
)


def data_dir(override: str | os.PathLike[str] | None = None) -> Path:
    """数据目录固定在仓库之外，见决策记录第 7 节。"""
    chosen = override or os.environ.get(DATA_DIR_ENV)
    resolved = Path(chosen).expanduser().resolve() if chosen else Path.home() / ".note-transcription"
    # 数据目录一旦定下，<数据目录>/tools 就成了 ffmpeg 的候选落点（工单 #9）。
    tools.set_search_dir(resolved)
    return resolved


def project_id(video_path: Path) -> str:
    # Windows 路径大小写不敏感，统一 casefold 后同一文件才能得到同一个 id。
    key = str(video_path).casefold().encode("utf-8")
    return hashlib.sha1(key).hexdigest()[:12]


def _timestamp(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


def now_stamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def build_record(
    video_path: Path,
    info: MediaInfo,
    stat: os.stat_result,
    project_root: Path,
    previous: dict | None = None,
) -> dict:
    now = now_stamp()
    old_source = (previous or {}).get("source") or {}
    # 源文件被换过，上一轮的转码产物就不能再算数。
    unchanged = old_source.get("size_bytes") == stat.st_size and old_source.get(
        "modified_at"
    ) == _timestamp(stat.st_mtime)
    return {
        "schema_version": SCHEMA_VERSION,
        "id": project_root.name,
        "created_at": (previous or {}).get("created_at") or now,
        "updated_at": now,
        "source": {
            "path": str(video_path),
            "file_name": video_path.name,
            "size_bytes": stat.st_size,
            "modified_at": _timestamp(stat.st_mtime),
        },
        "media": {
            "duration_seconds": info.duration_seconds,
            "width": info.width,
            "height": info.height,
            "video_codec": info.video_codec,
            "pixel_format": info.pixel_format,
            "audio_codec": info.audio_codec,
            "has_audio": info.has_audio,
            "container": info.format_name,
        },
        "artifacts": (previous or {}).get("artifacts", {}) if unchanged else {},
    }


@dataclass
class Project:
    root: Path

    @property
    def source_file(self) -> Path:
        return self.root / SOURCE_FILE

    def read_json(self, name: str) -> dict | None:
        path = self.root / name
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def write_text(self, name: str, payload: str) -> None:
        """全项目唯一的落盘写入：先写临时文件再改名，中断不会留下半份文件。

        newline="\n" 是故意的：Windows 默认会把换行写成 CRLF，导出的字节就和文件不一致了。
        """
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / name
        temp = target.with_name(target.name + ".tmp")
        temp.write_text(payload, encoding="utf-8", newline="\n")
        os.replace(temp, target)

    def write_json(self, name: str, payload: dict) -> None:
        self.write_text(name, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    def read_source(self) -> dict | None:
        return self.read_json(SOURCE_FILE)

    def write_source(self, record: dict) -> None:
        self.write_json(SOURCE_FILE, record)


def open_project(video_path: Path, base_dir: Path) -> Project:
    return Project(base_dir / VIDEO_SUBDIR / project_id(video_path))


def list_projects(base_dir: Path) -> list[Project]:
    folder = base_dir / VIDEO_SUBDIR
    if not folder.is_dir():
        return []
    return [Project(path) for path in sorted(folder.iterdir()) if (path / SOURCE_FILE).is_file()]

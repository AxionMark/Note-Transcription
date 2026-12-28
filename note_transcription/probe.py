"""调用 ffprobe 读取视频元信息。"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import tools
from .i18n import DEFAULT, t


class ProbeError(Exception):
    """文件无法作为视频读取。"""


@dataclass(frozen=True)
class MediaInfo:
    duration_seconds: float | None
    width: int | None
    height: int | None
    video_codec: str | None
    pixel_format: str | None
    audio_codec: str | None
    has_audio: bool
    format_name: str


def _number(value: object) -> float | None:
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def probe(
    video_path: Path,
    ffprobe: str | None = None,
    require_video: bool = True,
    lang: str = DEFAULT,
) -> MediaInfo:
    exe = ffprobe or tools.which("ffprobe")
    if exe is None:
        raise ProbeError(t("probe.no_ffprobe", lang))

    command = [
        exe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ProbeError(t("probe.timeout", lang, name=video_path.name)) from exc

    if result.returncode != 0:
        detail = (result.stderr or "").strip() or t("probe.exit", lang, code=result.returncode)
        raise ProbeError(t("probe.unreadable", lang, name=video_path.name, detail=detail))

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeError(t("probe.bad_json", lang, name=video_path.name)) from exc

    streams = payload.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        if require_video:
            raise ProbeError(t("probe.no_video", lang, name=video_path.name))
        if audio is None:
            raise ProbeError(t("probe.no_tracks", lang, name=video_path.name))

    fmt = payload.get("format") or {}
    reference = video or audio

    return MediaInfo(
        duration_seconds=_number(fmt.get("duration")) or _number(reference.get("duration")),
        width=video.get("width") if video else None,
        height=video.get("height") if video else None,
        video_codec=video.get("codec_name") if video else None,
        pixel_format=video.get("pix_fmt") if video else None,
        audio_codec=audio.get("codec_name") if audio else None,
        has_audio=audio is not None,
        format_name=fmt.get("format_name") or "",
    )

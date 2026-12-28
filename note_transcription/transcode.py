"""一次 ffmpeg 调用同时产出浏览器可播的 mp4 和转写用的 wav。"""

from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from . import tools
from .i18n import DEFAULT, t
from .probe import MediaInfo, ProbeError, probe
from .storage import now_stamp

PLAYBACK_FILE = "playback.mp4"
AUDIO_FILE = "audio.wav"
SAMPLE_RATE = 16000
COPY_SAFE_PIXEL_FORMATS = {"yuv420p", "yuvj420p"}


class TranscodeError(Exception):
    """ffmpeg 缺失、失败或产物不可用。"""


@dataclass(frozen=True)
class Prepared:
    playback: dict
    audio: dict | None
    elapsed_seconds: float
    silent: bool


def list_encoders() -> str:
    """当前 ffmpeg 构建的编码器清单，找不到或问不出 ffmpeg 时返回空串。"""
    exe = tools.which("ffmpeg")
    if exe is None:
        return ""
    try:
        result = subprocess.run(
            [exe, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout or ""


def encoder_available(encoders: str, name: str) -> bool:
    return re.search(rf"^\s*\S{{6}}\s+{re.escape(name)}\b", encoders, re.M) is not None


def _run_ffmpeg(args: list[str], lang: str = DEFAULT) -> None:
    exe = tools.which("ffmpeg")
    if exe is None:
        raise TranscodeError(t("tc.no_ffmpeg", lang))
    command = [exe, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *args]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or "").strip() or t("tc.exit", lang, code=result.returncode)
        raise TranscodeError(detail)


def _probe_output(part: Path, name: str, require_video: bool = True, lang: str = DEFAULT) -> MediaInfo:
    if not part.exists() or part.stat().st_size == 0:
        raise TranscodeError(t("tc.no_output", lang, name=name))
    try:
        return probe(part, require_video=require_video, lang=lang)
    except ProbeError as exc:
        raise TranscodeError(t("tc.reread", lang, name=name, exc=exc)) from exc


def _discard(parts: list[Path]) -> None:
    for part in parts:
        if part.exists():
            part.unlink()


def _artifact(path: Path, **extra: object) -> dict:
    return {"file": path.name, "size_bytes": path.stat().st_size, **extra}


def artifacts_exist(record: dict, project_root: Path) -> bool:
    artifacts = record.get("artifacts") or {}
    required = ["playback"] + (["audio"] if record["media"]["has_audio"] else [])
    for key in required:
        entry = artifacts.get(key)
        if entry is None or not (project_root / entry["file"]).exists():
            return False
    return True


def _video_copy_supported(info: MediaInfo) -> bool:
    return info.video_codec == "h264" and info.pixel_format in COPY_SAFE_PIXEL_FORMATS


def prepare(video_path: Path, project_root: Path, info: MediaInfo, lang: str = DEFAULT) -> Prepared:
    """源文件已是 H.264/yuv420p 时直接复制视频流，避免整片重编码。"""
    playback = project_root / PLAYBACK_FILE
    audio = project_root / AUDIO_FILE
    part_playback = playback.with_name(playback.name + ".part")
    part_audio = audio.with_name(audio.name + ".part")

    if _video_copy_supported(info):
        video_flags, video_mode = ["-c:v", "copy"], "copy"
    else:
        video_flags = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]
        video_mode = "libx264"

    args = ["-i", str(video_path), "-map", "0:v:0", *video_flags]
    if info.has_audio:
        if info.audio_codec == "aac":
            audio_flags, audio_mode = ["-c:a", "copy"], "copy"
        else:
            audio_flags, audio_mode = ["-c:a", "aac", "-b:a", "160k"], "aac"
        args += ["-map", "0:a:0", *audio_flags]
    else:
        audio_flags, audio_mode = [], None
        args += ["-an"]
    args += ["-sn", "-dn", "-movflags", "+faststart", "-f", "mp4", str(part_playback)]

    if info.has_audio:
        args += [
            "-map", "0:a:0", "-vn", "-sn", "-dn",
            "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le",
            "-f", "wav", str(part_audio),
        ]

    started = now_stamp()
    clock = time.monotonic()
    parts = [part_playback] + ([part_audio] if info.has_audio else [])
    try:
        _run_ffmpeg(args, lang)
        playback_info = _probe_output(part_playback, playback.name, lang=lang)
        if playback_info.video_codec != "h264":
            raise TranscodeError(
                t("tc.bad_video_codec", lang, name=playback.name, codec=playback_info.video_codec)
            )
        if info.has_audio and playback_info.audio_codec != "aac":
            raise TranscodeError(
                t("tc.bad_audio_codec", lang, name=playback.name, codec=playback_info.audio_codec)
            )
        if info.has_audio:
            _probe_output(part_audio, audio.name, require_video=False, lang=lang)
        os.replace(part_playback, playback)
        if info.has_audio:
            os.replace(part_audio, audio)
    except (TranscodeError, ProbeError, OSError, KeyboardInterrupt) as exc:
        _discard(parts)
        if isinstance(exc, KeyboardInterrupt):
            raise TranscodeError(t("tc.interrupted", lang)) from exc
        raise
    elapsed = round(time.monotonic() - clock, 1)
    if not info.has_audio and audio.exists():
        # 换过素材后可能留下上一轮的 wav，留着会让转写阶段拿错文件。
        audio.unlink()

    return Prepared(
        playback=_artifact(
            playback,
            duration_seconds=playback_info.duration_seconds,
            width=playback_info.width,
            height=playback_info.height,
            video_codec=playback_info.video_codec,
            video_mode=video_mode,
            audio_codec=playback_info.audio_codec,
            audio_mode=audio_mode,
            prepared_at=started,
        ),
        audio=_artifact(audio, sample_rate=SAMPLE_RATE, channels=1) if info.has_audio else None,
        elapsed_seconds=elapsed,
        silent=not info.has_audio,
    )

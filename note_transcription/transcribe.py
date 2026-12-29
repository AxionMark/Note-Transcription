"""切片 → 并发上传 → 按偏移合并成 transcript.json（决策记录第 4 节）。"""

from __future__ import annotations

import hashlib
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from . import align, asr, tools
from .align import number_sentences
from .config import Provider
from .i18n import DEFAULT, t
from .probe import probe
from .storage import TRANSCRIPT_FILE, Project, now_stamp
from .transcode import AUDIO_FILE, SAMPLE_RATE, encoder_available, list_encoders

CACHE_FILE = ".transcribe-cache.json"
TARGET_SECONDS = 25.0
MIN_CHUNK_SECONDS = 8.0
TAIL_SECONDS = 2.0
MAX_SILENCE_PULL = 10.0
SILENCE_DB = -35.0
SILENCE_MIN_HOLD = 0.25
# 句子边界用的停顿阈值：比切片松一档，否则连续讲话几乎没有可吸附的点。
GAP_DB = -25.0
GAP_MIN_HOLD = 0.12
MAX_WORKERS = 4
MP3_KBPS = 48


@dataclass(frozen=True)
class ChunkFormat:
    name: str
    suffix: str
    mime: str
    bytes_per_second: int
    describe: str
    flags: tuple[str, ...]

    @property
    def megabytes_per_hour(self) -> int:
        return round(self.bytes_per_second * 3600 / (1024 * 1024))


MP3_FORMAT = ChunkFormat(
    "mp3", ".mp3", "audio/mpeg", MP3_KBPS * 1000 // 8, f"mp3 {MP3_KBPS}k 压缩",
    ("-c:a", "libmp3lame", "-b:a", f"{MP3_KBPS}k"),
)
WAV_FORMAT = ChunkFormat(
    "wav", ".wav", "audio/wav", SAMPLE_RATE * 2, "wav 未压缩", ("-c:a", "pcm_s16le")
)


def chunk_format(lame_available: bool) -> ChunkFormat:
    """优先压成 mp3；构建里没有 lame 就退回 wav，宁可多花流量也要能跑。"""
    return MP3_FORMAT if lame_available else WAV_FORMAT


class TranscribeError(Exception):
    """ffmpeg 缺失、切片失败或服务商不可用。"""


@dataclass(frozen=True)
class Chunk:
    index: int
    start: float
    end: float

    @property
    def duration(self) -> float:
        return round(self.end - self.start, 3)


@dataclass
class Stats:
    total: int = 0
    uploaded: int = 0
    cached: int = 0
    empty: int = 0
    bytes_sent: int = 0
    elapsed_seconds: float = 0.0


@dataclass
class Result:
    segments: list
    stats: Stats


@dataclass(frozen=True)
class Plan:
    chunks: list[Chunk]
    duration: float
    audio: Path
    fmt: ChunkFormat
    silence: tuple[float, ...] = ()
    gaps: tuple[float, ...] = ()


def _ffmpeg_exe(lang: str = DEFAULT) -> str:
    exe = tools.which("ffmpeg")
    if exe is None:
        raise TranscribeError(t("tr.no_ffmpeg", lang))
    return exe


def silence_points(
    audio: Path, db: float = SILENCE_DB, hold: float = SILENCE_MIN_HOLD, lang: str = DEFAULT
) -> list[float]:
    """静音区间的中点，切在这里不会掐断说话。"""
    result = subprocess.run(
        [
            _ffmpeg_exe(lang), "-hide_banner", "-nostdin", "-loglevel", "info",
            "-i", str(audio),
            "-af", f"silencedetect=noise={db}dB:d={hold}",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    def numbers(pattern: str) -> list[float]:
        return [float(match) for match in re.findall(pattern, result.stderr or "")]

    starts = numbers(r"silence_start:\s*(-?[\d.]+)")
    ends = numbers(r"silence_end:\s*(-?[\d.]+)")
    return sorted({round((start + end) / 2, 3) for start, end in zip(starts, ends)})


def speech_gaps(audio: Path, lang: str = DEFAULT) -> list[float]:
    """说话之间的短停顿，用来给句子边界校一下时间。

    切片用的阈值很严（真要静下来 0.25 秒），连续讲话的素材整份只找得出几处，
    句级对齐撑不起来，所以这里单独放宽一档。
    """
    return silence_points(audio, GAP_DB, GAP_MIN_HOLD)


def _pick_cut(points: list[float], want: float, floor: float, ceiling: float) -> float:
    """只接受离目标点不远于 MAX_SILENCE_PULL 的静音，否则切在目标点。

    放任远处的静音会把一段拉成 120 秒，粒度比掐断一句话更糟。
    """
    inside = [
        point
        for point in points
        if floor <= point <= ceiling and abs(point - want) <= MAX_SILENCE_PULL
    ]
    if not inside:
        return round(min(want, ceiling), 3)
    return round(min(inside, key=lambda point: abs(point - want)), 3)


def plan_chunks(
    duration: float, points: list[float], max_seconds: float, lang: str = DEFAULT
) -> list[Chunk]:
    """按 TARGET_SECONDS 规划切点，同时不越过服务商单次上限。"""
    if duration <= 0:
        raise TranscribeError(t("tr.no_duration", lang))
    duration = round(duration, 3)
    chunks: list[Chunk] = []
    cursor = 0.0
    while True:
        ceiling = min(cursor + max_seconds, duration - TAIL_SECONDS)
        # 尾段也得够长，否则这一刀不如不切：上界先被 duration - MIN_CHUNK 收住。
        limit = min(ceiling, duration - MIN_CHUNK_SECONDS)
        if limit <= cursor + MIN_CHUNK_SECONDS:
            chunks.append(Chunk(len(chunks) + 1, round(cursor, 3), duration))
            break
        want = min(cursor + TARGET_SECONDS, limit)
        cut = _pick_cut(points, want, cursor + MIN_CHUNK_SECONDS, limit)
        chunks.append(Chunk(len(chunks) + 1, round(cursor, 3), cut))
        cursor = cut
    return chunks


def chunk_bytes(audio: Path, chunk: Chunk, fmt: ChunkFormat, lang: str = DEFAULT) -> bytes:
    """把一段音频取成字节，不落临时文件。"""
    result = subprocess.run(
        [
            _ffmpeg_exe(lang), "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
            "-ss", f"{chunk.start:.3f}", "-t", f"{chunk.duration:.3f}", "-i", str(audio),
            "-vn", "-sn", "-dn", "-map_metadata", "-1", "-ac", "1", "-ar", str(SAMPLE_RATE),
            *fmt.flags, "-f", fmt.name, "pipe:1",
        ],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or b"").decode("utf-8", "replace").strip()
        raise TranscribeError(
            t(
                "tr.cut_fail",
                lang,
                index=chunk.index,
                detail=detail or t("tc.exit", lang, code=result.returncode),
            )
        )
    if not result.stdout:
        raise TranscribeError(t("tr.cut_empty", lang, index=chunk.index))
    return result.stdout


def _signature(provider: Provider, audio: Path, fmt: ChunkFormat, lang: str = DEFAULT) -> str:
    settings = (provider.base_url, provider.model, fmt.name)
    if provider.word_timestamps:
        settings += ("word-timestamps",)
    digest = hashlib.sha256(repr(settings).encode("utf-8") + b"\0")
    try:
        with audio.open("rb") as stream:
            while block := stream.read(1024 * 1024):
                digest.update(block)
    except OSError as exc:
        raise TranscribeError(t("tr.cache_read", lang, exc=exc)) from exc
    return digest.hexdigest()


def _load_cache(project: Project, signature: str, plan: list) -> dict[int, dict]:
    cache = project.read_json(CACHE_FILE)
    if not cache or cache.get("signature") != signature or cache.get("plan") != plan:
        return {}
    done = cache.get("chunks") or {}
    return {
        int(key): {"text": value, "words": None} if isinstance(value, str) else value
        for key, value in done.items()
        if isinstance(value, str) or (isinstance(value, dict) and isinstance(value.get("text"), str))
    }


def _save_cache(project: Project, signature: str, plan: list, done: dict[int, dict]) -> None:
    project.write_json(
        CACHE_FILE,
        {"signature": signature, "plan": plan,
         "chunks": {str(k): v if v.get("words") else v["text"] for k, v in sorted(done.items())}},
    )


def build_plan(project: Project, provider: Provider, lang: str = DEFAULT) -> Plan:
    """扫描静音点并给出切片计划，全程不联网。"""
    audio = project.root / AUDIO_FILE
    if not audio.is_file():
        raise TranscribeError(t("tr.no_audio", lang, file=AUDIO_FILE))
    info = probe(audio, require_video=False, lang=lang)
    if not info.duration_seconds:
        raise TranscribeError(t("tr.audio_no_duration", lang, file=AUDIO_FILE))
    fmt = chunk_format(encoder_available(list_encoders(), "libmp3lame"))
    max_seconds = min(float(provider.max_seconds), provider.max_bytes / fmt.bytes_per_second)
    points = silence_points(audio, lang=lang)
    return Plan(
        chunks=plan_chunks(info.duration_seconds, points, max_seconds, lang),
        duration=info.duration_seconds,
        audio=audio,
        fmt=fmt,
        silence=tuple(points),
        gaps=tuple(speech_gaps(audio, lang)),
    )


def cached_indices(
    project: Project,
    provider: Provider,
    plan: Plan,
    force: bool = False,
    lang: str = DEFAULT,
) -> set[int]:
    """不联网查出本次会命中缓存的片段编号；force 时全部重传。"""
    if force:
        return set()
    spans = [[chunk.start, chunk.end] for chunk in plan.chunks]
    done = _load_cache(project, _signature(provider, plan.audio, plan.fmt, lang), spans)
    return {chunk.index for chunk in plan.chunks if chunk.index in done}


def run(
    project: Project,
    provider: Provider,
    api_key: str,
    force: bool = False,
    workers: int | None = None,
    on_progress=None,
    on_plan=None,
    lang: str = DEFAULT,
) -> Result:
    """转写整个项目，写出 transcript.json，中断后重跑只补没完成的片段。"""
    workers = workers or MAX_WORKERS
    planned = build_plan(project, provider, lang)
    chunks, audio, fmt = planned.chunks, planned.audio, planned.fmt
    if on_plan is not None:
        on_plan(planned)
    spans = [[chunk.start, chunk.end] for chunk in chunks]
    signature = _signature(provider, audio, fmt, lang)
    done: dict[int, dict] = {} if force else _load_cache(project, signature, spans)

    stats = Stats(total=len(chunks))
    lock = threading.Lock()
    abort = threading.Event()
    errors: list[str] = []
    started = time.monotonic()

    def report(chunk: Chunk, from_cache: bool) -> None:
        if on_progress is not None:
            with lock:
                finished = stats.cached + stats.uploaded
            on_progress(finished, stats.total, chunk, from_cache)

    def handle(chunk: Chunk) -> None:
        if abort.is_set():
            return
        with lock:
            if chunk.index in done:
                stats.cached += 1
                cached_text = True
            else:
                cached_text = False
        if cached_text:
            report(chunk, True)
            return
        try:
            data = chunk_bytes(audio, chunk, fmt, lang)
            response = asr.transcribe(
                provider, api_key, data, f"chunk{fmt.suffix}", fmt.mime, lang=lang, with_words=True
            )
        except (TranscribeError, asr.AsrError, OSError) as exc:
            abort.set()
            errors.append(t("tr.failed_chunk", lang, index=chunk.index, total=stats.total, exc=exc))
            return
        with lock:
            done[chunk.index] = response
            stats.uploaded += 1
            stats.bytes_sent += len(data)
            _save_cache(project, signature, spans, done)
        report(chunk, False)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(handle, chunks))

    if errors:
        raise TranscribeError(
            t("tr.partial", lang, first=errors[0], done=len(done), total=stats.total)
        )

    stats.elapsed_seconds = round(time.monotonic() - started, 1)
    sentences = number_sentences(
        [(chunk.start, chunk.end, done[chunk.index]["text"]) for chunk in chunks], list(planned.gaps),
        [done[chunk.index].get("words") for chunk in chunks],
    )
    by_chunk: dict[int, list] = {chunk.index: [] for chunk in chunks}
    for sentence in sentences:
        by_chunk[sentence["seg"]].append(sentence)
    segments = []
    for chunk in chunks:
        text = done[chunk.index]["text"]
        if not text:
            stats.empty += 1
        segments.append({"index": chunk.index, "start": chunk.start, "end": chunk.end,
                         "duration": chunk.duration, "text": text,
                         "sentences": by_chunk[chunk.index]})

    payload = {
        "schema_version": 3 if any(s.get("words") for s in sentences) else 2,
        "id": project.root.name,
        "created_at": now_stamp(),
        "provider": {"label": provider.label, "model": provider.model, "base_url": provider.base_url},
        "upload": {"format": fmt.name, "bytes_per_second": fmt.bytes_per_second},
        "audio": {"file": AUDIO_FILE, "size_bytes": audio.stat().st_size,
                  "sample_rate": SAMPLE_RATE, "duration_seconds": planned.duration},
        # 未取得有效词时间时，句级边界仍按本地字数和静音推导。
        "alignment": {"sentences": len(sentences), "max_pull_seconds": align.MAX_ALIGN_PULL},
        "segments": segments,
        "stats": asdict(stats),
    }
    project.write_json(TRANSCRIPT_FILE, payload)
    return Result(segments=segments, stats=stats)

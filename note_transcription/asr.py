"""调用 OpenAI 兼容的 /audio/transcriptions 接口，只用标准库。"""

from __future__ import annotations

import json
import secrets
import time
import urllib.error
import urllib.request

from .config import Provider
from .i18n import DEFAULT, t

RETRY_STATUS = {408, 429, 500, 502, 503, 504}
MAX_MESSAGE_CHARS = 220

# SenseVoice 会把背景音和情绪写成 emoji 混进正文（实测 🎼 表示音乐、😊 表示开心）。
# 这些不是台词，进了笔记和导出就是噪音，在清理阶段直接剥掉。
DECORATION_RANGES = (
    (0x1F000, 0x1FAFF),  # 表情与各类 pictograph：🎼 🎵 😀
    (0x2600, 0x27BF),    # 杂项符号与装饰符：☀ ✨
    (0x2B00, 0x2BFF),    # ⭐ 一类
    (0xFE00, 0xFE0F),    # 变体选择符
    (0x200D, 0x200D),    # 零宽连接符，拼合 emoji 用
)


class AsrError(Exception):
    """网络、鉴权或响应格式的问题，消息里不出现 key。"""


class AsrRetry(Exception):
    """值得再试一次的临时故障。"""


def error_detail(payload: bytes) -> str:
    raw = payload.decode("utf-8", "replace").strip()
    text = raw
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if isinstance(body, dict):
        for key in ("message", "error", "detail"):
            value = body.get(key)
            if isinstance(value, str) and value.strip():
                text = value
                break
            if isinstance(value, dict) and isinstance(value.get("message"), str):
                text = value["message"]
                break
    compact = " ".join(text.split())
    return compact if len(compact) <= MAX_MESSAGE_CHARS else compact[:MAX_MESSAGE_CHARS] + "…"


def build_multipart(
    model: str, audio: bytes, filename: str, content_type: str, word_timestamps: bool = False
) -> tuple[bytes, str]:
    boundary = "----nt" + secrets.token_hex(16)
    parts = bytearray()
    options = ""
    if word_timestamps:
        for name, value in (("response_format", "verbose_json"), ("timestamp_granularities[]", "word")):
            options += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
    parts += (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="model"\r\n\r\n'
        f"{model}\r\n"
        f"{options}"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8")
    parts += audio
    parts += f"\r\n--{boundary}--\r\n".encode("utf-8")
    return bytes(parts), boundary


def clean_text(text: str) -> str:
    """剥掉服务商塞进正文的表情符号，再把多余空白压成一个空格。"""
    kept = "".join(ch for ch in text if not any(lo <= ord(ch) <= hi for lo, hi in DECORATION_RANGES))
    return " ".join(kept.split())


def _post(
    url: str, api_key: str, body: bytes, boundary: str, timeout: float, lang: str = DEFAULT
) -> dict:
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "note-transcription",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = error_detail(exc.read())
        if exc.code in RETRY_STATUS:
            raise AsrRetry(t("net.status", lang, code=exc.code, detail=detail)) from exc
        raise AsrError(t("net.status", lang, code=exc.code, detail=detail)) from exc
    except UnicodeEncodeError as exc:
        raise AsrError(t("net.header", lang, exc=exc)) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise AsrRetry(t("net.failed", lang, exc=exc)) from exc


def transcribe(
    provider: Provider,
    api_key: str,
    audio: bytes,
    filename: str,
    content_type: str,
    timeout: float = 180.0,
    attempts: int = 3,
    backoff: float = 2.0,
    sleep=time.sleep,
    lang: str = DEFAULT,
    *,
    with_words: bool = False,
) -> str | dict:
    """返回整理过的文本；流水线用 with_words 同时读取可选词时间，默认仍返回 str。"""
    if not provider.base_url.startswith(("http://", "https://")):
        raise AsrError(t("net.url", lang, url=provider.base_url))
    if not api_key:
        raise AsrError(t("asr.no_key", lang))

    url = provider.base_url.rstrip("/") + "/audio/transcriptions"
    body, boundary = build_multipart(provider.model, audio, filename, content_type, provider.word_timestamps)
    payload: dict = {}
    for attempt in range(1, attempts + 1):
        try:
            payload = _post(url, api_key, body, boundary, timeout, lang)
            break
        except AsrRetry as exc:
            if attempt == attempts:
                raise AsrError(t("net.retry", lang, attempts=attempts, exc=exc)) from exc
            sleep(backoff * attempt)

    if not isinstance(payload, dict) or "text" not in payload:
        fields = ", ".join(sorted(payload)) if isinstance(payload, dict) else t("pl.none", lang)
        raise AsrError(t("asr.no_text", lang, fields=fields))
    text = payload["text"]
    if not isinstance(text, str):
        raise AsrError(t("asr.text_type", lang, type=type(text).__name__))
    text = clean_text(text)
    if with_words:
        return {"text": text, "words": payload.get("words") if provider.word_timestamps else None}
    return text

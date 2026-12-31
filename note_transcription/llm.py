"""调用语言模型写笔记：OpenAI 兼容 /chat/completions 与 Anthropic /messages，只用标准库。见决策记录第 5 节。"""

from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import replace

from .asr import RETRY_STATUS, error_detail
from .config import LlmProvider
from .i18n import DEFAULT, t

ANTHROPIC_VERSION = "2023-06-01"


class LlmError(Exception):
    """网络、鉴权或响应格式的问题，消息里不出现 key。"""


class LlmRetry(Exception):
    """值得再试一次的临时故障。"""


def endpoint(provider: LlmProvider) -> str:
    """两种接入路径共用 provider.base_url 配置，只是端点不同。"""
    if provider.api == "anthropic":
        return provider.base_url.rstrip("/") + "/messages"
    return provider.base_url.rstrip("/") + "/chat/completions"


def _split_system(messages: list[dict]) -> tuple[str, list[dict]]:
    """Anthropic 的 system 是顶层字段，messages 里只能出现 user / assistant。"""
    system = "\n\n".join(
        message["content"]
        for message in messages
        if message.get("role") == "system" and message.get("content")
    )
    rest = [
        {"role": message["role"], "content": message["content"]}
        for message in messages
        if message.get("role") != "system"
    ]
    return system, rest


def build_request(provider: LlmProvider, messages: list[dict], temperature: float) -> bytes:
    if provider.api == "anthropic":
        system, rest = _split_system(messages)
        payload: dict = {
            "model": provider.model,
            "messages": rest,
            "temperature": temperature,
            "max_tokens": provider.max_tokens,
            "stream": False,
        }
        if system:
            payload["system"] = system
    elif provider.api == "openai":
        payload = {
            "model": provider.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": provider.max_tokens,
            "stream": False,
        }
    else:
        raise LlmError(f"不认识的语言模型接口类型：{provider.api}")
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _headers(provider: LlmProvider, api_key: str) -> dict[str, str]:
    if provider.api == "anthropic":
        return {
            "x-api-key": api_key,
            "anthropic-version": ANTHROPIC_VERSION,
            "Content-Type": "application/json",
            "User-Agent": "note-transcription",
        }
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "note-transcription",
    }


def _post(
    provider: LlmProvider, url: str, api_key: str, body: bytes, timeout: float, lang: str = DEFAULT
) -> dict:
    request = urllib.request.Request(
        url,
        data=body,
        headers=_headers(provider, api_key),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = error_detail(exc, api_key)
        if exc.code in RETRY_STATUS:
            raise LlmRetry(t("net.status", lang, code=exc.code, detail=detail)) from exc
        raise LlmError(t("net.status", lang, code=exc.code, detail=detail)) from exc
    except UnicodeEncodeError as exc:
        raise LlmError(t("net.header", lang, exc=exc)) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise LlmRetry(t("net.failed", lang, exc=exc)) from exc


def _extract_anthropic(payload: dict, lang: str = DEFAULT) -> str:
    blocks = payload.get("content")
    if not isinstance(blocks, list) or not blocks:
        fields = ", ".join(sorted(payload)) if payload else t("pl.none", lang)
        raise LlmError(t("llm.no_content", lang, fields=fields))
    content = "".join(
        block["text"]
        for block in blocks
        if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
    )
    if not content.strip():
        raise LlmError(t("llm.empty_reply", lang))
    return content


def _extract(payload: dict, api: str, lang: str = DEFAULT) -> str:
    if not isinstance(payload, dict):
        raise LlmError(t("llm.not_object", lang, type=type(payload).__name__))
    if api == "anthropic":
        return _extract_anthropic(payload, lang)
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        fields = ", ".join(sorted(payload)) if isinstance(payload, dict) else t("pl.none", lang)
        raise LlmError(t("llm.no_choices", lang, fields=fields))
    content = (choices[0].get("message") or {}).get("content")
    if content is None or not isinstance(content, str):
        raise LlmError(t("llm.content_type", lang, type=type(content).__name__))
    if not content.strip():
        raise LlmError(t("llm.empty_reply", lang))
    return content


def chat(
    provider: LlmProvider,
    api_key: str,
    messages: list[dict],
    temperature: float = 0.2,
    timeout: float = 180.0,
    attempts: int = 3,
    backoff: float = 2.0,
    sleep=time.sleep,
    lang: str = DEFAULT,
) -> str:
    """把消息交给服务商，返回模型写的 Markdown 原文。"""
    if provider.api not in ("openai", "anthropic"):
        raise LlmError(t("llm.bad_api", lang, api=provider.api))
    if not provider.base_url.startswith(("http://", "https://")):
        raise LlmError(t("net.url", lang, url=provider.base_url))
    if not api_key:
        names = t("cfg.name.or", lang).join(provider.key_names)
        raise LlmError(t("llm.no_key", lang, names=names))

    url = endpoint(provider)
    body = build_request(provider, messages, temperature)
    payload: dict = {}
    for attempt in range(1, attempts + 1):
        try:
            payload = _post(provider, url, api_key, body, timeout, lang)
            break
        except LlmRetry as exc:
            if attempt == attempts:
                raise LlmError(t("net.retry", lang, attempts=attempts, exc=exc)) from exc
            sleep(backoff * attempt)
    return _extract(payload, provider.api, lang)


TEST_TIMEOUT = 15.0
TEST_PROMPT = "Reply with OK only."
TEST_MAX_TOKENS = 16


def test_connection(provider: LlmProvider, api_key: str, timeout: float = TEST_TIMEOUT, lang: str = DEFAULT) -> dict:
    """按协议单次发送最小测试文本验证连通/模型/鉴权/超时，不使用项目原文、不保存配置。"""
    base = (provider.base_url or "").strip().rstrip("/")
    parsed = urllib.parse.urlparse(base) if base else None
    if (
        provider.api not in ("openai", "anthropic")
        or not base.startswith(("http://", "https://"))
        or not parsed
        or not parsed.netloc
        or not (provider.model or "").strip()
    ):
        return {"ok": False, "kind": "config", "message": t("llm_set.err_config", lang)}
    if not api_key:
        return {"ok": False, "kind": "config", "message": t("llm_set.err_key_required", lang)}

    test_provider = replace(provider, base_url=base, max_tokens=TEST_MAX_TOKENS)
    url = endpoint(test_provider)
    body = build_request(test_provider, [{"role": "user", "content": TEST_PROMPT}], temperature=0.0)
    request = urllib.request.Request(url, data=body, headers=_headers(test_provider, api_key), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = error_detail(exc, api_key)
        if exc.code in (401, 403):
            return {"ok": False, "kind": "auth", "message": t("llm_set.err_auth", lang, code=exc.code, detail=detail)}
        if exc.code == 404 or (exc.code == 400 and "model" in detail.lower()):
            return {
                "ok": False,
                "kind": "model",
                "message": t("llm_set.err_model", lang, model=provider.model, detail=detail),
            }
        return {"ok": False, "kind": "http", "message": t("llm_set.err_http", lang, code=exc.code, detail=detail)}
    except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
        reason = getattr(exc, "reason", None)
        detail = str(exc).replace(api_key, "***")
        timed_out = (
            isinstance(exc, (TimeoutError, socket.timeout))
            or isinstance(reason, (TimeoutError, socket.timeout))
            or "timed out" in detail.lower()
        )
        if timed_out:
            return {"ok": False, "kind": "timeout", "message": t("llm_set.err_timeout", lang, seconds=int(timeout))}
        return {"ok": False, "kind": "network", "message": t("llm_set.err_network", lang, detail=detail[:180])}

    try:
        payload = json.loads(raw.decode("utf-8"))
        reply = _extract(payload, provider.api, lang)
    except (ValueError, UnicodeDecodeError, LlmError):
        return {"ok": False, "kind": "http", "message": t("llm_set.err_protocol", lang)}
    clean = " ".join(reply.split())[:60]
    return {
        "ok": True,
        "kind": "success",
        "reply": clean,
        "url": url,
        "message": t("llm_set.test_ok", lang, api=provider.api, model=provider.model, result=clean),
    }

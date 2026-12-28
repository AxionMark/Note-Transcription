"""调用 OpenAI 兼容的 /chat/completions，只用标准库。见决策记录第 5 节。"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from .asr import RETRY_STATUS, error_detail
from .config import LlmProvider


class LlmError(Exception):
    """网络、鉴权或响应格式的问题，消息里不出现 key。"""


class LlmRetry(Exception):
    """值得再试一次的临时故障。"""


def build_request(provider: LlmProvider, messages: list[dict], temperature: float) -> bytes:
    return json.dumps(
        {
            "model": provider.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": provider.max_tokens,
            "stream": False,
        },
        ensure_ascii=False,
    ).encode("utf-8")


def _post(url: str, api_key: str, body: bytes, timeout: float) -> dict:
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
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
            raise LlmRetry(f"接口返回 {exc.code}：{detail}") from exc
        raise LlmError(f"接口返回 {exc.code}：{detail}") from exc
    except UnicodeEncodeError as exc:
        raise LlmError(f"API key 里有 HTTP 头装不下的字符：{exc}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise LlmRetry(f"请求没跑通：{exc}") from exc


def _extract(payload: dict) -> str:
    if not isinstance(payload, dict):
        raise LlmError(f"响应不是一个 JSON 对象，而是 {type(payload).__name__}")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        fields = ", ".join(sorted(payload)) if isinstance(payload, dict) else "无"
        raise LlmError(f"响应里没有 choices，这个服务商可能不兼容（收到字段：{fields}）")
    content = (choices[0].get("message") or {}).get("content")
    if content is None or not isinstance(content, str):
        raise LlmError(f"choices[0].message.content 不是字符串，而是 {type(content).__name__}")
    if not content.strip():
        raise LlmError(
            "模型返回了空内容。多半是 NT_LLM_MODEL 指向的模型不接受这个请求，"
            "或者 max_tokens 太小，换一个模型再试。"
        )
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
) -> str:
    """把消息交给服务商，返回模型写的 Markdown 原文。"""
    if not provider.base_url.startswith(("http://", "https://")):
        raise LlmError(f"接口地址不合法：{provider.base_url}")
    if not api_key:
        raise LlmError("没有语言模型 API key，填进 .env 的 NT_LLM_API_KEY 或 NT_ASR_API_KEY。")

    url = provider.base_url.rstrip("/") + "/chat/completions"
    body = build_request(provider, messages, temperature)
    payload: dict = {}
    for attempt in range(1, attempts + 1):
        try:
            payload = _post(url, api_key, body, timeout)
            break
        except LlmRetry as exc:
            if attempt == attempts:
                raise LlmError(f"重试 {attempts} 次仍失败：{exc}") from exc
            sleep(backoff * attempt)
    return _extract(payload)

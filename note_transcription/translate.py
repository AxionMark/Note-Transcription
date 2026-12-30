"""按本地句子/片段编号翻译字幕文本：只发编号+文本给 LLM，只收 JSON 映射，绝不带时间戳。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .i18n import DEFAULT, t
from .storage import TRANSCRIPT_FILE, Project

MAX_TRANSLATE_CHARS = 80_000

FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


@dataclass(frozen=True)
class CaptionText:
    pairs: list[tuple[str, str]]
    by_sentence: bool
    char_count: int
    error: str


def load_caption_text(project: Project, lang: str) -> CaptionText:
    pairs, by_sentence = _units(project.read_json(TRANSCRIPT_FILE) or {})
    count = sum(len(text) for _, text in pairs)
    error = ""
    if not pairs:
        error = t("trans.err_no_units", lang)
    elif count > MAX_TRANSLATE_CHARS:
        error = t("trans.err_too_long", lang, chars=count, max=MAX_TRANSLATE_CHARS)
    return CaptionText(pairs, by_sentence, count, error)


def _units(transcript: dict) -> tuple[list[tuple[str, str]], bool]:
    """返回 ([(与前端 unit.key 一致的编号, 原文)], 是否句级)。编号与前端 shape() 完全一致。"""
    sentences = []
    for seg in transcript.get("segments") or []:
        for item in seg.get("sentences") or []:
            text = str(item.get("text", "")).strip()
            if text:
                sentences.append((f"s{int(item.get('id', 0))}", text))
    if sentences:
        return sentences, True
    chunks = []
    for seg in transcript.get("segments") or []:
        text = str(seg.get("text", "")).strip()
        if text:
            chunks.append((f"seg{int(seg.get('index', 0))}", text))
    return chunks, False


def target_prompt_name(target: str) -> str:
    return "英语（English）" if target == "en" else "简体中文"


def build_messages(pairs: list[tuple[str, str]], target: str) -> list[dict]:
    system = (
        f"你是字幕翻译器。把用户给出的带编号转写行逐条翻译成{target_prompt_name(target)}。要求：\n"
        "1. 严格按原编号逐条对应，不合并、不拆分、不漏条，不增删事实；\n"
        "2. 只输出一个 JSON 对象，键是原编号字符串（例如 \"s1\" 或 \"seg2\"），值是该条的译文纯文本字符串；\n"
        "3. 不要输出 Markdown 代码块、解释、编号说明或任何时间戳。"
    )
    body = "\n".join(f"[{key}] {text}" for key, text in pairs)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": body},
    ]


def parse_translations(reply: str, expected_keys: list[str]) -> tuple[dict[str, str] | None, int]:
    """返回 (按期望编号齐全的译文映射, 缺失条数)。JSON 非对象返回 (None, -1)；有缺条返回 (None, 缺失数)。"""
    text = FENCE.sub("", (reply or "").strip()).strip()
    try:
        data = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None, -1
        try:
            data = json.loads(text[start : end + 1])
        except ValueError:
            return None, -1
    if not isinstance(data, dict):
        return None, -1
    missing = 0
    clean: dict[str, str] = {}
    for key in expected_keys:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            missing += 1
            continue
        clean[key] = value.strip()
    if missing:
        return None, missing
    return clean, 0


def bad_config_message(detail: str, lang: str = DEFAULT) -> str:
    return t("trans.err_bad_config", lang, detail=detail[:200])

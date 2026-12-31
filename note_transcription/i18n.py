"""工作台与命令行的中英文文案。"""

from __future__ import annotations

from .copy_workbench import COPY as WORKBENCH
from .copy_pipeline import COPY as PIPELINE
from .copy_client import COPY as CLIENT
from .copy_settings import COPY as SETTINGS
from .copy_captions import COPY as CAPTIONS

LANGS = ("zh", "en")
DEFAULT = "zh"
COOKIE = "nt-lang"
BRAND = "帧记"

COPY = WORKBENCH | PIPELINE | CLIENT | SETTINGS | CAPTIONS


def resolve(raw: str | None) -> str:
    """只认明确给出的语言值，其它一律回落到默认语言。"""
    return raw if raw in LANGS else DEFAULT


def from_request(cookie: str | None, accept_language: str | None) -> str:
    """已选过语言就用 cookie，第一次打开跟浏览器首选语言。"""
    if cookie in LANGS:
        return cookie
    for tag in (accept_language or "").split(","):
        primary = tag.split(";")[0].strip().lower().split("-")[0]
        if primary:
            return "en" if primary == "en" else DEFAULT
    return DEFAULT


def t(key: str, lang: str = DEFAULT, **fmt) -> str:
    pair = COPY[key]
    text = pair[0] if resolve(lang) == "zh" else pair[1]
    return text.format(**fmt) if fmt else text


def client_copy(lang: str = DEFAULT) -> dict[str, str]:
    """只给页面要用的那批，服务端报表文案不进浏览器。"""
    chosen = resolve(lang)
    return {key: pair[0 if chosen == "zh" else 1] for key, pair in COPY.items() if key.startswith("js.")}

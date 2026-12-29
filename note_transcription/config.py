"""转写服务配置：base URL、模型名和 API key 都来自环境变量或本地 .env。"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

from .i18n import DEFAULT, t


@dataclass(frozen=True)
class Provider:
    label: str
    base_url: str
    model: str
    key_names: tuple[str, ...]
    key_page: str
    max_bytes: int
    max_seconds: int
    # 服务商名字不参与翻译逻辑，只多带一个英文名给英文界面用。
    label_en: str = ""
    word_timestamps: bool = False


DEFAULT_PROVIDER = Provider(
    label="硅基流动",
    base_url="https://api.siliconflow.cn/v1",
    model="FunAudioLLM/SenseVoiceSmall",
    key_names=("NT_ASR_API_KEY", "SILICONFLOW_API_KEY"),
    key_page="https://cloud.siliconflow.cn/account/ak",
    max_bytes=50 * 1024 * 1024,
    max_seconds=3600,
    label_en="SiliconFlow",
)

# 换成别的 OpenAI 兼容服务后，它的限长我们无从核实，按已知最严的一档切片。
CUSTOM_PROVIDER = Provider(
    label="自定义服务",
    base_url="",
    model=DEFAULT_PROVIDER.model,
    key_names=("NT_ASR_API_KEY",),
    key_page="",
    max_bytes=25 * 1024 * 1024,
    max_seconds=1800,
    label_en="Custom service",
)


@dataclass(frozen=True)
class LlmProvider:
    label: str
    base_url: str
    model: str
    key_names: tuple[str, ...]
    key_page: str
    max_tokens: int
    # openai = /chat/completions；anthropic = /messages。两种情况都只用标准库直连。
    api: str = "openai"
    label_en: str = ""


# 笔记生成默认复用转写那把 key：同一家服务商，用户只配一次就能跑完整条链路。
DEFAULT_LLM_PROVIDER = LlmProvider(
    label="硅基流动",
    base_url="https://api.siliconflow.cn/v1",
    model="deepseek-ai/DeepSeek-V3",
    key_names=("NT_LLM_API_KEY", "NT_ASR_API_KEY", "SILICONFLOW_API_KEY"),
    key_page="https://cloud.siliconflow.cn/account/ak",
    max_tokens=4096,
    label_en="SiliconFlow",
)

CUSTOM_LLM_PROVIDER = LlmProvider(
    label="自定义服务",
    base_url="",
    model=DEFAULT_LLM_PROVIDER.model,
    key_names=("NT_LLM_API_KEY", "NT_ASR_API_KEY"),
    key_page="",
    max_tokens=DEFAULT_LLM_PROVIDER.max_tokens,
    label_en="Custom service",
)

# Anthropic 走 Messages API（决策记录 §5 的第二条接入路径）。不引入官方 SDK，
# 保持运行时零第三方依赖。模型按 2026-12 模型列表取中档 Sonnet，可用 NT_LLM_MODEL 覆盖。
ANTHROPIC_LLM_PROVIDER = LlmProvider(
    label="Anthropic",
    base_url="https://api.anthropic.com/v1",
    model="claude-sonnet-5-6",
    key_names=("NT_LLM_API_KEY", "ANTHROPIC_API_KEY"),
    key_page="https://console.anthropic.com/settings/keys",
    max_tokens=4096,
    api="anthropic",
    label_en="Anthropic",
)


AnyProvider = Provider | LlmProvider


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value:
            values[name.strip()] = value
    return values


def env_labels(
    base_dir: Path, cwd: Path | None = None, lang: str = DEFAULT
) -> list[tuple[str, Path]]:
    """配置文件的查找顺序，缺 key 时也要按这个顺序报给用户。"""
    ordered: list[tuple[str, Path]] = []
    for key, folder in (
        ("cfg.dir.cwd", cwd or Path.cwd()),
        ("cfg.dir.data", base_dir),
    ):
        label = t(key, lang)
        env_file = Path(folder) / ".env"
        if env_file not in [seen for _, seen in ordered]:
            ordered.append((label, env_file))
    return ordered


def provider_label(provider: AnyProvider, lang: str = DEFAULT) -> str:
    if lang == "en" and provider.label_en:
        return provider.label_en
    return provider.label


def describe_key_search(
    provider: AnyProvider, base_dir: Path, cwd: Path | None = None, lang: str = DEFAULT
) -> str:
    """没找到 key 时说清查过哪些位置，否则用户会以为已经填好的 key 凭空消失了。"""
    spots = t("cfg.env.sep", lang).join(
        t(
            "cfg.env.spot",
            lang,
            label=label,
            path=path,
            state=t("cfg.env.no_var" if path.is_file() else "cfg.env.no_file", lang),
        )
        for label, path in env_labels(base_dir, cwd, lang)
    )
    names = t("cfg.name.or", lang).join(provider.key_names)
    return t("cfg.env.searched", lang, names=names, spots=spots)


def setting(name: str, base_dir: Path, cwd: Path | None = None, lang: str = DEFAULT) -> tuple[str | None, str]:
    """返回配置值和它来自哪里，找不到时值为 None。环境变量优先。"""
    from_environ = os.environ.get(name)
    if from_environ:
        return from_environ, t("cfg.source.environ", lang)

    for label, env_file in env_labels(base_dir, cwd, lang):
        if env_file.is_file():
            value = read_env_file(env_file).get(name)
            if value:
                return value, f"{label} {env_file}"
    return None, ""


def load_provider(base_dir: Path, cwd: Path | None = None, lang: str = DEFAULT) -> Provider:
    provider = DEFAULT_PROVIDER
    base_url, _ = setting("NT_ASR_BASE_URL", base_dir, cwd)
    if base_url and base_url.rstrip("/") != provider.base_url:
        provider = replace(CUSTOM_PROVIDER, base_url=base_url.rstrip("/"))
    model, _ = setting("NT_ASR_MODEL", base_dir, cwd)
    if model:
        provider = replace(provider, model=model)
    words, _ = setting("NT_ASR_WORD_TIMESTAMPS", base_dir, cwd, lang)
    if words not in (None, "0", "1"):
        raise ValueError(t("cfg.bad_word_timestamps", lang))
    provider = replace(provider, word_timestamps=words == "1")
    return provider


def load_llm_provider(base_dir: Path, cwd: Path | None = None, lang: str = DEFAULT) -> LlmProvider:
    """笔记生成用的语言模型，配置项与转写分开，默认同一家服务商。"""
    api, _ = setting("NT_LLM_PROVIDER", base_dir, cwd, lang)
    name = (api or "openai").strip().lower()
    if name == "anthropic":
        provider = ANTHROPIC_LLM_PROVIDER
    elif name == "openai":
        provider = DEFAULT_LLM_PROVIDER
    else:
        raise ValueError(t("cfg.bad_llm_provider", lang, value=api))
    base_url, _ = setting("NT_LLM_BASE_URL", base_dir, cwd, lang)
    if base_url and base_url.rstrip("/") != provider.base_url:
        if provider.api == "anthropic":
            # 换地址仍按 Anthropic 协议发 /messages，不把转写服务商的 key 带过去。
            provider = replace(
                provider,
                base_url=base_url.rstrip("/"),
                label=CUSTOM_LLM_PROVIDER.label,
                label_en=CUSTOM_LLM_PROVIDER.label_en,
            )
        else:
            provider = replace(CUSTOM_LLM_PROVIDER, base_url=base_url.rstrip("/"))
    model, _ = setting("NT_LLM_MODEL", base_dir, cwd, lang)
    if model:
        provider = replace(provider, model=model)
    return provider


def find_api_key(
    provider: AnyProvider, base_dir: Path, cwd: Path | None = None, lang: str = DEFAULT
) -> tuple[str | None, str]:
    for name in provider.key_names:
        value, source = setting(name, base_dir, cwd, lang)
        if value:
            return value, t("cfg.key.source", lang, source=source, name=name)
    return None, ""


def describe_key(value: str, lang: str = DEFAULT) -> str:
    if len(value) <= 8:
        return t("cfg.key.length", lang, n=len(value))
    return t("cfg.key.tail", lang, tail=value[-4:])

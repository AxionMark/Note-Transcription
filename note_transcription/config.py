"""转写服务配置：base URL、模型名和 API key 都来自环境变量或本地 .env。"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class Provider:
    label: str
    base_url: str
    model: str
    key_names: tuple[str, ...]
    key_page: str
    max_bytes: int
    max_seconds: int


DEFAULT_PROVIDER = Provider(
    label="硅基流动",
    base_url="https://api.siliconflow.cn/v1",
    model="FunAudioLLM/SenseVoiceSmall",
    key_names=("NT_ASR_API_KEY", "SILICONFLOW_API_KEY"),
    key_page="https://cloud.siliconflow.cn/account/ak",
    max_bytes=50 * 1024 * 1024,
    max_seconds=3600,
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
)


@dataclass(frozen=True)
class LlmProvider:
    label: str
    base_url: str
    model: str
    key_names: tuple[str, ...]
    key_page: str
    max_tokens: int


# 笔记生成默认复用转写那把 key：同一家服务商，用户只配一次就能跑完整条链路。
DEFAULT_LLM_PROVIDER = LlmProvider(
    label="硅基流动",
    base_url="https://api.siliconflow.cn/v1",
    model="deepseek-ai/DeepSeek-V3",
    key_names=("NT_LLM_API_KEY", "NT_ASR_API_KEY", "SILICONFLOW_API_KEY"),
    key_page="https://cloud.siliconflow.cn/account/ak",
    max_tokens=4096,
)

CUSTOM_LLM_PROVIDER = LlmProvider(
    label="自定义服务",
    base_url="",
    model=DEFAULT_LLM_PROVIDER.model,
    key_names=("NT_LLM_API_KEY", "NT_ASR_API_KEY"),
    key_page="",
    max_tokens=DEFAULT_LLM_PROVIDER.max_tokens,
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


def env_labels(base_dir: Path, cwd: Path | None = None) -> list[tuple[str, Path]]:
    """配置文件的查找顺序，缺 key 时也要按这个顺序报给用户。"""
    ordered: list[tuple[str, Path]] = []
    for label, folder in (("当前目录", cwd or Path.cwd()), ("数据目录", base_dir)):
        env_file = Path(folder) / ".env"
        if env_file not in [seen for _, seen in ordered]:
            ordered.append((label, env_file))
    return ordered


def describe_key_search(provider: AnyProvider, base_dir: Path, cwd: Path | None = None) -> str:
    """没找到 key 时说清查过哪些位置，否则用户会以为已经填好的 key 凭空消失了。"""
    spots = "、".join(
        f"{label} {path}（{'文件里没有这个变量' if path.is_file() else '文件不存在'}）"
        for label, path in env_labels(base_dir, cwd)
    )
    return f"查过环境变量 {' 或 '.join(provider.key_names)}，以及 {spots}。"


def setting(name: str, base_dir: Path, cwd: Path | None = None) -> tuple[str | None, str]:
    """返回配置值和它来自哪里，找不到时值为 None。环境变量优先。"""
    from_environ = os.environ.get(name)
    if from_environ:
        return from_environ, "环境变量"

    for label, env_file in env_labels(base_dir, cwd):
        if env_file.is_file():
            value = read_env_file(env_file).get(name)
            if value:
                return value, f"{label} {env_file}"
    return None, ""


def load_provider(base_dir: Path, cwd: Path | None = None) -> Provider:
    provider = DEFAULT_PROVIDER
    base_url, _ = setting("NT_ASR_BASE_URL", base_dir, cwd)
    if base_url and base_url.rstrip("/") != provider.base_url:
        provider = replace(CUSTOM_PROVIDER, base_url=base_url.rstrip("/"))
    model, _ = setting("NT_ASR_MODEL", base_dir, cwd)
    if model:
        provider = replace(provider, model=model)
    return provider


def load_llm_provider(base_dir: Path, cwd: Path | None = None) -> LlmProvider:
    """笔记生成用的语言模型，配置项与转写分开，默认同一家服务商。"""
    provider = DEFAULT_LLM_PROVIDER
    base_url, _ = setting("NT_LLM_BASE_URL", base_dir, cwd)
    if base_url and base_url.rstrip("/") != provider.base_url:
        provider = replace(CUSTOM_LLM_PROVIDER, base_url=base_url.rstrip("/"))
    model, _ = setting("NT_LLM_MODEL", base_dir, cwd)
    if model:
        provider = replace(provider, model=model)
    return provider


def find_api_key(provider: AnyProvider, base_dir: Path, cwd: Path | None = None) -> tuple[str | None, str]:
    for name in provider.key_names:
        value, source = setting(name, base_dir, cwd)
        if value:
            return value, f"{source}（{name}）"
    return None, ""


def describe_key(value: str) -> str:
    if len(value) <= 8:
        return f"已配置（长度 {len(value)}）"
    return f"已配置（末 4 位 {value[-4:]}）"

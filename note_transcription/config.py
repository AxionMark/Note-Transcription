"""转写服务配置：base URL、模型名和 API key 都来自环境变量或本地 .env。"""

from __future__ import annotations

import os
import tempfile
import urllib.parse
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


def asr_provider_for(base_url: str, model: str) -> Provider:
    normalized = base_url.strip().rstrip("/")
    base = DEFAULT_PROVIDER if normalized == DEFAULT_PROVIDER.base_url else CUSTOM_PROVIDER
    return replace(base, base_url=normalized, model=model.strip(), word_timestamps=False)


def asr_settings_info(base_dir: Path, cwd: Path | None = None, lang: str = DEFAULT) -> dict:
    """给设置页看的生效配置：只放来源与脱敏描述，绝不放完整密钥。"""
    env_path = Path(base_dir) / ".env"
    warning = ""
    try:
        provider = load_provider(base_dir, cwd, lang)
    except (ValueError, OSError) as exc:
        provider = DEFAULT_PROVIDER
        warning = str(exc)
    try:
        api_key, key_source = find_api_key(provider, base_dir, cwd, lang)
        raw_key_source = ""
        for name in provider.key_names:
            val, src = setting(name, base_dir, cwd, lang)
            if val:
                raw_key_source = src
                break
        base_url, base_source = setting("NT_ASR_BASE_URL", base_dir, cwd, lang)
        model, model_source = setting("NT_ASR_MODEL", base_dir, cwd, lang)
    except OSError as exc:
        api_key, key_source = None, ""
        base_url, base_source, model, model_source = provider.base_url, "", provider.model, ""
        raw_key_source = ""
        warning = warning or str(exc)

    env_str = str(env_path)
    cwd_path = Path(cwd or Path.cwd()) / ".env"
    cwd_env_str = str(cwd_path)
    raw_sources = (base_source, model_source, raw_key_source)
    overridden = any(src and not src.endswith(env_str) for src in raw_sources)
    builtin = t("settings.source_builtin", lang)
    none_label = t("settings.source_none", lang)
    env_label = t("cfg.source.environ", lang)
    key_name = provider.key_names[0]
    for name in provider.key_names:
        if setting(name, base_dir, cwd, lang)[0]:
            key_name = name
            break

    def clean_source(raw: str, var_name: str, fallback: str) -> str:
        if not raw:
            return fallback
        if raw == env_label:
            return t("settings.source_env_var", lang, name=var_name)
        if raw.endswith(env_str):
            return t("settings.source_data_env", lang)
        if raw.endswith(cwd_env_str):
            return t("settings.source_cwd_env", lang)
        return t("settings.source_data_env", lang)

    is_default = provider.base_url.rstrip("/") == DEFAULT_PROVIDER.base_url
    return {
        "preset": "siliconflow" if is_default else "custom",
        "providerLabel": provider_label(provider, lang),
        "baseUrl": provider.base_url,
        "model": provider.model,
        "hasKey": bool(api_key),
        "keyMask": describe_key(api_key, lang) if api_key else none_label,
        "baseSource": clean_source(base_source, "NT_ASR_BASE_URL", builtin),
        "modelSource": clean_source(model_source, "NT_ASR_MODEL", builtin),
        "keySource": clean_source(raw_key_source, key_name, none_label),
        "overridden": overridden,
        "warning": warning,
    }


def settings_candidate(
    base_dir: Path, kind: str, payload: dict, *, test: bool, lang: str = DEFAULT
) -> tuple[AnyProvider, str]:
    """留空只允许沿用相同目标的密钥。保存保留原行，连接测试才读取密钥。"""
    is_llm = kind == "llm"
    invalid = t("llm_set.err_config" if is_llm else "settings.err_config", lang)
    api = payload.get("api") if is_llm else ""
    fields = (api, payload.get("baseUrl"), payload.get("model"), payload.get("apiKey", ""))
    if any(not isinstance(v, str) or "\n" in v or "\r" in v for v in fields):
        raise ValueError(invalid)
    api, base_url, model, key = (v.strip() for v in fields)
    if is_llm and api not in ("openai", "anthropic"):
        raise ValueError(invalid)
    try:
        url = urllib.parse.urlparse(base_url)
        port = url.port
    except ValueError as exc:
        raise ValueError(invalid) from exc
    if not base_url.startswith(("http://", "https://")) or not url.hostname or port == 0 or not model:
        raise ValueError(invalid)

    provider = llm_provider_for(api, base_url, model) if is_llm else asr_provider_for(base_url, model)
    if key:
        return provider, key
    try:
        current = load_llm_provider(base_dir, lang=lang) if is_llm else load_provider(base_dir, lang=lang)
    except ValueError as exc:
        raise ValueError(invalid) from exc
    if provider.base_url != current.base_url or (isinstance(current, LlmProvider) and api != current.api):
        if test:
            raise ValueError(t("llm_set.err_key_required" if is_llm else "settings.err_key_required", lang))
        msg = "settings.llm_err_change_needs_key" if is_llm else "settings.err_change_needs_key"
        raise ValueError(t(msg, lang))
    if test:
        key = find_api_key(current, base_dir, lang=lang)[0] or ""
    return provider, key


def save_settings(base_dir: Path, provider: AnyProvider, api_key: str) -> Path:
    prefix = "NT_LLM" if isinstance(provider, LlmProvider) else "NT_ASR"
    values = {f"{prefix}_BASE_URL": provider.base_url, f"{prefix}_MODEL": provider.model}
    if isinstance(provider, LlmProvider):
        values["NT_LLM_PROVIDER"] = provider.api
    if api_key:
        values[f"{prefix}_API_KEY"] = api_key
    return _write_env_updates(base_dir, values)


def _write_env_updates(base_dir: Path, values: dict[str, str]) -> Path:
    for value in values.values():
        if "\n" in value or "\r" in value:
            raise ValueError("env value must not contain newlines")

    base_dir = Path(base_dir)
    path = base_dir / ".env"
    existing = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    out: list[str] = []
    seen: set[str] = set()
    for line in existing:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            name = stripped.split("=", 1)[0].strip()
            if name in values:
                out.append(f"{name}={values[name]}")
                seen.add(name)
                continue
        out.append(line)
    for name, value in values.items():
        if name not in seen:
            out.append(f"{name}={value}")

    base_dir.mkdir(parents=True, exist_ok=True)
    tmp_name = ""
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="\n", dir=base_dir, prefix=".env.", suffix=".tmp", delete=False
        ) as handle:
            tmp_name = handle.name
            handle.write("\n".join(out).rstrip("\n") + "\n")
        try:
            os.chmod(tmp_name, 0o600)
        except OSError:
            pass
        os.replace(tmp_name, path)
        tmp_name = ""
    finally:
        if tmp_name and os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    return path


def llm_provider_for(api: str, base_url: str, model: str) -> LlmProvider:
    """按 load_llm_provider 相同的规则构造候选配置（用于测试表单中尚未保存的值）。"""
    template = ANTHROPIC_LLM_PROVIDER if api == "anthropic" else DEFAULT_LLM_PROVIDER
    normalized = base_url.strip().rstrip("/")
    if normalized != template.base_url:
        if api == "anthropic":
            provider = replace(
                template, base_url=normalized, label=CUSTOM_LLM_PROVIDER.label, label_en=CUSTOM_LLM_PROVIDER.label_en
            )
        else:
            provider = replace(CUSTOM_LLM_PROVIDER, base_url=normalized)
    else:
        provider = template
    return replace(provider, model=model.strip())


def llm_settings_info(base_dir: Path, cwd: Path | None = None, lang: str = DEFAULT) -> dict:
    """笔记生成配置快照：来源与脱敏密钥描述，不含完整密钥与绝对路径。"""
    env_path = Path(base_dir) / ".env"
    warning = ""
    try:
        provider = load_llm_provider(base_dir, cwd, lang)
    except (ValueError, OSError) as exc:
        provider = DEFAULT_LLM_PROVIDER
        warning = str(exc)
    try:
        key_name = provider.key_names[0]
        api_key = None
        raw_key_source = ""
        for name in provider.key_names:
            val, src = setting(name, base_dir, cwd, lang)
            if val:
                api_key, key_name, raw_key_source = val, name, src
                break
        api_source = setting("NT_LLM_PROVIDER", base_dir, cwd, lang)[1]
        _, base_source = setting("NT_LLM_BASE_URL", base_dir, cwd, lang)
        _, model_source = setting("NT_LLM_MODEL", base_dir, cwd, lang)
    except OSError as exc:
        api_key, key_name, raw_key_source = None, provider.key_names[0], ""
        api_source = base_source = model_source = ""
        warning = warning or str(exc)

    env_str = str(env_path)
    cwd_env_str = str(Path(cwd or Path.cwd()) / ".env")
    raw_sources = (api_source, base_source, model_source, raw_key_source)
    overridden = any(src and not src.endswith(env_str) for src in raw_sources)
    env_label = t("cfg.source.environ", lang)

    def clean_source(raw: str, var_name: str, fallback: str) -> str:
        if not raw:
            return fallback
        if raw == env_label:
            return t("settings.source_env_var", lang, name=var_name)
        if raw.endswith(cwd_env_str) and not raw.endswith(env_str):
            return t("settings.source_cwd_env", lang)
        return t("settings.source_data_env", lang)

    builtin = t("settings.source_builtin", lang)
    none_label = t("settings.source_none", lang)
    is_anthropic = provider.api == "anthropic"
    key_source_label = clean_source(raw_key_source, key_name, none_label)
    if api_key and key_name != "NT_LLM_API_KEY":
        key_source_label = f"{key_source_label} ({key_name})"
    return {
        "api": "anthropic" if is_anthropic else "openai",
        "apiLabel": t("settings.llm_api_anthropic" if is_anthropic else "settings.llm_api_openai", lang),
        "apiSource": clean_source(api_source, "NT_LLM_PROVIDER", builtin),
        "baseUrl": provider.base_url,
        "model": provider.model,
        "hasKey": bool(api_key),
        "keyMask": describe_key(api_key, lang) if api_key else none_label,
        "keySource": key_source_label,
        "baseSource": clean_source(base_source, "NT_LLM_BASE_URL", builtin),
        "modelSource": clean_source(model_source, "NT_LLM_MODEL", builtin),
        "overridden": overridden,
        "warning": warning,
        "defaults": {
            "openai": {"baseUrl": DEFAULT_LLM_PROVIDER.base_url, "model": DEFAULT_LLM_PROVIDER.model},
            "anthropic": {"baseUrl": ANTHROPIC_LLM_PROVIDER.base_url, "model": ANTHROPIC_LLM_PROVIDER.model},
        },
    }

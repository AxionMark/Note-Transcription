COPY: dict[str, tuple[str, str]] = {
    "settings.back": ("← 返回", "← Back"),
    "settings.title": ("设置", "Settings"),
    "settings.asr_section": ("转写服务", "Transcription service"),
    "settings.llm_note": (
        "本卡只配置转写服务（NT_ASR_*），不会改动下方笔记生成服务（NT_LLM_*）的配置。",
        "This card only configures transcription (NT_ASR_*) and never touches the note-generation settings (NT_LLM_*) below.",
    ),
    "settings.effective_title": ("当前生效配置与来源", "Active configuration and sources"),
    "settings.base_label": ("接口地址", "Base URL"),
    "settings.model_label": ("模型", "Model"),
    "settings.key_label": ("API 密钥", "API Key"),
    "settings.source_prefix": ("来源：", "Source: "),
    "settings.preset_label": ("服务商预设", "Provider preset"),
    "settings.preset_siliconflow": ("硅基流动（默认）", "SiliconFlow (default)"),
    "settings.preset_custom": ("OpenAI 兼容服务（自定义接口地址）", "OpenAI-compatible service (custom base URL)"),
    "settings.precedence_note": (
        "生效优先级：系统环境变量 > 当前目录 .env > 用户数据目录 .env > 内置默认。",
        "Precedence: system environment > current-folder .env > user-data .env > built-in defaults.",
    ),
    "settings.override_note": (
        "部分生效值来自环境变量或当前目录 .env（优先级高于数据目录 .env）。下方保存到数据目录 .env 后，若生效来源未变，是优先级所致。",
        "Some active values come from environment variables or the current-folder .env (higher priority than user-data .env). After saving, unchanged active sources reflect that precedence.",
    ),
    "settings.storage_note": (
        "密钥只保存在本机用户数据目录的 .env 中，不写入浏览器存储或日志，也不会回显完整密钥。变更接口地址时不会把旧地址密钥自动发往新地址。",
        "Your key is stored only in the local user-data .env file, never in browser storage or logs, and is never echoed back in full. Changing the base URL never automatically sends the old URL's key to the new one.",
    ),
    "settings.source_builtin": ("内置默认", "Built-in default"),
    "settings.source_none": ("未配置", "Not configured"),
    "settings.save_btn": ("保存转写设置", "Save transcription settings"),
    "settings.test_btn": ("测试连接", "Test connection"),
    "settings.err_config": (
        "配置错误：接口地址需以 http:// 或 https:// 开头，模型不能为空且字段不能含换行。",
        "Invalid configuration: Base URL must start with http:// or https://, model must not be empty, and fields must not contain line breaks.",
    ),
    "settings.err_key_required": (
        "请先填写该接口地址对应的 API Key（地址变更后不会自动沿用旧密钥）。",
        "Enter the API key for this base URL first (keys are not reused automatically after an address change).",
    ),
    "settings.err_auth": (
        "鉴权失败（HTTP {code}）：请检查 API Key 是否正确或是否有该模型的使用权限。{detail}",
        "Authentication failed (HTTP {code}): check that the API key is valid and has access to this model. {detail}",
    ),
    "settings.err_http": (
        "服务返回 HTTP {code}：{detail}（请核对模型名称与接口地址路径）",
        "Service returned HTTP {code}: {detail} (check the model name and base URL path)",
    ),
    "settings.err_timeout": (
        "连接超时：{seconds} 秒内未收到响应，请检查接口地址是否可达或网络是否需要代理。",
        "Connection timed out: no response within {seconds} seconds. Check that the base URL is reachable.",
    ),
    "settings.err_network": (
        "网络连接失败：{detail}（请检查接口地址是否可达）",
        "Network error: {detail} (check whether the base URL is reachable)",
    ),
    "settings.err_response": (
        "接口返回的内容不是预期的转写格式（缺少 text 字段），请确认这是 OpenAI 兼容转写接口地址。",
        "The service response is not a valid transcription payload (missing text field). Confirm this is an OpenAI-compatible transcription base URL.",
    ),
    "settings.empty_transcript": (
        "空文本（纯音测试音无台词，返回空文本属正常）",
        "empty text (normal for a pure tone test clip)",
    ),
    "settings.test_ok": (
        "连接成功！服务已接受测试音频并返回转写结果（{result}）。本次测试未保存任何配置。",
        "Connected! The service accepted the test audio and returned a result ({result}). This test did not save any settings.",
    ),
    "settings.err_change_needs_key": (
        "接口地址已变更：保存前请填写新地址的 API Key，旧地址密钥不会被带到新地址。",
        "The base URL changed: enter the API key for the new URL before saving. The old URL's key will not be carried over.",
    ),
    "settings.saved_ok": (
        "已保存到用户数据目录 .env。新发起的转写与重启后的工作台都会按优先级读取生效配置。",
        "Saved to the user-data .env. New transcription runs and restarted workbench instances read the active configuration by precedence.",
    ),
    "settings.save_failed": (
        "保存失败：写入本地 .env 出错，旧配置未被改动。{detail}",
        "Save failed: could not write the local .env file; the previous configuration is untouched. {detail}",
    ),
    "js.settings_test_plan": (
        "测试将向 {url} 发送一段本地合成的 {seconds} 秒正弦波测试音频（约 {kb} KB，不使用你的项目音频），模型 {model}；服务商可能按极短时长计入少量费用（具体以服务商计费规则为准）。",
        "Testing sends a locally synthesized {seconds}s sine-wave clip (~{kb} KB, never your project audio) to {url} with model {model}. The provider may charge a tiny amount for such a short clip (per its pricing rules).",
    ),
    "js.settings_ph_keep_key": (
        "留空则沿用已配置的密钥（不回显）",
        "Leave blank to keep the configured key (never shown)",
    ),
    "js.settings_ph_need_key": (
        "地址已变更：请填写新地址的密钥（不沿用旧密钥）",
        "Address changed: enter the key for the new URL (old key is not reused)",
    ),
    "js.settings_testing": (
        "正在测试连接（最多等待 {seconds} 秒）…",
        "Testing connection (up to {seconds}s)...",
    ),
    "js.settings_saving": ("正在保存到本地 .env…", "Saving to local .env..."),
    "settings.provider_name": ("服务商", "Provider"),
    "settings.source_env_var": ("环境变量 {name}", "Environment variable {name}"),
    "settings.source_data_env": ("数据目录 .env", "User-data .env"),
    "settings.source_cwd_env": ("当前目录 .env", "Current-folder .env"),
    "settings.err_forbidden": ("请求缺少本地设置校验头，已拒绝处理。", "Request missing the local settings verification header; refused."),
    "settings.llm_api_openai": ("OpenAI 兼容（/chat/completions）", "OpenAI-compatible (/chat/completions)"),
    "settings.llm_api_anthropic": ("Anthropic Messages（/messages）", "Anthropic Messages (/messages)"),
    "settings.llm_section": ("笔记生成服务（语言模型）", "Note generation service (LLM)"),
    "settings.llm_card_hint": (
        "本卡只写 NT_LLM_* 配置，不会改动上方转写服务或其密钥；上方转写卡也不会改动这里的笔记服务设置。",
        "This card only writes NT_LLM_* keys and never changes the transcription settings above (and vice versa).",
    ),
    "settings.llm_api_label": ("接入协议", "API protocol"),
    "settings.llm_save_btn": ("保存笔记服务设置", "Save note service settings"),
    "settings.llm_saved_ok": (
        "已保存笔记生成配置到用户数据目录 .env。下一次生成笔记与重启后的工作台会按生效协议和模型调用，转写配置保持不变。",
        "Note-generation settings saved to the user-data .env. The next note run and restarted workbench instances use the active protocol and model; transcription settings are unchanged.",
    ),
    "settings.llm_err_change_needs_key": (
        "接入协议或接口地址已变更：保存前请填写对应的 API Key，旧凭据不会自动带过去。",
        "Protocol or base URL changed: enter the matching API key before saving. Existing credentials are not carried over.",
    ),
    "settings.llm_fallback_note": (
        "现有回退规则不变：OpenAI 协议未单独配 NT_LLM_API_KEY 时可回退复用 NT_ASR_API_KEY 或 SILICONFLOW_API_KEY，Anthropic 用 NT_LLM_API_KEY 或 ANTHROPIC_API_KEY。表单留空仅在协议与地址都未变时才代用本地已存配置。",
        "Existing fallbacks stay unchanged: OpenAI may fall back to NT_ASR_API_KEY or SILICONFLOW_API_KEY when NT_LLM_API_KEY is unset; Anthropic uses NT_LLM_API_KEY or ANTHROPIC_API_KEY. Leaving the key blank only reuses stored settings when both protocol and URL are unchanged.",
    ),
    "llm_set.err_config": (
        "配置错误：协议需为 OpenAI 兼容或 Anthropic，接口地址以 http:// 或 https:// 开头、模型非空且字段不含换行。",
        "Invalid configuration: protocol must be openai or anthropic, base URL must start with http:// or https://, model must not be empty, and fields must not contain line breaks.",
    ),
    "llm_set.err_key_required": (
        "请先填写该协议与接口地址对应的 API Key（协议或地址变更后不会自动沿用旧凭据）。",
        "Enter the API key for this protocol and base URL first (old credentials are not reused automatically after a change).",
    ),
    "llm_set.err_auth": (
        "鉴权失败（HTTP {code}）：请检查 API Key 是否正确或是否有该模型的使用权限。{detail}",
        "Authentication failed (HTTP {code}): check that the API key is valid and allowed to use this model. {detail}",
    ),
    "llm_set.err_model": (
        "模型不可用或名称有误（{model}）：{detail}（请核对模型名称或账号是否已开通该模型）",
        "Model unavailable or invalid model name ({model}): {detail} (check the model name or whether your account has access)",
    ),
    "llm_set.err_http": (
        "服务返回 HTTP {code}：{detail}（请核对协议类型与接口地址路径）",
        "Service returned HTTP {code}: {detail} (check protocol type and base URL path)",
    ),
    "llm_set.err_timeout": (
        "连接超时：{seconds} 秒内未收到模型响应，请检查接口地址与网络后重试。",
        "Connection timed out: no model response within {seconds} seconds. Check the base URL and network.",
    ),
    "llm_set.err_network": (
        "网络连接失败：{detail}（请检查接口地址是否可达）",
        "Network error: {detail} (check whether the base URL is reachable)",
    ),
    "llm_set.err_protocol": (
        "服务返回的内容不符合所选协议的响应格式，请确认协议（OpenAI 兼容 / Anthropic）与接口地址匹配。",
        "The response does not match the selected protocol format. Confirm the protocol (OpenAI / Anthropic) matches the base URL.",
    ),
    "llm_set.test_ok": (
        "连接成功！已按 {api} 协议用模型 {model} 收到模型回复「{result}」。本次测试未保存任何配置。",
        "Connected! Received model reply '{result}' via {api} protocol with model {model}. This test did not save any settings.",
    ),
    "js.llm_test_plan": (
        "测试将向 {url} 发送一条最小测试文本（约 {chars} 字符：\"Reply with OK only.\"，不使用你的项目原文或转写），模型 {model}，回复上限 {maxTokens} tokens；服务商可能按 Token 收取极少量测试费用（以其计费规则为准）。",
        "Testing sends a minimal prompt (~{chars} chars: \"Reply with OK only.\", never your transcript) to {url} with model {model} and at most {maxTokens} output tokens. The provider may charge a tiny per-token fee (per its pricing rules).",
    ),
    "js.llm_ph_keep_key": (
        "留空则沿用当前生效的笔记服务密钥（不回显）",
        "Leave blank to keep the active note-service key (never shown)",
    ),
    "js.llm_ph_need_key": (
        "协议或地址已变更：请填写对应密钥（不沿用旧密钥）",
        "Protocol or URL changed: enter the matching key (old key not reused)",
    ),
}

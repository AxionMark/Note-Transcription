"""工作台服务设置面板。"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

from . import asr, config, i18n, llm
from .i18n import t as _copy


def settings_view_html(base_dir: Path, lang: str = i18n.DEFAULT) -> str:
    info = config.asr_settings_info(base_dir, lang=lang)
    eff_base = escape(info["baseUrl"], quote=True)
    eff_model = escape(info["model"], quote=True)
    override_hidden = "" if info["overridden"] else " hidden"
    warn_hidden = "" if info["warning"] else " hidden"
    sel_zh = ' selected' if info["preset"] == "siliconflow" else ""
    sel_cus = ' selected' if info["preset"] == "custom" else ""
    preview_url = info["baseUrl"].rstrip("/") + "/audio/transcriptions"
    kb = round(len(asr.test_tone_audio()[0]) / 1024)

    def src_pair(src_id: str, value: str) -> str:
        return (
            f'<small>{_copy("settings.source_prefix", lang)}'
            f'<span class="src-val" id="{src_id}">{escape(value)}</span></small>'
        )

    return (
        f'<section id="settings-view" class="preferences" hidden aria-labelledby="settings-title">'
        f'<header class="settings-head"><button type="button" id="settings-back">{_copy("settings.back", lang)}</button></header>'
        f'<h1 id="settings-title">{_copy("settings.title", lang)}</h1>'
        '<div class="settings-card" id="settings-trans-pref-card">'
        f'<h3>{_copy("settings.trans_pref_section", lang)}</h3>'
        '<label class="cc-lang-label pref-select-row" for="settings-trans-lang">'
        f'<span>{_copy("settings.trans_pref_label", lang)}</span>'
        f'<select id="settings-trans-lang"><option value="en">{_copy("cc.lang_en", lang)}</option><option value="zh">{_copy("cc.lang_zh", lang)}</option></select></label>'
        f'<p class="hint">{_copy("settings.trans_pref_hint", lang)}</p>'
        f'<p class="hint pref-storage-note">{_copy("settings.trans_pref_storage_hint", lang)}</p>'
        '<p id="settings-trans-pref-status" class="cc-trans-status pref-status" role="status" aria-live="polite" hidden></p>'
        '</div>'
        f'<h2>{_copy("settings.asr_section", lang)}</h2>'
        f'<p class="hint">{_copy("settings.llm_note", lang)}</p>'
        f'<div class="settings-card">'
        f'<h3>{_copy("settings.effective_title", lang)}</h3>'
        '<dl class="settings-eff">'
        f'<div><dt>{_copy("settings.provider_name", lang)}</dt><dd id="asr-eff-provider">{escape(info["providerLabel"])}</dd></div>'
        f'<div><dt>{_copy("settings.base_label", lang)}</dt><dd id="asr-eff-base">{escape(info["baseUrl"])}</dd>'
        f'{src_pair("asr-eff-base-src", info["baseSource"])}</div>'
        f'<div><dt>{_copy("settings.model_label", lang)}</dt><dd id="asr-eff-model">{escape(info["model"])}</dd>'
        f'{src_pair("asr-eff-model-src", info["modelSource"])}</div>'
        f'<div><dt>{_copy("settings.key_label", lang)}</dt><dd id="asr-eff-key">{escape(info["keyMask"])}</dd>'
        f'{src_pair("asr-eff-key-src", info["keySource"])}</div>'
        "</dl>"
        f'<p id="asr-override-note" class="settings-warning"{override_hidden}>{_copy("settings.override_note", lang)}</p>'
        f'<p id="asr-config-warning" class="settings-status error"{warn_hidden}>{escape(info["warning"])}</p>'
        "</div>"
        f'<form id="asr-form" class="settings-card" data-effective-base="{eff_base}" '
        f'data-default-base="{escape(config.DEFAULT_PROVIDER.base_url, quote=True)}" '
        f'data-default-model="{escape(config.DEFAULT_PROVIDER.model, quote=True)}" data-timeout="{int(asr.TEST_TIMEOUT)}" '
        f'data-seconds="{int(asr.TEST_AUDIO_SECONDS)}" data-kb="{kb}">'
        f'<label for="asr-preset">{_copy("settings.preset_label", lang)}</label>'
        f'<select id="asr-preset"><option value="siliconflow"{sel_zh}>{_copy("settings.preset_siliconflow", lang)}</option>'
        f'<option value="custom"{sel_cus}>{_copy("settings.preset_custom", lang)}</option></select>'
        f'<div class="settings-fields">'
        f'<label for="asr-base-url">{_copy("settings.base_label", lang)}</label>'
        f'<input id="asr-base-url" type="url" value="{eff_base}" autocomplete="off" spellcheck="false">'
        f'<label for="asr-model">{_copy("settings.model_label", lang)}</label>'
        f'<input id="asr-model" type="text" value="{eff_model}" autocomplete="off" spellcheck="false">'
        f'<label for="asr-api-key">{_copy("settings.key_label", lang)}</label>'
        f'<input id="asr-api-key" type="password" value="" placeholder="{_copy("js.settings_ph_keep_key", lang)}" autocomplete="new-password" spellcheck="false">'
        "</div>"
        '<div class="settings-actions">'
        f'<button type="button" id="asr-save" class="primary">{_copy("settings.save_btn", lang)}</button>'
        f'<button type="button" id="asr-test">{_copy("settings.test_btn", lang)}</button>'
        "</div>"
        f'<p id="asr-test-plan" class="settings-plan">{_copy("js.settings_test_plan", lang, url=escape(preview_url, quote=True), seconds=int(asr.TEST_AUDIO_SECONDS), kb=kb, model=escape(info["model"], quote=True))}</p>'
        f'<p class="settings-warning">{_copy("settings.storage_note", lang)}</p>'
        '<p id="asr-status" class="settings-status" role="status" aria-live="polite" hidden></p>'
        f'<p class="hint">{_copy("settings.precedence_note", lang)}</p>'
        "</form>" + _llm_settings_block(base_dir, lang) + "</section>"
    )


def _llm_settings_block(base_dir: Path, lang: str) -> str:
    info = config.llm_settings_info(base_dir, lang=lang)
    provider = config.llm_provider_for(info["api"], info["baseUrl"], info["model"])
    test_url = llm.endpoint(provider)
    kb_chars = len(llm.TEST_PROMPT)
    defaults_json = escape(json.dumps(info["defaults"], ensure_ascii=False), quote=True)
    sel_openai = ' selected' if info["api"] == "openai" else ""
    sel_anth = ' selected' if info["api"] == "anthropic" else ""
    override_hidden = "" if info["overridden"] else " hidden"
    warn_hidden = "" if info["warning"] else " hidden"

    def src_span(src_id: str, text: str) -> str:
        return (
            f'<small>{_copy("settings.source_prefix", lang)}'
            f'<span class="src-val" id="{src_id}">{escape(text)}</span></small>'
        )

    return (
        f'<h2 class="llm-section-head">{_copy("settings.llm_section", lang)}</h2>'
        f'<p class="hint">{_copy("settings.llm_card_hint", lang)}</p>'
        '<div class="settings-card">'
        f'<h3>{_copy("settings.effective_title", lang)}</h3>'
        '<dl class="settings-eff">'
        f'<div><dt>{_copy("settings.llm_api_label", lang)}</dt><dd id="llm-eff-api">{escape(info["apiLabel"])}</dd>'
        f'{src_span("llm-eff-api-src", info["apiSource"])}</div>'
        f'<div><dt>{_copy("settings.base_label", lang)}</dt><dd id="llm-eff-base">{escape(info["baseUrl"])}</dd>'
        f'{src_span("llm-eff-base-src", info["baseSource"])}</div>'
        f'<div><dt>{_copy("settings.model_label", lang)}</dt><dd id="llm-eff-model">{escape(info["model"])}</dd>'
        f'{src_span("llm-eff-model-src", info["modelSource"])}</div>'
        f'<div><dt>{_copy("settings.key_label", lang)}</dt><dd id="llm-eff-key">{escape(info["keyMask"])}</dd>'
        f'{src_span("llm-eff-key-src", info["keySource"])}</div>'
        '</dl>'
        f'<p id="llm-override-note" class="settings-warning"{override_hidden}>{_copy("settings.override_note", lang)}</p>'
        f'<p id="llm-config-warning" class="settings-status error"{warn_hidden}>{escape(info["warning"])}</p>'
        '</div>'
        f'<form id="llm-form" class="settings-card" data-effective-api="{info["api"]}" '
        f'data-effective-base="{escape(info["baseUrl"], quote=True)}" data-defaults="{defaults_json}" '
        f'data-timeout="{int(llm.TEST_TIMEOUT)}" data-test-chars="{kb_chars}" data-max-tokens="{llm.TEST_MAX_TOKENS}">'
        f'<label for="llm-api">{_copy("settings.llm_api_label", lang)}</label>'
        f'<select id="llm-api"><option value="openai"{sel_openai}>{_copy("settings.llm_api_openai", lang)}</option>'
        f'<option value="anthropic"{sel_anth}>{_copy("settings.llm_api_anthropic", lang)}</option></select>'
        '<div class="settings-fields">'
        f'<label for="llm-base-url">{_copy("settings.base_label", lang)}</label>'
        f'<input id="llm-base-url" type="url" value="{escape(info["baseUrl"], quote=True)}" autocomplete="off" spellcheck="false">'
        f'<label for="llm-model">{_copy("settings.model_label", lang)}</label>'
        f'<input id="llm-model" type="text" value="{escape(info["model"], quote=True)}" autocomplete="off" spellcheck="false">'
        f'<label for="llm-api-key">{_copy("settings.key_label", lang)}</label>'
        f'<input id="llm-api-key" type="password" value="" placeholder="{_copy("js.llm_ph_keep_key", lang)}" autocomplete="new-password" spellcheck="false">'
        '</div>'
        '<div class="settings-actions">'
        f'<button type="button" id="llm-save" class="primary">{_copy("settings.llm_save_btn", lang)}</button>'
        f'<button type="button" id="llm-test">{_copy("settings.test_btn", lang)}</button>'
        '</div>'
        f'<p id="llm-test-plan" class="settings-plan">{_copy("js.llm_test_plan", lang, url=escape(test_url, quote=True), chars=kb_chars, model=escape(info["model"], quote=True), maxTokens=llm.TEST_MAX_TOKENS)}</p>'
        f'<p class="settings-warning">{_copy("settings.storage_note", lang)}</p>'
        '<p id="llm-status" class="settings-status" role="status" aria-live="polite" hidden></p>'
        f'<p class="hint">{_copy("settings.llm_fallback_note", lang)}</p>'
        '</form>'
    )

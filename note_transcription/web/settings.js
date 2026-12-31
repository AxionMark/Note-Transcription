// 工单 #26：页内设置面板（对照 demo showSettings）：不重建 DOM，播放位置与草稿原样保留。
(() => {
  const panel = document.getElementById("settings-view");
  const openLink = document.getElementById("open-settings");
  const backBtn = document.getElementById("settings-back");
  const form = document.getElementById("asr-form");
  if (!panel || !openLink || !backBtn || !form) return;

  const presetSel = document.getElementById("asr-preset");
  const baseInput = document.getElementById("asr-base-url");
  const modelInput = document.getElementById("asr-model");
  const keyInput = document.getElementById("asr-api-key");
  const saveBtn = document.getElementById("asr-save");
  const testBtn = document.getElementById("asr-test");
  const statusEl = document.getElementById("asr-status");
  const planEl = document.getElementById("asr-test-plan");
  const overrideNote = document.getElementById("asr-override-note");
  const configWarning = document.getElementById("asr-config-warning");
  let savedWindowScroll = 0;

  const normBase = (value) => value.trim().replace(/\/+$/, "");

  function updateFormHints() {
    const changed = normBase(baseInput.value) !== normBase(form.dataset.effectiveBase || "");
    keyInput.placeholder = t(changed ? "js.settings_ph_need_key" : "js.settings_ph_keep_key");
    planEl.textContent = t("js.settings_test_plan", {
      url: normBase(baseInput.value) + "/audio/transcriptions",
      seconds: form.dataset.seconds || "1",
      kb: form.dataset.kb || "31",
      model: modelInput.value.trim(),
    });
    if (presetSel.value !== (normBase(baseInput.value) === normBase(form.dataset.defaultBase || "") ? "siliconflow" : "custom")) {
      presetSel.value = normBase(baseInput.value) === normBase(form.dataset.defaultBase || "") ? "siliconflow" : "custom";
    }
  }

  function openSettings() {
    if (!panel.hidden) return;
    savedWindowScroll = window.scrollY;
    if (document.body.classList.contains("sidebar-drawer-open") && typeof closeDrawer === "function") closeDrawer(false);
    if (clip && !clip.paused) clip.pause();
    panel.hidden = false;
    document.body.classList.add("settings-open");
    backBtn.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }

  function closeSettings() {
    if (panel.hidden) return;
    panel.hidden = true;
    document.body.classList.remove("settings-open");
    window.scrollTo(0, savedWindowScroll);
    const target = openLink.getClientRects().length ? openLink : backBtn;
    if (target && target.getClientRects().length) target.focus({ preventScroll: true });
  }

  function showStatus(message, cls) {
    statusEl.hidden = false;
    statusEl.className = "settings-status" + (cls ? " " + cls : "");
    statusEl.textContent = message;
  }

  function applyConfigInfo(info) {
    form.dataset.effectiveBase = info.baseUrl || "";
    document.getElementById("asr-eff-provider").textContent = info.providerLabel || "";
    document.getElementById("asr-eff-base").textContent = info.baseUrl || "";
    document.getElementById("asr-eff-model").textContent = info.model || "";
    document.getElementById("asr-eff-key").textContent = info.keyMask || "";
    document.getElementById("asr-eff-base-src").textContent = info.baseSource || "";
    document.getElementById("asr-eff-model-src").textContent = info.modelSource || "";
    document.getElementById("asr-eff-key-src").textContent = info.keySource || "";
    overrideNote.hidden = !info.overridden;
    configWarning.hidden = !info.warning;
    configWarning.textContent = info.warning || "";
    if (info.preset) presetSel.value = info.preset;
    updateFormHints();
  }

  async function postSettings(path, body) {
    const reply = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-NT-Settings": "1" },
      body: JSON.stringify(body),
    });
    return await reply.json();
  }

  openLink.addEventListener("click", (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openSettings();
  });
  backBtn.addEventListener("click", closeSettings);
  form.addEventListener("submit", (event) => event.preventDefault());
  baseInput.addEventListener("input", updateFormHints);
  modelInput.addEventListener("input", updateFormHints);

  presetSel.addEventListener("change", () => {
    if (presetSel.value === "siliconflow") {
      baseInput.value = form.dataset.defaultBase || "";
      modelInput.value = form.dataset.defaultModel || "";
    } else {
      if (normBase(baseInput.value) === normBase(form.dataset.defaultBase || "")) {
        baseInput.value = "";
      }
      baseInput.focus();
    }
    updateFormHints();
  });

  testBtn.addEventListener("click", async () => {
    testBtn.disabled = true;
    saveBtn.disabled = true;
    showStatus(t("js.settings_testing", { seconds: form.dataset.timeout || "15" }), "");
    try {
      const data = await postSettings("/api/settings/asr/test", {
        baseUrl: baseInput.value,
        model: modelInput.value,
        apiKey: keyInput.value,
      });
      showStatus(data.message || t("js.no_response"), data.ok ? "success" : "error");
    } catch {
      showStatus(t("js.no_response"), "error");
    } finally {
      testBtn.disabled = false;
      saveBtn.disabled = false;
    }
  });

  saveBtn.addEventListener("click", async () => {
    testBtn.disabled = true;
    saveBtn.disabled = true;
    showStatus(t("js.settings_saving"), "");
    try {
      const data = await postSettings("/api/settings/asr", {
        baseUrl: baseInput.value,
        model: modelInput.value,
        apiKey: keyInput.value,
      });
      if (data.ok) {
        keyInput.value = "";
        if (data.config) applyConfigInfo(data.config);
        showStatus(data.message, "success");
      } else {
        showStatus(data.message || t("js.not_saved"), "error");
      }
    } catch {
      showStatus(t("js.no_response"), "error");
    } finally {
      testBtn.disabled = false;
      saveBtn.disabled = false;
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || panel.hidden) return;
    if (document.querySelector("dialog[open]") || document.body.classList.contains("sidebar-drawer-open")) return;
    event.preventDefault();
    event.stopPropagation();
    closeSettings();
  }, true);
})();

// 工单 #27：笔记生成服务（LLM）独立配置卡，支持 OpenAI 兼容与 Anthropic Messages。
(() => {
  const form = document.getElementById("llm-form");
  if (!form) return;
  const apiSel = document.getElementById("llm-api");
  const baseInput = document.getElementById("llm-base-url");
  const modelInput = document.getElementById("llm-model");
  const keyInput = document.getElementById("llm-api-key");
  const saveBtn = document.getElementById("llm-save");
  const testBtn = document.getElementById("llm-test");
  const statusEl = document.getElementById("llm-status");
  const planEl = document.getElementById("llm-test-plan");
  const overrideNote = document.getElementById("llm-override-note");
  const configWarning = document.getElementById("llm-config-warning");
  const defaults = JSON.parse(form.dataset.defaults || "{}");

  const normBase = (value) => value.trim().replace(/\/+$/, "");

  function updateLlmHints() {
    const changed = apiSel.value !== form.dataset.effectiveApi || normBase(baseInput.value) !== normBase(form.dataset.effectiveBase);
    keyInput.placeholder = t(changed ? "js.llm_ph_need_key" : "js.llm_ph_keep_key");
    planEl.textContent = t("js.llm_test_plan", {
      url: normBase(baseInput.value) + (apiSel.value === "anthropic" ? "/messages" : "/chat/completions"),
      chars: form.dataset.testChars || "18",
      model: modelInput.value.trim(),
      maxTokens: form.dataset.maxTokens || "16",
    });
  }

  function showLlmStatus(message, cls) {
    statusEl.hidden = false;
    statusEl.className = "settings-status" + (cls ? " " + cls : "");
    statusEl.textContent = message;
  }

  function applyLlmInfo(info) {
    form.dataset.effectiveApi = info.api || "";
    form.dataset.effectiveBase = info.baseUrl || "";
    document.getElementById("llm-eff-api").textContent = info.apiLabel || "";
    document.getElementById("llm-eff-base").textContent = info.baseUrl || "";
    document.getElementById("llm-eff-model").textContent = info.model || "";
    document.getElementById("llm-eff-key").textContent = info.keyMask || "";
    document.getElementById("llm-eff-api-src").textContent = info.apiSource || "";
    document.getElementById("llm-eff-base-src").textContent = info.baseSource || "";
    document.getElementById("llm-eff-model-src").textContent = info.modelSource || "";
    document.getElementById("llm-eff-key-src").textContent = info.keySource || "";
    overrideNote.hidden = !info.overridden;
    configWarning.hidden = !info.warning;
    configWarning.textContent = info.warning || "";
    if (info.api) apiSel.value = info.api;
    updateLlmHints();
  }

  async function postLlm(path) {
    const reply = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-NT-Settings": "1" },
      body: JSON.stringify({ api: apiSel.value, baseUrl: baseInput.value, model: modelInput.value, apiKey: keyInput.value }),
    });
    return await reply.json();
  }

  apiSel.addEventListener("change", () => {
    const d = defaults[apiSel.value];
    if (d) {
      baseInput.value = d.baseUrl;
      modelInput.value = d.model;
    }
    updateLlmHints();
  });
  baseInput.addEventListener("input", updateLlmHints);
  modelInput.addEventListener("input", updateLlmHints);
  form.addEventListener("submit", (event) => event.preventDefault());

  testBtn.addEventListener("click", async () => {
    testBtn.disabled = true;
    saveBtn.disabled = true;
    showLlmStatus(t("js.settings_testing", { seconds: form.dataset.timeout || "15" }), "");
    try {
      const data = await postLlm("/api/settings/llm/test");
      showLlmStatus(data.message || t("js.no_response"), data.ok ? "success" : "error");
    } catch {
      showLlmStatus(t("js.no_response"), "error");
    } finally {
      testBtn.disabled = false;
      saveBtn.disabled = false;
    }
  });

  saveBtn.addEventListener("click", async () => {
    testBtn.disabled = true;
    saveBtn.disabled = true;
    showLlmStatus(t("js.settings_saving"), "");
    try {
      const data = await postLlm("/api/settings/llm");
      if (data.ok) {
        keyInput.value = "";
        if (data.config) applyLlmInfo(data.config);
        showLlmStatus(data.message, "success");
      } else {
        showLlmStatus(data.message || t("js.not_saved"), "error");
      }
    } catch {
      showLlmStatus(t("js.no_response"), "error");
    } finally {
      testBtn.disabled = false;
      saveBtn.disabled = false;
    }
  });
})();

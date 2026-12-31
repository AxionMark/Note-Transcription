// 工单 #32：本地原文字幕（只用已加载的本地 transcript units，不走云端、不受原文搜索或跟随开关影响）。

function captionUnitAt(at) {
  if (!units.length || !clip || clip.ended) return null;
  let lo = 0, hi = units.length - 1, found = null;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (units[mid].start <= at) { found = units[mid]; lo = mid + 1; } else hi = mid - 1;
  }
  return found && at < found.end ? found : null;
}

function positionCcSubtitle() {
  if (!ccSubtitle || !playerBar) return;
  ccSubtitle.style.bottom = `${playerBar.offsetHeight + 14}px`; // 始终位于控制条上方，普通与全屏都不遮控制条
}

function renderOriginalSubtitle() {
  if (!ccSubtitle) return;
  const unit = (clip && units.length && !clip.ended) ? captionUnitAt(clip.currentTime) : null;
  const origText = (originalCaptionOn && unit) ? unit.text : "";
  const langMap = transCaptionCache[activeTransLang];
  const transText = (bilingualCaptionOn && unit && langMap) ? (langMap[unit.key] || "") : "";
  if (!origText && !transText) {
    if (lastCcRenderSig !== "") {
      ccSubtitle.hidden = true;
      ccSubtitle.textContent = "";
      lastCcRenderSig = "";
    }
    return;
  }
  positionCcSubtitle();
  const sig = `${origText}\u0000${transText}`;
  if (sig !== lastCcRenderSig) {
    ccSubtitle.replaceChildren();
    if (origText) {
      const line = document.createElement("span");
      line.className = "cc-line cc-line-orig";
      line.textContent = origText;
      ccSubtitle.append(line);
    }
    if (transText) {
      const line = document.createElement("span");
      line.className = "cc-line cc-line-trans";
      line.textContent = transText;
      ccSubtitle.append(line);
    }
    lastCcRenderSig = sig;
  }
  ccSubtitle.hidden = false;
}

function syncCcAvailability() {
  if (!ccOriginal) return;
  const has = units.length > 0;
  ccOriginal.disabled = !has;
  if (ccBilingual) ccBilingual.disabled = !has; // 工单 #41：转写完成 shape() 后立即放开双语入口
  if (ccNoTranscript) ccNoTranscript.hidden = has;
  if (!has && originalCaptionOn) {
    originalCaptionOn = false;
    ccOriginal.checked = false;
    ccButton?.classList.remove("cc-on");
  }
  if (!has && bilingualCaptionOn) {
    bilingualCaptionOn = false;
    if (ccBilingual) ccBilingual.checked = false;
  }
  renderOriginalSubtitle();
}

let captionTickActive = false;

function captionTick() {
  if ((!originalCaptionOn && !bilingualCaptionOn) || !clip) {
    captionTickActive = false;
    return;
  }
  renderOriginalSubtitle();
  requestAnimationFrame(captionTick); // 开关开着就持续跟帧，保证句间空白与结束边界不残留上一句
}

function startCaptionTick() {
  if (captionTickActive || !clip) return;
  captionTickActive = true;
  requestAnimationFrame(captionTick);
}

function setOriginalCaption(on) {
  originalCaptionOn = Boolean(on) && units.length > 0;
  if (ccOriginal) ccOriginal.checked = originalCaptionOn;
  ccButton?.classList.toggle("cc-on", originalCaptionOn);
  renderOriginalSubtitle();
  if (originalCaptionOn) startCaptionTick();
}

function setCcMenu(open, moveFocus = true) {
  if (!ccMenu || !ccButton) return;
  ccMenu.hidden = !open;
  ccButton.setAttribute("aria-expanded", String(Boolean(open)));
  if (!moveFocus) return;
  if (open) {
    const vb = document.getElementById("video-box");
    if (vb && playerBar) ccMenu.style.maxHeight = `${Math.max(120, vb.clientHeight - playerBar.offsetHeight - 20)}px`; // 限制在画面区内，不遮控制条按钮
    positionCcSubtitle();
    const target = ccOriginal && !ccOriginal.disabled ? ccOriginal : ccClose;
    target?.focus({ preventScroll: true });
  } else {
    ccButton.focus({ preventScroll: true });
  }
}

if (ccButton && ccMenu) {
  ccButton.addEventListener("click", () => setCcMenu(ccMenu.hidden));
  ccClose?.addEventListener("click", () => setCcMenu(false));
  ccOriginal?.addEventListener("change", () => setOriginalCaption(ccOriginal.checked));
  ccMenu.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      setCcMenu(false);
      return;
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      const focusables = [...ccMenu.querySelectorAll("button, input:not(:disabled)")];
      if (!focusables.length) return;
      const at = focusables.indexOf(document.activeElement);
      const step = event.key === "ArrowDown" ? 1 : -1;
      event.preventDefault();
      focusables[(at + step + focusables.length) % focusables.length]?.focus({ preventScroll: true });
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || ccMenu.hidden) return;
    if (document.querySelector("dialog[open]")) return;
    const sp = document.getElementById("settings-view");
    if (sp && !sp.hidden) return;
    event.preventDefault();
    event.stopPropagation();
    setCcMenu(false);
  }, true);
  document.addEventListener("mousedown", (event) => {
    if (ccMenu.hidden || event.target.closest("#cc-menu") || event.target.closest("#cc-button") || event.target.closest("dialog")) return;
    setCcMenu(false, false);
  });
  if (window.ResizeObserver && playerBar) new ResizeObserver(() => positionCcSubtitle()).observe(playerBar);
  document.addEventListener("fullscreenchange", () => { positionCcSubtitle(); renderOriginalSubtitle(); });
  clip?.addEventListener("ratechange", renderOriginalSubtitle);
  syncCcAvailability();
}

// #33 双语字幕流程：首次/重发先确认 5 要素；同语言缓存复用不再发；失败保原文可重试；迟到结果丢弃。
(() => {
  const dialog = document.getElementById("trans-confirm-dialog");
  const okBtn = document.getElementById("trans-confirm-ok");
  const cancelBtn = document.getElementById("trans-confirm-cancel");
  const lineService = document.getElementById("trans-line-service");
  const lineContent = document.getElementById("trans-line-content");
  const lineLang = document.getElementById("trans-line-lang");
  if (!dialog || !okBtn || !cancelBtn || !ccBilingual || !ccTransLang || !id) return;

  function showStatus(text, isError = false) {
    if (!ccTransStatus) return;
    ccTransStatus.hidden = !text;
    ccTransStatus.textContent = text || "";
    ccTransStatus.classList.toggle("error", Boolean(text && isError));
  }

  function revertToggles() {
    ccBilingual.checked = bilingualCaptionOn;
    ccTransLang.value = activeTransLang;
  }

  async function postTranslation(lang, token) {
    showStatus(t("js.trans_generating"));
    if (ccTransRetry) ccTransRetry.hidden = true;
    const reply = await fetch(`/api/${id}/translate`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-NT-Settings": "1" },
      body: JSON.stringify({ targetLang: lang }),
    }).catch(() => null);
    const data = reply ? await reply.json().catch(() => null) : null;
    if (token !== transReqSeq) return; // 已有更新请求/已切走或关闭：迟到结果一律不采用
    if (!reply || !reply.ok || !data || !data.ok || !data.translations) {
      bilingualCaptionOn = Boolean(bilingualCaptionOn && transCaptionCache[activeTransLang]);
      revertToggles();
      renderOriginalSubtitle();
      showStatus((data && data.message) || t("js.no_response"), true);
      if (ccTransRetry) ccTransRetry.hidden = false;
      return;
    }
    transCaptionCache[lang] = data.translations; // 仅写内存对象
    activeTransLang = lang;
    bilingualCaptionOn = true;
    ccBilingual.checked = true;
    ccTransLang.value = lang;
    if (ccTransRetry) ccTransRetry.hidden = true;
    showStatus(t("js.trans_ready"));
    renderOriginalSubtitle();
    startCaptionTick();
  }

  async function openConfirmOrFail(lang) {
    const token = ++transReqSeq;
    showStatus("");
    const reply = await fetch(`/api/${id}/translate-preview?target=${encodeURIComponent(lang)}`).catch(() => null);
    const preview = reply && reply.ok ? await reply.json().catch(() => null) : null;
    if (token !== transReqSeq) return;
    if (!preview || !preview.ok || preview.configError || !preview.hasKey) {
      revertToggles();
      showStatus((preview && preview.configError) || t("js.no_response"), true);
      if (ccTransRetry) ccTransRetry.hidden = false;
      return; // 缺配置/预览失败：连确认框都不开，更不发 /translate
    }
    if (ccTransRetry) ccTransRetry.hidden = true;
    lineService.textContent = t("js.trans_line_service", {
      provider: preview.providerLabel, model: preview.model, url: preview.baseUrl,
    });
    lineContent.textContent = t("js.trans_line_content", {
      count: preview.unitCount,
      unitLabel: t(preview.bySentence ? "js.trans_unit_sentence" : "js.trans_unit_chunk"),
      chars: preview.charCount,
    });
    lineLang.textContent = t("js.trans_line_lang", { langLabel: preview.targetLabel });

    let confirmed = false;
    const onCancel = () => dialog.close();
    const onOk = () => {
      confirmed = true;
      dialog.close();
      void postTranslation(lang, token);
    };
    const onClose = () => {
      okBtn.removeEventListener("click", onOk);
      cancelBtn.removeEventListener("click", onCancel);
      dialog.removeEventListener("close", onClose);
      if (!confirmed) revertToggles(); // 取消按钮或 Esc 关闭：不发送任何翻译 POST
    };
    okBtn.addEventListener("click", onOk);
    cancelBtn.addEventListener("click", onCancel);
    dialog.addEventListener("close", onClose);
    dialog.showModal();
  }

  ccBilingual.addEventListener("change", () => {
    const wantLang = ccTransLang.value;
    if (!ccBilingual.checked) {
      transReqSeq++;
      bilingualCaptionOn = false;
      renderOriginalSubtitle();
      return;
    }
    if (transCaptionCache[wantLang]) {
      activeTransLang = wantLang;
      bilingualCaptionOn = true;
      if (ccTransRetry) ccTransRetry.hidden = true;
      showStatus(t("js.trans_cached"));
      renderOriginalSubtitle();
      startCaptionTick();
      return;
    }
    ccBilingual.checked = false;
    void openConfirmOrFail(wantLang);
  });

  ccTransLang.addEventListener("change", () => {
    const lang = ccTransLang.value;
    if (transCaptionCache[lang]) {
      activeTransLang = lang;
      renderOriginalSubtitle();
      return;
    }
    if (bilingualCaptionOn) {
      ccTransLang.value = activeTransLang;
      void openConfirmOrFail(lang);
    } else {
      activeTransLang = lang; // 只选语言不发送，开启时再确认
    }
  });

  ccTransRetry?.addEventListener("click", () => {
    void openConfirmOrFail(ccTransLang.value || activeTransLang);
  });
})();

// #34 默认翻译语言：设置页与 CC 菜单共享同一 localStorage 键（只存 'en'/'zh'），临时切换不写存储。
(() => {
  const PREF_KEY = "nt-subtitle-default-lang";
  const settingsSelect = document.getElementById("settings-trans-lang");
  const settingsStatus = document.getElementById("settings-trans-pref-status");
  const ccSaveBtn = document.getElementById("cc-save-default-lang");
  const ccPrefStatus = document.getElementById("cc-pref-status");
  const openSettingsLink = document.getElementById("open-settings");
  let lastSavedLang = "en";

  const validLang = (v) => (v === "zh" || v === "en" ? v : null);

  function readStoredDefault() {
    try {
      const v = validLang(window.localStorage.getItem(PREF_KEY));
      if (v) return v;
    } catch {
      // localStorage 被禁用时返回默认，不抛错
    }
    return "en";
  }

  function showPrefFeedback(el, message, ok) {
    if (!el) return;
    el.hidden = !message;
    el.textContent = message || "";
    el.classList.toggle("error", Boolean(message && !ok));
    el.classList.toggle("success", Boolean(message && ok));
    if (message && el === ccPrefStatus && ccMenu && !ccMenu.hidden) {
      ccMenu.scrollTop = Math.max(0, el.offsetTop + el.offsetHeight - ccMenu.clientHeight + 10); // 只滚菜单内部让提示与按钮露出
    }
  }

  function initFromStored() {
    const def = readStoredDefault();
    lastSavedLang = def;
    activeTransLang = def; // 只影响本会话目标语言变量；不开字幕、不发请求、不改界面语言
    if (ccTransLang) ccTransLang.value = def;
    if (settingsSelect) settingsSelect.value = def;
  }

  function saveDefault(lang, source) {
    if (!validLang(lang)) return false;
    try {
      window.localStorage.setItem(PREF_KEY, lang); // 只写语言代码这一个键，不存任何译文
    } catch {
      lastSavedLang = readStoredDefault();
      if (settingsSelect) settingsSelect.value = lastSavedLang; // 设置页下拉回到上次成功保存的值
      showPrefFeedback(source === "cc" ? ccPrefStatus : settingsStatus, t("js.trans_pref_failed"), false);
      return false; // 临时切换走 #33 的 change 处理（纯内存），完全不受影响
    }
    lastSavedLang = lang;
    activeTransLang = lang;
    if (ccTransLang) ccTransLang.value = lang;
    if (settingsSelect) settingsSelect.value = lang;
    if (bilingualCaptionOn) renderOriginalSubtitle(); // 有缓存才读缓存，绝不发请求
    const targetStatus = source === "cc" ? ccPrefStatus : settingsStatus;
    showPrefFeedback(targetStatus, t("js.trans_pref_saved"), true);
    return true;
  }

  initFromStored();

  settingsSelect?.addEventListener("change", () => saveDefault(settingsSelect.value, "settings"));
  ccSaveBtn?.addEventListener("click", () => saveDefault(ccTransLang ? ccTransLang.value : activeTransLang, "cc"));

  // 打开设置时同步显示存储里的默认值（不改动当前视频的临时语言状态）
  openSettingsLink?.addEventListener("click", () => {
    const def = readStoredDefault();
    lastSavedLang = def;
    if (settingsSelect) settingsSelect.value = def;
  });
  window.addEventListener("storage", (event) => {
    if (event.key !== PREF_KEY) return;
    lastSavedLang = readStoredDefault();
    if (settingsSelect) settingsSelect.value = lastSavedLang;
  });
})();

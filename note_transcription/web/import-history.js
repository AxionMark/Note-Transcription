// 导入弹窗（首页与项目页共用）：拖入/选择 → 上传 → 本机导入+转码 → 打开新项目
const drop = document.getElementById("drop");
const pick = document.getElementById("pick");
const up = document.getElementById("up");
const importer = document.getElementById("importer");
const importOpen = document.querySelector(".import-link");
const importClose = document.getElementById("import-close");
const importProgress = document.getElementById("import-progress");
const importMeter = document.getElementById("import-meter");
const importStages = document.getElementById("import-stages");
const importRecovery = document.getElementById("import-recovery");
const importRetry = document.getElementById("import-retry");
const importReselect = document.getElementById("import-reselect");
const POLL_MAX_FAILURES = 3;
let importSession = 0;
let importBusy = false;
let activeUpload = null;
let importReturnFocus = null;
let lastFile = null;

function openImporter(trigger) {
  if (!importer || !pick) return;
  importReturnFocus = trigger || importOpen;
  importSession += 1;
  importBusy = false;
  activeUpload = null;
  lastFile = null;
  pick.value = "";
  resetImportUi();
  if (clip) clip.pause();
  if (!importer.open) importer.showModal();
  drop?.focus({ preventScroll: true });
}

document.addEventListener("click", (event) => {
  const btn = event.target.closest("[data-open-import]");
  if (!btn || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  openImporter(btn);
});

if (importer && importOpen) {
  importOpen.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openImporter(importOpen);
  });
  if (importClose) importClose.addEventListener("click", () => importer.close());
  importer.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      importer.close();
    }
  });
  importer.addEventListener("close", () => {
    importSession += 1;
    importBusy = false;
    if (activeUpload) {
      activeUpload.abort();
      activeUpload = null;
    }
    drop?.classList.remove("over");
    if (pick) pick.value = "";
    const fallback = narrowSidebar.matches ? sidebarOpen : sidebarToggle;
    const target = importReturnFocus && importReturnFocus.getClientRects().length ? importReturnFocus : fallback;
    target?.focus({ preventScroll: true });
  });
}

const sidebar = document.querySelector(".sidebar");
const sidebarToggle = document.querySelector(".sidebar-toggle");
const sidebarOpen = document.querySelector(".sidebar-open");
const sidebarShade = document.querySelector(".sidebar-shade");
const appMain = document.querySelector(".app-main");
const narrowSidebar = window.matchMedia("(max-width: 1100px)");
let drawerReturnFocus = null;

function updateSidebar() {
  const open = document.body.classList.contains("sidebar-drawer-open");
  const closed = !narrowSidebar.matches && localStorage.getItem("nt-sidebar") === "closed";
  document.body.classList.toggle("sidebar-collapsed", closed);
  sidebar.inert = narrowSidebar.matches && !open;
  appMain.inert = open;
  sidebarToggle.setAttribute("aria-label", t(closed ? "js.sidebar_expand" : "js.sidebar_collapse"));
  sidebarToggle.textContent = closed ? "›" : "‹";
  sidebarOpen.setAttribute("aria-expanded", String(open));
  if (open) {
    sidebar.setAttribute("role", "dialog");
    sidebar.setAttribute("aria-modal", "true");
  } else {
    sidebar.removeAttribute("role");
    sidebar.removeAttribute("aria-modal");
  }
}

function closeDrawer(restoreFocus = true) {
  document.body.classList.remove("sidebar-drawer-open");
  updateSidebar();
  if (restoreFocus && drawerReturnFocus?.isConnected) drawerReturnFocus.focus({preventScroll: true});
  drawerReturnFocus = null;
}

function openDrawer() {
  if (!narrowSidebar.matches) return;
  drawerReturnFocus = document.activeElement && document.activeElement !== document.body ? document.activeElement : sidebarOpen;
  document.body.classList.add("sidebar-drawer-open");
  updateSidebar();
  sidebarToggle.focus({preventScroll: true});
}

if (sidebar) {
  updateSidebar();
  sidebarOpen.addEventListener("click", openDrawer);
  sidebarShade.addEventListener("click", () => closeDrawer());
  sidebarToggle.addEventListener("click", () => {
    if (narrowSidebar.matches) return closeDrawer();
    localStorage.setItem("nt-sidebar", document.body.classList.contains("sidebar-collapsed") ? "open" : "closed");
    updateSidebar();
  });
  sidebar.querySelectorAll("a").forEach((link) => link.addEventListener("click", () => {
    if (narrowSidebar.matches && !link.classList.contains("import-link")) closeDrawer(false);
  }));
  document.addEventListener("keydown", (event) => {
    if (!document.body.classList.contains("sidebar-drawer-open")) return;
    if (document.querySelector("dialog[open]")) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeDrawer();
    } else if (event.key === "Tab") {
      const items = [...sidebar.querySelectorAll("a[href], button, input")].filter((el) => el.getClientRects().length > 0);
      if (!items.length) return;
      const next = items.indexOf(document.activeElement) + (event.shiftKey ? -1 : 1);
      event.preventDefault();
      items[(next + items.length) % items.length].focus();
    }
  });
  narrowSidebar.addEventListener("change", () => {
    const moveFocus = document.body.classList.contains("sidebar-drawer-open") || sidebar.contains(document.activeElement);
    closeDrawer(false);
    if (moveFocus) (narrowSidebar.matches ? sidebarOpen : sidebarToggle).focus({preventScroll: true});
  });
}

if (drop && pick && up) {
  drop.addEventListener("dragover", (event) => {
    event.preventDefault();
    drop.classList.add("over");
  });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (event) => {
    event.preventDefault();
    drop.classList.remove("over");
    const file = event.dataTransfer && event.dataTransfer.files[0];
    if (file) send(file);
  });
  drop.addEventListener("click", (event) => {
    if (event.target !== pick) pick.click();
  });
  drop.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      pick.click();
    }
  });
  pick.addEventListener("change", () => {
    const file = pick.files[0];
    pick.value = "";
    if (file) send(file);
  });
}

function resetImportUi() {
  if (!up) return;
  up.hidden = true;
  up.textContent = "";
  up.className = "";
  if (importProgress) importProgress.hidden = true;
  if (importMeter) {
    importMeter.hidden = false;
    importMeter.value = 0;
  }
  importStages?.querySelectorAll("li").forEach((li) => { li.className = ""; });
  if (importRecovery) importRecovery.hidden = true;
}

function stageItem(name) {
  return importStages ? importStages.querySelector(`li[data-stage="${name}"]`) : null;
}

function stageLabel(name) {
  return stageItem(name)?.textContent || name;
}

function showImportProgress(stageName, pct) {
  if (!importProgress || !importMeter) return;
  importProgress.hidden = false;
  importMeter.hidden = false;
  if (importRecovery) importRecovery.hidden = true;
  importStages?.querySelectorAll("li").forEach((li) => {
    const name = li.dataset.stage;
    const order = ["upload", "import", "prepare"].indexOf(name);
    const activeOrder = ["upload", "import", "prepare"].indexOf(stageName);
    li.className = order < activeOrder ? "done" : (name === stageName ? "on" : "");
  });
  if (pct === null) {
    importMeter.removeAttribute("value");
  } else {
    importMeter.value = pct;
  }
}

function failImport(message, failedStage, extra = null) {
  importBusy = false;
  if (importProgress) importProgress.hidden = false;
  if (importMeter) importMeter.hidden = true;
  if (importRecovery) importRecovery.hidden = false;
  importStages?.querySelectorAll("li").forEach((li) => {
    li.classList.remove("on");
    if (li.dataset.stage === failedStage) li.classList.add("failed");
  });
  if (extra?.kind === "unreadable_video" && up) renderUnreadableImportError(up, extra.name || "", extra.raw || "");
  else say(message, true);
}

if (importRetry) {
  importRetry.addEventListener("click", () => {
    if (importBusy) return;
    if (lastFile) send(lastFile);
    else pick?.click();
  });
}
if (importReselect) {
  importReselect.addEventListener("click", () => {
    if (!pick || importBusy) return;
    pick.value = "";
    pick.click();
  });
}

function send(file) {
  if (!importer || !importer.open || importBusy) return;
  importBusy = true;
  lastFile = file;
  const session = importSession;
  showImportProgress("upload", 0);
  say(t("js.uploading", {pct: 0}));
  const xhr = new XMLHttpRequest();
  activeUpload = xhr;
  xhr.open("POST", "/upload");
  xhr.setRequestHeader("X-File-Name", encodeURIComponent(file.name));
  xhr.upload.onprogress = (event) => {
    if (session !== importSession) return;
    if (event.lengthComputable) {
      const pct = Math.round((event.loaded / event.total) * 100);
      showImportProgress("upload", pct);
      say(t("js.uploading", {pct}));
    } else {
      showImportProgress("upload", null);
      say(t("js.uploading_indeterminate"));
    }
  };
  xhr.upload.onload = () => {
    if (session !== importSession) return;
    showImportProgress("import", null);
    say(t("js.importing", {name: file.name}));
  };
  xhr.onload = () => {
    if (session !== importSession) return;
    activeUpload = null;
    const note = xhr.responseText || t("js.upload_failed");
    if (xhr.status !== 200) {
      failImport(note, "upload");
      return;
    }
    let data;
    try {
      data = JSON.parse(note);
    } catch (error) {
      failImport(t("js.not_json"), "upload");
      return;
    }
    watch(data, session);
  };
  xhr.onerror = () => {
    if (session !== importSession) return;
    activeUpload = null;
    failImport(t("js.upload_cut"), "upload");
  };
  xhr.onabort = () => {
    if (session !== importSession) return;
    activeUpload = null;
    importBusy = false;
  };
  xhr.send(file);
}

async function watch(data, session) {
  showImportProgress("import", null);
  say(t("js.importing", {name: data.name}));
  let pollFailures = 0;
  let activeStage = "import";
  for (;;) {
    if (session !== importSession || !importer.open) return;
    const reply = await fetch(`/job/${data.job}`).catch(() => null);
    if (session !== importSession || !importer.open) return;
    if (!reply) {
      pollFailures += 1;
      if (pollFailures >= POLL_MAX_FAILURES) return failImport(t("js.no_response"), activeStage);
      say(t("js.no_response"));
      await new Promise((done) => setTimeout(done, 500));
      continue;
    }
    if (reply.status === 404) return failImport(t("js.job_gone"), activeStage);
    const snap = reply.ok ? await reply.json().catch(() => null) : null;
    if (!snap) {
      pollFailures += 1;
      if (pollFailures >= POLL_MAX_FAILURES) return failImport(t("js.job_gone"), activeStage);
      await new Promise((done) => setTimeout(done, 500));
      continue;
    }
    pollFailures = 0;
    if (snap.current_step === "import" || snap.current_step === "prepare") activeStage = snap.current_step;
    if (snap.status === "done") {
      if (session !== importSession || !importer.open) return;
      if (importProgress) importProgress.hidden = false;
      if (importMeter) {
        importMeter.hidden = false;
        importMeter.value = 100;
      }
      if (importRecovery) importRecovery.hidden = true;
      importStages?.querySelectorAll("li").forEach((li) => { li.className = "done"; });
      importBusy = false;
      say(t("js.opening"));
      await openImportedProject(data.project);
      return;
    }
    if (snap.status === "failed") {
      if (session !== importSession || !importer.open) return;
      const failedStage = snap.current_step === "prepare" ? "prepare" : "import";
      if (snap.error_kind === "unreadable_video") {
        return failImport("", failedStage, { kind: "unreadable_video", name: data.name, raw: (snap.log || []).join("\n") });
      }
      return failImport(t("js.import_failed_at", {
        stage: stageLabel(failedStage),
        detail: snap.detail || t("js.import_failed"),
      }), failedStage);
    }
    showImportProgress(activeStage, null);
    say(t("js.stage_with_detail", {stage: stageLabel(activeStage), detail: snap.detail || stageLabel(activeStage)}));
    await new Promise((done) => setTimeout(done, 500));
  }
}

async function openImportedProject(targetPid) {
  const targetUrl = `/p/${targetPid}`;
  if (id === targetPid) {
    importer.close();
    return;
  }
  if (id && (hasUnsavedChanges() || saveCyclePromise)) {
    say(t("js.import_saving_draft"));
    const saved = await persistDraft();
    if (!importer.open) return;
    if (!saved.ok) {
      const message = t("js.import_save_failed", {error: saved.error});
      if (importer.open) say(message, true);
      showNoteError(message);
      return;
    }
  }
  try { sessionStorage.setItem("nt-import-autoplay", targetPid); } catch {}
  location.href = targetUrl;
}

function say(message, failed) {
  up.textContent = message;
  up.className = failed ? "failed" : "";
  up.setAttribute("role", failed ? "alert" : "status");
}

// 侧栏历史：搜索过滤、键盘选择与未保存修改离开确认（工单 #17）
const sidebarHistory = document.querySelector(".history-nav");
const leaveDialog = document.getElementById("leave-dialog");
let pendingLeaveHref = "";
let leaveDrawerWasOpen = false;
let leaveFlushInProgress = false;
let bypassBeforeUnload = false;
let draftBaseline = "";

function filterHistory(term) {
  if (!sidebarHistory) return;
  const needle = (term || "").trim().toLowerCase();
  let visible = 0;
  sidebarHistory.querySelectorAll(".history-group").forEach((group) => {
    let groupVisible = 0;
    group.querySelectorAll(".history-item").forEach((item) => {
      const show = !needle || (item.dataset.search || item.textContent.toLowerCase()).includes(needle);
      item.hidden = !show;
      if (show) {
        highlightTitle(item, needle);
        groupVisible += 1;
      }
    });
    group.hidden = groupVisible === 0;
    visible += groupVisible;
  });
  const empty = document.getElementById("history-empty");
  const hasAny = sidebarHistory.querySelectorAll(".history-item").length > 0;
  if (empty && hasAny) empty.hidden = visible > 0;
  filterIndexList(term);
}

function visibleHistoryItems() {
  if (!sidebarHistory) return [];
  return [...sidebarHistory.querySelectorAll(".history-item")].filter((item) => !item.hidden && item.getClientRects().length > 0);
}

if (historyQuery) {
  historyQuery.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") {
      const items = visibleHistoryItems();
      if (items.length) {
        event.preventDefault();
        items[0].focus();
      }
    }
  });
}

if (sidebarHistory) {
  sidebarHistory.addEventListener("error", (event) => {
    if (event.target instanceof HTMLImageElement) event.target.remove();
  }, true);
  sidebarHistory.addEventListener("keydown", (event) => {
    const link = event.target.closest("a.history-item");
    if (!link) return;
    const items = visibleHistoryItems();
    const at = items.indexOf(link);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      items[(at + step + items.length) % items.length]?.focus();
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      if (historyQuery) historyQuery.focus();
    }
  });
  sidebarHistory.addEventListener("click", (event) => {
    const link = event.target.closest("a.history-item");
    if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    if (link.pathname === location.pathname) {
      event.preventDefault();
      if (narrowSidebar.matches) closeDrawer();
      return;
    }
    if (hasUnsavedChanges() || saveCyclePromise) {
      event.preventDefault();
      if (leaveFlushInProgress) return;
      leaveFlushInProgress = true;
      const targetHref = link.href;
      void (async () => {
        // #30：切项目先尝试把未落盘草稿冲刷到本地；成功直接跳，失败留在原页给明确选择与重试入口
        const result = await runSaveCycle(true);
        leaveFlushInProgress = false;
        if (result.ok && !hasUnsavedChanges() && !saveCyclePromise) {
          location.href = targetHref;
          return;
        }
        pendingLeaveHref = targetHref;
        leaveDrawerWasOpen = narrowSidebar.matches;
        leaveDialog?.showModal();
      })();
    }
  });
}

if (leaveDialog && document.getElementById("leave-stay") && document.getElementById("leave-go")) {
  document.getElementById("leave-stay").addEventListener("click", () => {
    leaveDialog.close();
    if (leaveDrawerWasOpen) {
      openDrawer();
      historyQuery?.focus({ preventScroll: true });
    } else if (typeof editingNote !== "undefined" && editingNote && view) {
      view.focus({ preventScroll: true });
    } else {
      (richEditor && !richEditor.hidden ? richEditor : editor)?.focus({ preventScroll: true });
    }
  });
  document.getElementById("leave-go").addEventListener("click", () => {
    const target = pendingLeaveHref;
    leaveDialog.close();
    bypassBeforeUnload = true; // 用户已在离开确认框明确选择放弃，不再触发二次原生确认
    if (target) location.href = target;
  });
}

function hasUnsavedChanges() {
  if (typeof editingNote !== "undefined" && editingNote && view) return view.innerHTML !== draftBaseline;
  if (richEditor && !richEditor.hidden) return richEditor.innerHTML !== draftBaseline;
  if (editor && !editor.hidden) return editor.value !== draftBaseline;
  return false;
}

// 桌面端才有退出按钮（工单 #9）：令牌是服务端渲染进页面的，数据都在盘上，退出无损
const quitButton = document.getElementById("quit");
if (quitButton) quitButton.addEventListener("click", quit);

async function quit() {
  quitButton.disabled = true;
  quitButton.textContent = t("js.quitting");
  let stopped = true;
  try {
    const reply = await fetch("/quit", {
      method: "POST",
      headers: {"X-NT-Token": (window.NT && window.NT.quit) || ""},
    });
    stopped = reply.ok;
  } catch (error) {
    stopped = true; // 服务已经停了，连接被掐断算成功
  }
  if (up) say(t(stopped ? "js.quit_done" : "js.quit_failed"), !stopped);
}

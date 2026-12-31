// 编辑笔记、大纲定位、专注模式、导出（工单 #5）
const view = document.getElementById("view");
const editor = document.getElementById("editor");
const richEditor = document.getElementById("editor-rich");
const editButton = document.getElementById("edit");
const saveButton = document.getElementById("save");
const copyButton = document.getElementById("copy");
const tip = document.getElementById("tip");
const focusButton = document.getElementById("focus");
const formatBar = document.getElementById("format");
const boldButton = document.getElementById("bold");
const italicButton = document.getElementById("italic");

if (saveButton && editor) saveButton.addEventListener("click", save);
if (copyButton) copyButton.addEventListener("click", copyNote);
if (focusButton) {
  if (localStorage.getItem("nt-focus") === "on") setFocus(true);
  focusButton.addEventListener("click", () => setFocus(!document.body.classList.contains("focus")));
}

const languageLink = document.querySelector(".lang");
if (id && languageLink) {
  const switchStateKey = "nt-language-switch:" + id;
  languageLink.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const targetHref = languageLink.href;
    const state = {lang: languageLink.pathname.split("/").pop(), time: clip?.currentTime};
    void (async () => {
      // #30 / #37：切语言先冲刷草稿；写入失败仍带草稿跨页，并在新语言下恢复失败提示与重试入口
      let lastResult = null;
      if (!saveConflict && (editingNote || hasUnsavedChanges() || saveCyclePromise)) lastResult = await runSaveCycle(true);
      if (hasUnsavedChanges() && view) {
        state.draft = view.innerHTML;
        if (saveConflict || (lastResult && !lastResult.ok && lastResult.conflict)) {
          state.conflict = true;
          state.error = lastResult?.error || "";
        } else if (state.draft && (noteSaveErrorShown || (lastResult && !lastResult.ok))) {
          state.saveFailed = true;
          state.error = lastResult?.error || "";
        }
      } else if (!editingNote && view?.hidden && editor) {
        state.draft = editor.value;
      }
      try {
        sessionStorage.setItem(switchStateKey, JSON.stringify(state));
      } catch {
        if (state.draft) { showNoteError(t("js.language_state_failed")); return; }
      }
      bypassBeforeUnload = true;
      location.href = targetHref;
    })();
  });
}

function restoreLanguageSwitch(key) {
  let state;
  try {
    state = JSON.parse(sessionStorage.getItem(key));
    if (!state || state.lang !== window.NT.lang) return;
    sessionStorage.removeItem(key);
  } catch {
    return;
  }
  if (clip && Number.isFinite(state.time)) {
    const seekBack = () => { clip.currentTime = state.time; };
    if (clip.readyState) seekBack();
    else clip.addEventListener("loadedmetadata", seekBack, {once: true});
  }
  if (typeof state.draft === "string" && view && editor) {
    const cleanHtml = view.innerHTML;
    const diskMarkdown = editor.value;
    view.replaceChildren(safeEditorDraft(state.draft));
    setEditing(true);
    lastSavedMarkdown = diskMarkdown;
    savedMarkdown = diskMarkdown;
    draftBaseline = cleanHtml; // 未落盘草稿相对干净原文保持脏状态
    if (state.conflict) enterSaveConflict(state.error || t("js.save_conflict_status"));
    else if (state.saveFailed) showAutosaveFailure(state.error || t("js.no_response"));
    else setTimeout(() => scheduleAutosave(), 50);
  }
}

function safeEditorDraft(html) {
  const template = document.createElement("template");
  template.innerHTML = html;
  // Keep the editor's formatting and timestamp links without restoring executable markup.
  for (const element of template.content.querySelectorAll("*")) {
    if (/^(script|style)$/.test(element.localName)) {
      element.remove();
      continue;
    }
    if (element.namespaceURI !== "http://www.w3.org/1999/xhtml" ||
        !/^(a|b|br|div|em|h[1-4]|i|li|ol|p|span|strong|ul)$/.test(element.localName)) {
      element.replaceWith(...element.childNodes);
      continue;
    }
    const stamp = element.matches("a.stamp") && element.getAttribute("href");
    const points = element.matches("ul.points");
    for (const name of element.getAttributeNames()) element.removeAttribute(name);
    if (points) element.className = "points";
    if (stamp && /^#(?:s|seg)-\d+$/.test(stamp)) {
      element.className = "stamp";
      element.setAttribute("href", stamp);
      const sm = stamp.match(/^#(s|seg)-(\d+)$/);
      if (sm[1] === "s") element.setAttribute("data-sent", sm[2]);
      else element.setAttribute("data-seg", sm[2]);
    }
  }
  return template.content;
}

// 工单 #24：点正文原地编辑，手动保存不刷新页面，播放/阅读位置/选区不重置
const saveStatus = document.getElementById("save-status");
const saveRetryButton = document.getElementById("save-retry");
// 工单 #28：只给首段符合条件的概括加展示 class，标签用 CSS 伪元素生成，不写进 DOM 文本，也不动原稿。
function isSummarySentence(text) {
  const trimmed = (text || "").trim();
  if (trimmed.length < 8 || trimmed.length > 300) return false;
  const body = trimmed.replace(/[。！？.!?…]+["”」』）)]*$/u, "").replace(/["”」』）)]*$/u, "");
  if (/[。！？!?…]/.test(body)) return false;
  return !/\.(?:\s|$)/.test(body);
}

function decorateNoteView() {
  if (!view) return;
  view.querySelectorAll("p.note-summary").forEach((el) => el.classList.remove("note-summary"));
  let node = view.firstElementChild;
  if (node && node.tagName === "H1") node = node.nextElementSibling;
  if (node && node.tagName === "P" && isSummarySentence(node.textContent)) {
    node.classList.add("note-summary");
  }
}

decorateNoteView();
let editingNote = false;
let savedViewHtml = view ? view.innerHTML : "";
let savedMarkdown = editor ? editor.value : "";
// #30 自动保存状态：单飞（一次只发一个 /save 请求）+ 写完后再比最新内容循环追赶，杜绝旧稿晚到覆盖新稿与并发重复写。
const AUTO_SAVE_DELAY = 800;
let autoSaveTimer = null;
let saveCyclePromise = null;
let saveSeq = Date.now(); // 跨刷新也保持单调递增，配合服务端 rev 拒绝晚到的旧版本
let lastSavedMarkdown = editor ? editor.value : "";
let noteSaveErrorShown = false;
let lastSavedVersion = view ? view.closest(".note")?.dataset.noteVersion || "" : "";
let saveConflict = false;

function isEditing() {
  return editingNote || Boolean((editor && !editor.hidden) || (richEditor && !richEditor.hidden));
}

function setEditing(on) {
  const enabled = Boolean(on);
  if (!view) return;
  if (enabled && (editingNote || view.closest(".note")?.dataset.noteExists !== "1")) return;
  const scrollTop = view.scrollTop;
  if (enabled) {
    editingNote = true;
    view.hidden = false;
    view.contentEditable = "true";
    if (editor) editor.hidden = true;
    if (richEditor) richEditor.hidden = true;
    view.focus({ preventScroll: true });
    draftBaseline = view.innerHTML;
    lastSavedMarkdown = currentEditorMarkdown();
    savedMarkdown = lastSavedMarkdown;
    if (saveRetryButton) saveRetryButton.hidden = true;
    setAutosaveUi("clean");
  } else {
    editingNote = false;
    view.contentEditable = "false";
    view.removeAttribute("contenteditable");
    view.innerHTML = savedViewHtml;
    decorateNoteView();
    view.scrollTop = scrollTop;
    if (editor) {
      editor.hidden = true;
      editor.value = savedMarkdown;
      editor.dataset.saved = savedMarkdown;
    }
    if (richEditor) richEditor.hidden = true;
    draftBaseline = view.innerHTML;
    if (noteOutlineOpen()) renderOutlineItems();
  }
  if (saveButton) saveButton.hidden = !enabled;
  if (tip) tip.hidden = !enabled;
  if (!enabled) hideFormatBar();
  else updateFormatBar();
  if (!enabled && saveStatus) saveStatus.hidden = true;
  if (!enabled && saveRetryButton) saveRetryButton.hidden = true;
  if (editButton) editButton.textContent = t(enabled ? "js.edit_close" : "js.edit_open");
}

if (editButton) {
  editButton.addEventListener("click", () => {
    if (isEditing()) void closeEditingSafely();
    else setEditing(true);
  });
}
if (saveRetryButton) {
  saveRetryButton.addEventListener("mousedown", (event) => event.preventDefault());
  saveRetryButton.addEventListener("click", () => void save());
}
if (saveButton && formatBar) {
  saveButton.addEventListener("mousedown", (event) => event.preventDefault());
  formatBar.addEventListener("mousedown", (event) => event.preventDefault());
}
if (view) {
  // mousedown 阶段开启 contenteditable 且不 preventDefault：浏览器原生在点击的文字落点放光标
  view.addEventListener("mousedown", (event) => {
    if (editingNote || event.button !== 0 || event.target.closest("a.stamp")) return;
    if (view.closest(".note")?.dataset.noteExists !== "1") return;
    setEditing(true);
  });
  view.addEventListener("paste", (event) => {
    if (!editingNote) return;
    event.preventDefault();
    const text = event.clipboardData ? event.clipboardData.getData("text/plain") : "";
    if (text) document.execCommand("insertText", false, text);
  });
  view.addEventListener("drop", (event) => {
    if (editingNote) event.preventDefault();
  });
  view.addEventListener("input", () => {
    if (editingNote) scheduleAutosave();
  });
}

window.addEventListener("beforeunload", (event) => {
  if (!bypassBeforeUnload && (hasUnsavedChanges() || saveCyclePromise || autoSaveTimer)) {
    event.preventDefault();
    event.returnValue = "";
  }
});

// 工单 #31：仅在可编辑正文里有非空文字选区时显示浮动工具，选区经 mousedown preventDefault 保留。
const clearFormatButton = document.getElementById("clear-format");
let savedFormatRange = null;
let isComposingNote = false;

function insideNode(container, node) {
  return Boolean(node && (node === container || container.contains(node)));
}

function validNoteSelection() {
  if (!editingNote || !view || view.getAttribute("contenteditable") !== "true") return null;
  const sec = view.closest(".note");
  if (sec && sec.classList.contains("view-outline-mode")) return null;
  const sel = window.getSelection();
  if (!sel || !sel.rangeCount || sel.isCollapsed) return null;
  const range = sel.getRangeAt(0);
  if (!insideNode(view, range.commonAncestorContainer) || !insideNode(view, sel.anchorNode) || !insideNode(view, sel.focusNode)) return null;
  for (const node of [range.commonAncestorContainer, sel.anchorNode, sel.focusNode]) {
    const el = node.nodeType === Node.TEXT_NODE ? node.parentElement : node;
    if (el && el.closest("a.stamp")) return null;
  }
  if (!range.toString().trim()) return null;
  const rect = range.getBoundingClientRect();
  if (!rect.width && !rect.height) return null;
  return range;
}

function hideFormatBar() {
  if (formatBar) formatBar.hidden = true;
}

function positionFormatBar(rect) {
  formatBar.hidden = false;
  const bw = formatBar.offsetWidth || 210;
  const bh = formatBar.offsetHeight || 38;
  const center = rect.left + rect.width / 2;
  const maxLeft = Math.max(8, window.innerWidth - bw - 8);
  const left = Math.min(Math.max(8, center - bw / 2), maxLeft);
  let top = rect.top - bh - 8;
  if (top < 8) top = rect.bottom + 8; // 首行/贴近顶部时放到选区下方
  top = Math.min(Math.max(8, top), Math.max(8, window.innerHeight - bh - 8));
  formatBar.style.left = `${Math.round(left)}px`;
  formatBar.style.top = `${Math.round(top)}px`;
}

function updateFormatBar() {
  if (!formatBar) return;
  if (isComposingNote) { hideFormatBar(); return; }
  const range = validNoteSelection();
  if (!range) {
    savedFormatRange = null;
    hideFormatBar();
    return;
  }
  savedFormatRange = range.cloneRange();
  positionFormatBar(range.getBoundingClientRect());
}

function applyNoteFormat(command) {
  if (!editingNote || !view || view.getAttribute("contenteditable") !== "true") return;
  const current = validNoteSelection();
  const range = current || (savedFormatRange && savedFormatRange.startContainer.isConnected ? savedFormatRange : null);
  if (!range) return;
  const sel = window.getSelection();
  sel.removeAllRanges();
  sel.addRange(range);
  document.execCommand(command, false, null);
  savedFormatRange = sel.rangeCount ? sel.getRangeAt(0).cloneRange() : range;
  updateFormatBar();
}

if (formatBar) {
  formatBar.addEventListener("mousedown", (event) => event.preventDefault());
  if (boldButton) boldButton.addEventListener("click", () => applyNoteFormat("bold"));
  if (italicButton) italicButton.addEventListener("click", () => applyNoteFormat("italic"));
  if (clearFormatButton) clearFormatButton.addEventListener("click", () => applyNoteFormat("removeFormat"));
  document.addEventListener("selectionchange", updateFormatBar);
  window.addEventListener("scroll", hideFormatBar, { passive: true });
  document.addEventListener("mousedown", (event) => {
    if (!formatBar.hidden && !event.target.closest("#format") && !event.target.closest("#view")) hideFormatBar();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !formatBar.hidden) hideFormatBar();
  });
  view.addEventListener("scroll", hideFormatBar, { passive: true });
  view.addEventListener("compositionstart", () => { isComposingNote = true; hideFormatBar(); });
  view.addEventListener("compositionend", () => { isComposingNote = false; updateFormatBar(); });
}

function currentEditorMarkdown() {
  if (editingNote && view) return htmlToMarkdown(view);
  if (richEditor && !richEditor.hidden) return htmlToMarkdown(richEditor);
  return editor ? editor.value : "";
}

function setAutosaveUi(state) {
  if (!saveStatus) return;
  saveStatus.dataset.state = state;
  saveStatus.hidden = !editingNote && state !== "error" && state !== "conflict";
  if (state === "clean") saveStatus.textContent = t("js.save_done");
  else if (state === "dirty") saveStatus.textContent = t("js.autosave_unsaved");
  else if (state === "saving") saveStatus.textContent = t("js.autosave_saving");
  else if (state === "conflict") saveStatus.textContent = t("js.save_conflict_status");
  else saveStatus.textContent = t("js.autosave_failed");
  if (saveRetryButton) saveRetryButton.hidden = state !== "error";
}

function showAutosaveFailure(error) {
  setAutosaveUi("error");
  showNoteError(t("js.autosave_error_hint", { error }));
  noteSaveErrorShown = true;
}

async function sendDraftOnce(text) {
  const reply = await fetch(`/save/${id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, base: lastSavedVersion, rev: ++saveSeq }),
  }).catch(() => null);
  if (!reply) return { ok: false, error: `${t("js.not_saved")}：${t("js.no_response")}` };
  const raw = await reply.text();
  if (reply.status === 409) return { ok: false, conflict: true, error: raw.slice(0, 300) };
  if (!reply.ok) return { ok: false, error: `${t("js.not_saved")}：${raw.slice(0, 200)}` };
  try {
    const data = JSON.parse(raw);
    return { ok: true, skipped: data.skipped === "stale", version: data.version || "" };
  } catch {
    return { ok: true, skipped: false };
  }
}

function runSaveCycle(manual = false) {
  if (autoSaveTimer) { clearTimeout(autoSaveTimer); autoSaveTimer = null; }
  if (saveConflict) return Promise.resolve({ ok: false, conflict: true, error: t("js.save_conflict_status") });
  if (saveCyclePromise) return saveCyclePromise; // 加入正在跑的链：它的循环会一直写到最新稿
  saveCyclePromise = (async () => {
    let lastError = "";
    let conflictHit = false;
    while (true) {
      const target = currentEditorMarkdown();
      if (target === lastSavedMarkdown) break; // 内容没变去重：不重复 POST，也不为无改动生成备份
      setAutosaveUi("saving");
      const result = await sendDraftOnce(target);
      if (!result.ok) { lastError = result.error; conflictHit = Boolean(result.conflict); break; }
      if (result.skipped) { lastError = t("js.save_conflict_status"); conflictHit = true; break; }
      if (result.version) lastSavedVersion = result.version;
      lastSavedMarkdown = target;
      savedMarkdown = target;
      if (editor) { editor.value = target; editor.dataset.saved = target; }
    }
    if (conflictHit) {
      enterSaveConflict(lastError);
      return { ok: false, conflict: true, error: lastError };
    }
    if (lastError) {
      showAutosaveFailure(lastError);
      return { ok: false, error: lastError, markdown: lastSavedMarkdown };
    }
    const errorBox = document.getElementById("note-error");
    if (noteSaveErrorShown && errorBox) { errorBox.hidden = true; noteSaveErrorShown = false; }
    if (editingNote && view) draftBaseline = view.innerHTML;
    setAutosaveUi("clean");
    // 保存落定后取一次服务端渲染结果作关闭编辑时的视图缓存；不碰当前编辑 DOM 与光标
    if (id) {
      const pageReply = await fetch(`/p/${id}`).catch(() => null);
      if (pageReply && pageReply.ok) {
        const nextDoc = new DOMParser().parseFromString(await pageReply.text(), "text/html");
        const nextView = nextDoc.getElementById("view");
        if (nextView) savedViewHtml = nextView.innerHTML;
      } else if (view) {
        savedViewHtml = view.innerHTML;
      }
    }
    return { ok: true, markdown: lastSavedMarkdown };
  })().finally(() => { saveCyclePromise = null; });
  return saveCyclePromise;
}

function scheduleAutosave() {
  if (!editingNote || !id || saveConflict) return;
  if (currentEditorMarkdown() === lastSavedMarkdown && !saveCyclePromise) {
    if (noteSaveErrorShown) return;
    draftBaseline = view.innerHTML;
    setAutosaveUi("clean");
    return;
  }
  setAutosaveUi("dirty");
  if (saveCyclePromise) return; // 在跑的循环收尾前会再次比对最新稿，不必另起计时器
  if (autoSaveTimer) clearTimeout(autoSaveTimer);
  autoSaveTimer = setTimeout(() => {
    autoSaveTimer = null;
    void runSaveCycle(false);
  }, AUTO_SAVE_DELAY);
}

async function closeEditingSafely() {
  if (autoSaveTimer) { clearTimeout(autoSaveTimer); autoSaveTimer = null; }
  if (saveCyclePromise || (editingNote && currentEditorMarkdown() !== lastSavedMarkdown)) {
    const result = await runSaveCycle(true);
    if (!result.ok) return; // 保存失败不关闭编辑，保住草稿、报错与重试入口
  }
  setEditing(false);
}

async function persistDraft() {
  return runSaveCycle(true);
}

async function save() {
  if (!saveButton) return;
  saveButton.disabled = true;
  try {
    await runSaveCycle(true);
  } finally {
    saveButton.disabled = false;
  }
}

// 所有编辑状态变量初始化后再恢复跨语言草稿，避免 TDZ 中断整段打包脚本（工单 #37）。
if (id) restoreLanguageSwitch("nt-language-switch:" + id);

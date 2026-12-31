function wrapMarkedLines(inner, mark) {
  return inner
    .split("\n")
    .map((part) => (part.trim() ? `${mark}${part.trim()}${mark}` : ""))
    .join("\n");
}

function htmlToMarkdown(root) {
  function walkInline(node) {
    if (node.nodeType === Node.TEXT_NODE) return node.nodeValue.replace(/\n+/g, " ");
    if (node.nodeType !== Node.ELEMENT_NODE) return "";
    const tag = node.tagName.toLowerCase();
    if (tag === "br") return "\n";
    if (tag === "a" && node.classList.contains("stamp")) {
      return `[${node.textContent.trim()}](${node.getAttribute("href")})`;
    }
    const inner = Array.from(node.childNodes).map(walkInline).join("");
    // 服务端按行解析 Markdown：跨行（<br>）粗斜体拆成每行一对标记，重开才不会丢格式或露出裸 **
    if (tag === "strong" || tag === "b") return wrapMarkedLines(inner, "**");
    if (tag === "em" || tag === "i") return wrapMarkedLines(inner, "*");
    if (tag === "div" || tag === "p") return `${inner}\n`;
    return inner;
  }
  const inlineOf = (node) =>
    Array.from(node.childNodes).map(walkInline).join("").replace(/\n{3,}/g, "\n\n").replace(/\n+$/g, "").trim();
  const blocks = [];
  for (const el of root.children) {
    const tag = el.tagName.toLowerCase();
    if (/^h[1-4]$/.test(tag)) {
      const text = inlineOf(el).replace(/\n/g, " ").trim();
      if (text) blocks.push(`${"#".repeat(Number(tag[1]))} ${text}`);
    } else if (tag === "ul" || tag === "ol") {
      const items = [...el.children]
        .filter((x) => x.tagName.toLowerCase() === "li")
        .map((li) => inlineOf(li).replace(/\n/g, "\n  ").trim())
        .filter(Boolean)
        .map((text) => `- ${text}`);
      if (items.length) blocks.push(items.join("\n"));
    } else if (tag === "li") {
      const text = inlineOf(el).trim();
      if (text) blocks.push(`- ${text}`);
    } else {
      const text = inlineOf(el);
      if (text) blocks.push(text);
    }
  }
  return blocks.length ? blocks.join("\n\n").trim() + "\n" : "";
}

function currentNoteMarkdown() {
  if (editingNote && view) return hasUnsavedChanges() || saveConflict ? htmlToMarkdown(view) : editor.value;
  if (richEditor && !richEditor.hidden) return htmlToMarkdown(richEditor);
  return editor ? editor.value : "";
}

async function writeClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      // 权限被拒时继续尝试隐藏 textarea 兜底
    }
  }
  const field = document.createElement("textarea");
  field.value = text;
  field.setAttribute("readonly", "");
  field.style.position = "fixed";
  field.style.opacity = "0";
  document.body.append(field);
  try {
    field.select();
    if (!document.execCommand("copy")) throw new Error("copy failed");
  } finally {
    field.remove();
  }
}

async function copyNote() {
  const text = currentNoteMarkdown();
  const label = copyButton.textContent;
  try {
    await writeClipboard(text);
    copyButton.textContent = t("js.copy_done");
    setTimeout(() => { copyButton.textContent = label; }, 1500);
  } catch (error) {
    copyButton.textContent = t("js.copy_failed");
    showNoteError(t("js.copy_failed"));
    setTimeout(() => { copyButton.textContent = label; }, 2500);
  }
}

function downloadNote(link) {
  try {
    const text = currentNoteMarkdown();
    const url = URL.createObjectURL(new Blob([text], { type: "text/markdown;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = link.dataset.filename || "note.md";
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    const label = link.textContent;
    link.textContent = t(hasUnsavedChanges() ? "js.export_draft_done" : "js.export_done");
    setTimeout(() => { link.textContent = label; }, 1800);
  } catch (error) {
    window.location.href = link.getAttribute("href");
  }
}

document.addEventListener("click", (event) => {
  const link = event.target.closest && event.target.closest("a.header-export, a.tools-export");
  if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  downloadNote(link);
});

// 标题少于两个就不占地方
// 工单 #29：智能笔记 / 大纲双视图切换。目录只活在独立面板里，不常驻正文上方，也不给标题改 id。
const noteSection = view ? view.closest(".note") : null;
const tabNoteButton = document.getElementById("tab-note");
const tabOutlineButton = document.getElementById("tab-outline");
const outlinePanel = document.getElementById("outline-panel");

function noteOutlineOpen() {
  return Boolean(noteSection && noteSection.classList.contains("view-outline-mode"));
}

function outlineHeadings() {
  if (!view) return [];
  const sub = [...view.querySelectorAll("h2, h3")];
  return sub.length ? sub : [...view.querySelectorAll("h1")];
}

function renderOutlineItems() {
  if (!outlinePanel || !view) return;
  outlinePanel.replaceChildren();
  const headings = outlineHeadings();
  if (!headings.length) {
    const empty = document.createElement("p");
    empty.className = "outline-empty";
    empty.textContent = t("js.note_tabs_empty");
    outlinePanel.append(empty);
    return;
  }
  const list = document.createElement("div");
  list.className = "outline-list";
  list.setAttribute("role", "list");
  headings.forEach((head, at) => {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "outline-item";
    item.setAttribute("role", "listitem");
    item.dataset.headingIndex = String(at);
    item.dataset.level = head.tagName.slice(1);
    item.textContent = head.textContent.trim();
    item.addEventListener("click", () => {
      // 按打开时记录的第 at 个标题序号定位（重名标题各归各）
      const current = outlineHeadings()[at];
      if (!current) return;
      setOutlineMode(false);
      if (window.getComputedStyle(view).overflowY === "visible") {
        // 窄屏 #view 不内滚，随窗口滚动：滚到目标标题并留出顶边距（工单 #42）
        window.scrollTo(0, Math.max(0, current.getBoundingClientRect().top + window.scrollY - 16));
      } else {
        const delta = current.getBoundingClientRect().top - view.getBoundingClientRect().top;
        view.scrollTop = view.scrollTop + delta - 8;
      }
      tabNoteButton?.focus({ preventScroll: true });
    });
    item.addEventListener("keydown", (event) => {
      const buttons = [...outlinePanel.querySelectorAll(".outline-item")];
      const pos = buttons.indexOf(item);
      let next = -1;
      if (event.key === "ArrowDown") next = (pos + 1) % buttons.length;
      else if (event.key === "ArrowUp") next = (pos - 1 + buttons.length) % buttons.length;
      else if (event.key === "Home") next = 0;
      else if (event.key === "End") next = buttons.length - 1;
      if (next >= 0) {
        event.preventDefault();
        buttons[next].focus({ preventScroll: true });
      }
    });
    list.append(item);
  });
  outlinePanel.append(list);
}

function setOutlineMode(show) {
  if (!noteSection || !outlinePanel || !tabNoteButton || !tabOutlineButton) return;
  noteSection.classList.toggle("view-outline-mode", Boolean(show));
  outlinePanel.hidden = !show;
  if (show) hideFormatBar();
  tabNoteButton.setAttribute("aria-selected", String(!show));
  tabOutlineButton.setAttribute("aria-selected", String(Boolean(show)));
  if (show) renderOutlineItems();
}

if (noteSection && tabNoteButton && tabOutlineButton && outlinePanel) {
  tabNoteButton.addEventListener("click", () => setOutlineMode(false));
  tabOutlineButton.addEventListener("click", () => setOutlineMode(true));
  tabNoteButton.addEventListener("keydown", (event) => {
    if (event.key === "ArrowRight") {
      event.preventDefault();
      setOutlineMode(true);
      tabOutlineButton.focus({ preventScroll: true });
    }
  });
  tabOutlineButton.addEventListener("keydown", (event) => {
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      setOutlineMode(false);
      tabNoteButton.focus({ preventScroll: true });
    }
  });
}

let focusSavedViewScroll = 0;
let focusSavedWindowScroll = 0;

function setFocus(on) {
  const enabled = Boolean(on);
  const wasFocus = document.body.classList.contains("focus");
  if (enabled && !wasFocus) {
    focusSavedViewScroll = view ? view.scrollTop : 0;
    focusSavedWindowScroll = window.scrollY;
  }
  document.body.classList.toggle("focus", enabled);
  localStorage.setItem("nt-focus", enabled ? "on" : "off");
  if (focusButton) {
    focusButton.textContent = t(enabled ? "js.focus_on" : "js.focus_off");
    focusButton.setAttribute("aria-pressed", String(enabled));
  }
  if (!enabled && wasFocus) {
    const restore = () => {
      if (view) view.scrollTop = focusSavedViewScroll;
      if (window.scrollY !== focusSavedWindowScroll) window.scrollTo(0, focusSavedWindowScroll);
    };
    restore();
    requestAnimationFrame(restore);
    const active = document.activeElement;
    if (focusButton && (!active || !active.getClientRects().length)) focusButton.focus({ preventScroll: true });
  }
}

// Esc 优先级：已打开的对话框 > 窄屏抽屉 > 退出专注（捕获阶段拦截，避免一次 Esc 连退两层）
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !document.body.classList.contains("focus")) return;
  if (document.querySelector("dialog[open]")) return;
  event.preventDefault();
  event.stopPropagation();
  if (document.body.classList.contains("sidebar-drawer-open")) {
    closeDrawer();
    return;
  }
  setFocus(false);
}, true);

// 导入完成跳转到新项目时自动尝试播放一次；一次性标记，手动刷新不触发
if (clip && id) {
  try {
    if (sessionStorage.getItem("nt-import-autoplay") === id) {
      sessionStorage.removeItem("nt-import-autoplay");
      const playing = clip.play();
      if (playing && playing.catch) playing.catch(() => {});
    }
  } catch {}
}

// 工作台前端：把 note.md 里的时间标记接上播放器。没有构建步骤，直接就是这段。
// 界面文案由服务端按语言塞进 window.NT.copy（工单 #8），这里只做占位符替换。
const COPY = (window.NT && window.NT.copy) || {};

function t(key, fmt) {
  let text = COPY[key] || key;
  Object.keys(fmt || {}).forEach((name) => {
    text = text.split("{" + name + "}").join(fmt[name]);
  });
  return text;
}

const parts = location.pathname.split("/");
const id = parts[1] === "p" ? parts[2] : null;
const clip = document.getElementById("clip");
const source = document.getElementById("source");
const lines = document.getElementById("lines");
const query = document.getElementById("query");
const hits = document.getElementById("hits");
const historyQuery = document.getElementById("history-query");
const followButton = document.getElementById("follow");
const speedButton = document.getElementById("speed");
const muteButton = document.getElementById("mute");
const fullscreenButton = document.getElementById("fullscreen");
let following = true;
let speed = 1;
let units = []; // 原文面板成行的单位：有句级时间就用句子，否则退回片段
let bySentence = false;
let rows = {}; // "s7" / "seg3" -> 单位，笔记里的时间标记按这个找落点

if (id) {
  fetch(`/api/${id}`)
    .then((reply) => (reply.ok ? reply.json() : null))
    .then((data) => {
      if (!data) return;
      shape(data);
      render("");
      if (clip) clip.addEventListener("timeupdate", () => follow(clip.currentTime));
      if (clip && units.some((unit) => unit.words.length) && clip.requestVideoFrameCallback) {
        const frame = () => {
          if (source && source.open) follow(clip.currentTime);
          clip.requestVideoFrameCallback(frame);
        };
        clip.requestVideoFrameCallback(frame);
      }
    });
}
if (query) query.addEventListener("input", () => render(query.value));
if (historyQuery) historyQuery.addEventListener("input", () => filterHistory(historyQuery.value));
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    (historyQuery || query)?.focus();
  }
});
if (followButton) followButton.addEventListener("click", toggleFollow);
if (speedButton) speedButton.addEventListener("click", toggleSpeed);
if (muteButton) muteButton.addEventListener("click", toggleMute);
if (fullscreenButton) fullscreenButton.addEventListener("click", toggleFullscreen);
document.querySelectorAll("a.stamp").forEach((stamp) => {
  stamp.addEventListener("click", (event) => {
    event.preventDefault();
    seek(stamp.dataset.sent ? rows["s" + stamp.dataset.sent] : rows["seg" + stamp.dataset.seg]);
  });
});

// 老项目没有 sentences，继续按片段成行，跳转精度回到 25 秒（工单 #7 的回退）
function shape(data) {
  const segments = (data.segments || []).map((item) => unitOf(item, "seg" + item.index));
  const sentences = (data.sentences || []).map((item) => unitOf(item, "s" + item.id));
  bySentence = sentences.length > 0;
  units = bySentence ? sentences : segments;
  rows = Object.fromEntries([...segments, ...sentences].map((unit) => [unit.key, unit]));
}

function unitOf(item, key) {
  return {key, seg: item.seg || item.index, start: item.start, end: item.end, text: item.text, words: item.words || []};
}

function clock(seconds) {
  const total = Math.round(seconds);
  const stamp = String(Math.floor(total / 60)).padStart(2, "0");
  return `${stamp}:${String(total % 60).padStart(2, "0")}`;
}

// 检索、点击回看、随播放定位（工单 #4、#7）
function render(term) {
  if (!lines) return;
  const needle = (term || "").trim().toLowerCase();
  let previous = null;
  const items = units.map((unit) => {
    const li = document.createElement("li");
    li.hidden = Boolean(needle) && !unit.text.toLowerCase().includes(needle);
    li.dataset.key = unit.key;
    li.dataset.start = unit.start;
    li.dataset.end = unit.end;
    if (bySentence && unit.seg !== previous) li.className = "head";
    previous = unit.seg;
    const stamp = document.createElement("b");
    stamp.className = "clock";
    stamp.textContent = clock(unit.start);
    li.append(stamp, ...wordNodes(unit, needle));
    li.addEventListener("click", () => seek(unit));
    return li;
  });
  lines.replaceChildren(...items);
  const found = items.filter((item) => !item.hidden).length;
  if (hits) hits.textContent = needle ? t("js.hits", {found, total: units.length, unit: t(bySentence ? "js.hits_sentence" : "js.hits_chunk")}) : "";
  if (clip) follow(clip.currentTime);
}

function wordNodes(unit, needle) {
  const out = [];
  let cursor = 0;
  for (const word of unit.words) {
    const at = unit.text.indexOf(word.text, cursor);
    if (at < 0) continue;
    out.push(...matches(unit.text.slice(cursor, at), needle, unit.text, cursor));
    const button = document.createElement("button");
    button.type = "button";
    button.className = "word";
    button.dataset.start = word.start;
    button.dataset.end = word.end;
    button.title = t("js.word_seek", {time: clock(word.start)});
    button.append(...matches(word.text, needle, unit.text, at));
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      seek(word);
    });
    out.push(button);
    cursor = at + word.text.length;
  }
  out.push(...matches(unit.text.slice(cursor), needle, unit.text, cursor));
  return out;
}

function matches(text, needle, whole = text, offset = 0) {
  if (!needle) return [document.createTextNode(text)];
  const out = [];
  const lower = whole.toLowerCase();
  let at = 0;
  let cursor = 0;
  for (;;) {
    const spot = lower.indexOf(needle, at);
    if (spot < 0 || spot >= offset + text.length) break;
    const start = Math.max(0, spot - offset);
    const end = Math.min(text.length, spot + needle.length - offset);
    if (end > 0) {
      if (start > cursor) out.push(document.createTextNode(text.slice(cursor, start)));
      const mark = document.createElement("mark");
      mark.textContent = text.slice(start, end);
      out.push(mark);
      cursor = end;
    }
    at = spot + needle.length;
  }
  out.push(document.createTextNode(text.slice(cursor)));
  return out;
}

function seek(unit) {
  if (!clip || !unit) return;
  clip.currentTime = unit.start;
  clip.play();
  follow(unit.start);
}

// 播放时高亮并定位正在说的那一句（没有句级数据时是那一段）
function follow(at) {
  if (!lines) return;
  let active = null;
  lines.querySelectorAll("li").forEach((line) => {
    if (!line.hidden && Number(line.dataset.start) <= at && at < Number(line.dataset.end)) active = line;
    line.classList.remove("on");
    line.querySelectorAll(".word").forEach((word) => {
      word.classList.toggle("on", !line.hidden && Number(word.dataset.start) <= at && at < Number(word.dataset.end));
    });
  });
  if (!active) return;
  active.classList.add("on");
  if (following && source && source.open) active.scrollIntoView({ block: "nearest" });
}

function toggleFollow() {
  following = !following;
  followButton.setAttribute("aria-pressed", String(following));
  followButton.textContent = t(following ? "js.follow_on" : "js.follow_off");
  if (following && clip) follow(clip.currentTime);
}

function toggleSpeed() {
  const speeds = [1, 1.25, 1.5, 2, 0.75];
  speed = speeds[(speeds.indexOf(speed) + 1) % speeds.length];
  if (clip) clip.playbackRate = speed;
  speedButton.textContent = `${speed}×`;
}

function toggleMute() {
  if (!clip) return;
  clip.muted = !clip.muted;
  muteButton.textContent = clip.muted ? "🔇" : t("tools.mute");
}

function toggleFullscreen() {
  if (!clip) return;
  if (document.fullscreenElement) document.exitFullscreen();
  else if (clip.requestFullscreen) clip.requestFullscreen();
}

// 从页面触发真实流水线，轮询阶段进度
const panel = document.getElementById("job");
const force = document.getElementById("force");
const buttons = Array.from(document.querySelectorAll(".steps button"));

buttons.forEach((button) => {
  button.addEventListener("click", () => start(button.dataset.step));
});

async function start(step) {
  if (step !== "prepare" && !confirm(t("js.confirm_spend", {step}))) return;
  let reply;
  try {
    reply = await fetch(`/run/${id}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ step: step, force: Boolean(force && force.checked) }),
    });
  } catch (error) {
    return show({ status: "failed", stage: t("js.no_server"), detail: String(error), log: [] });
  }
  const raw = await reply.text();
  let data = null;
  try {
    data = JSON.parse(raw);
  } catch (error) {
    data = null;
  }
  if (!reply.ok) {
    return show({ status: "failed", stage: t("js.not_started"), detail: (data && data.job) || raw, log: [] });
  }
  buttons.forEach((button) => (button.disabled = true));
  show({ status: "running", stage: t("js.queued"), detail: "", log: [] });
  poll(data.job);
}

async function poll(name) {
  for (;;) {
    const reply = await fetch(`/job/${name}`);
    if (!reply.ok) {
      // 服务重启过就查不到这个任务了，别把按钮永久按住
      buttons.forEach((button) => (button.disabled = false));
      return show({ status: "failed", stage: t("js.job_gone"), detail: t("js.job_gone_detail"), log: [] });
    }
    const snap = await reply.json().catch(() => null);
    if (!snap) return;
    show(snap);
    if (snap.status !== "running") {
      buttons.forEach((button) => (button.disabled = false));
      if (snap.status === "done") setTimeout(() => location.reload(), 900);
      return;
    }
    await new Promise((done) => setTimeout(done, 700));
  }
}

function show(snap) {
  if (!panel) return;
  panel.hidden = false;
  panel.className = snap.status;
  const log = (snap.log || []).map((line) => `<li>${plain(line)}</li>`).join("");
  panel.innerHTML = `<b>${plain(snap.stage)}</b><span>${plain(snap.detail)}</span><ul>${log}</ul>`;
}

// 首页：拖进来一个视频 → 上传 → 导入 + 转码 → 打开笔记页
const drop = document.getElementById("drop");
const pick = document.getElementById("pick");
const up = document.getElementById("up");
const importer = document.getElementById("importer");
const importOpen = document.querySelector(".import-link");
const importClose = document.getElementById("import-close");

if (importer && importOpen) {
  importOpen.addEventListener("click", (event) => {
    event.preventDefault();
    closeDrawer();
    importer.showModal();
  });
  if (importClose) importClose.addEventListener("click", () => importer.close());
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
  drawerReturnFocus = document.activeElement;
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
    if (narrowSidebar.matches) closeDrawer(false);
  }));
  document.addEventListener("keydown", (event) => {
    if (!document.body.classList.contains("sidebar-drawer-open")) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeDrawer();
    } else if (event.key === "Tab") {
      const items = [...sidebar.querySelectorAll("a[href], button")];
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
    const file = event.dataTransfer.files[0];
    if (file) send(file);
  });
  drop.addEventListener("click", () => pick.click());
  drop.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") pick.click();
  });
  pick.addEventListener("change", () => {
    if (pick.files[0]) send(pick.files[0]);
  });
}

function send(file) {
  up.hidden = false;
  up.className = "";
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/upload");
  xhr.setRequestHeader("X-File-Name", encodeURIComponent(file.name));
  xhr.upload.onprogress = (event) => {
    if (event.lengthComputable) say(t("js.uploading", {pct: Math.round((event.loaded / event.total) * 100)}));
  };
  xhr.onload = () => {
    const note = xhr.responseText || t("js.upload_failed");
    if (xhr.status !== 200) return say(note, true);
    let data;
    try {
      data = JSON.parse(note);
    } catch (error) {
      return say(t("js.not_json"), true);
    }
    watch(data);
  };
  xhr.onerror = () => say(t("js.upload_cut"), true);
  xhr.send(file);
}

async function watch(data) {
  say(t("js.importing", {name: data.name}));
  for (;;) {
    const reply = await fetch(`/job/${data.job}`);
    const snap = reply.ok ? await reply.json().catch(() => null) : null;
    if (!snap) return;
    if (snap.status === "done") {
      say(t("js.opening"));
      location.href = `/p/${data.project}`;
      return;
    }
    if (snap.status === "failed") return say(snap.detail || t("js.import_failed"), true);
    say(snap.detail || t("js.transcoding"));
    await new Promise((done) => setTimeout(done, 700));
  }
}

function say(message, failed) {
  up.textContent = message;
  up.className = failed ? "failed" : "";
}

function filterHistory(term) {
  const needle = (term || "").trim().toLowerCase();
  const rows = Array.from(document.querySelectorAll(".list li[data-name]"));
  let visible = 0;
  rows.forEach((row) => {
    const show = !needle || row.textContent.toLowerCase().includes(needle);
    row.hidden = !show;
    if (show) visible += 1;
  });
  const empty = document.getElementById("history-empty");
  if (empty) empty.hidden = visible > 0 || rows.length === 0;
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

function plain(value) {
  const node = document.createElement("span");
  node.textContent = value == null ? "" : String(value);
  return node.innerHTML;
}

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

if (view) outline();
if (editButton && saveButton && editor && view) {
  editButton.addEventListener("click", () => setEditing(editor.hidden));
  saveButton.addEventListener("click", save);
}
if (copyButton) copyButton.addEventListener("click", copyNote);
if (focusButton) {
  if (localStorage.getItem("nt-focus") === "on") setFocus(true);
  focusButton.addEventListener("click", () => setFocus(!document.body.classList.contains("focus")));
}

const languageLink = document.querySelector(".lang");
if (id && languageLink) {
  const switchStateKey = "nt-language-switch:" + id;
  restoreLanguageSwitch(switchStateKey);
  languageLink.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const state = {lang: languageLink.pathname.split("/").pop(), time: clip?.currentTime};
    if (view?.hidden && editor) state.draft = richEditor ? richEditor.innerHTML : editor.value;
    try {
      sessionStorage.setItem(switchStateKey, JSON.stringify(state));
    } catch {
      event.preventDefault();
      show({status: "failed", stage: t("js.language_state_failed"), detail: "", log: []});
    }
  });
}

function restoreLanguageSwitch(key) {
  let state;
  try {
    state = JSON.parse(sessionStorage.getItem(key));
    if (state?.lang !== window.NT.lang) return;
    sessionStorage.removeItem(key);
  } catch {
    return;
  }
  if (clip && Number.isFinite(state.time)) {
    const seekBack = () => { clip.currentTime = state.time; };
    if (clip.readyState) seekBack();
    else clip.addEventListener("loadedmetadata", seekBack, {once: true});
  }
  if (editor && typeof state.draft === "string") {
    if (richEditor) richEditor.replaceChildren(safeEditorDraft(state.draft));
    else editor.value = state.draft;
    setEditing(true);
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
    }
  }
  return template.content;
}

function setEditing(on) {
  view.hidden = on;
  editor.hidden = Boolean(richEditor) || !on;
  if (richEditor) richEditor.hidden = !on;
  saveButton.hidden = !on;
  tip.hidden = !on;
  if (formatBar) formatBar.hidden = !on;
  editButton.textContent = t(on ? "js.edit_close" : "js.edit_open");
  if (!on) editor.value = editor.dataset.saved || editor.value;
}

if (boldButton) boldButton.addEventListener("click", () => formatSelection("bold"));
if (italicButton) italicButton.addEventListener("click", () => formatSelection("italic"));

function formatSelection(command) {
  if (richEditor && !richEditor.hidden) {
    richEditor.focus();
    document.execCommand(command);
    return;
  }
  wrapSelection(command === "bold" ? "**" : "*");
}

function wrapSelection(mark) {
  if (!editor) return;
  const start = editor.selectionStart;
  const end = editor.selectionEnd;
  const selected = editor.value.slice(start, end);
  editor.setRangeText(`${mark}${selected || "文本"}${mark}`, start, end, "select");
  editor.focus();
}

async function save() {
  saveButton.disabled = true;
  if (richEditor && !richEditor.hidden) editor.value = htmlToMarkdown(richEditor);
  const reply = await fetch(`/save/${id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: editor.value }),
  }).catch(() => null);
  if (!reply) {
    saveButton.disabled = false;
    return show({ status: "failed", stage: t("js.not_saved"), detail: t("js.no_response"), log: [] });
  }
  const raw = await reply.text();
  if (!reply.ok) {
    saveButton.disabled = false;
    return show({ status: "failed", stage: t("js.not_saved"), detail: raw.slice(0, 200), log: [] });
  }
  editor.dataset.saved = editor.value;
  location.reload();
}

function htmlToMarkdown(root) {
  const walk = (node) => {
    if (node.nodeType === Node.TEXT_NODE) return node.nodeValue;
    if (node.nodeType !== Node.ELEMENT_NODE) return "";
    const content = Array.from(node.childNodes).map(walk).join("");
    const tag = node.tagName.toLowerCase();
    if (/^h[1-4]$/.test(tag)) return `${"#".repeat(Number(tag[1]))} ${content.trim()}\n\n`;
    if (tag === "strong" || tag === "b") return `**${content}**`;
    if (tag === "em" || tag === "i") return `*${content}*`;
    if (tag === "li") return `- ${content.trim()}\n`;
    if (tag === "p" || tag === "div") return `${content.trim()}\n\n`;
    if (tag === "a" && node.classList.contains("stamp")) return `[${content}](${node.getAttribute("href")})`;
    return content;
  };
  return walk(root).replace(/\n{3,}/g, "\n\n").trim() + "\n";
}

async function copyNote() {
  const text = editor ? editor.value : "";
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
    } else {
      const field = document.createElement("textarea");
      field.value = text;
      field.setAttribute("readonly", "");
      field.style.position = "fixed";
      field.style.opacity = "0";
      document.body.append(field);
      field.select();
      if (!document.execCommand("copy")) throw new Error("copy failed");
      field.remove();
    }
    const label = copyButton.textContent;
    copyButton.textContent = t("js.copy_done");
    setTimeout(() => { copyButton.textContent = label; }, 1500);
  } catch (error) {
    copyButton.textContent = t("js.copy_failed");
    setTimeout(() => { copyButton.textContent = t("tools.copy"); }, 2500);
  }
}

// 标题少于两个就不占地方
function outline() {
  const heads = view.querySelectorAll("h2, h3");
  if (heads.length < 2) return;
  const nav = document.createElement("nav");
  nav.className = "toc";
  heads.forEach((head, at) => {
    head.id = `h${at + 1}`;
    const link = document.createElement("a");
    link.href = `#h${at + 1}`;
    link.textContent = head.textContent;
    nav.append(link);
  });
  const tools = document.querySelector(".tools");
  if (tools) tools.after(nav);
}

function setFocus(on) {
  document.body.classList.toggle("focus", on);
  localStorage.setItem("nt-focus", on ? "on" : "off");
  focusButton.textContent = t(on ? "js.focus_on" : "js.focus_off");
}

// 工作台前端：把 note.md 里的时间标记接上播放器。没有构建步骤，直接就是这段。
const parts = location.pathname.split("/");
const id = parts[1] === "p" ? parts[2] : null;
const clip = document.getElementById("clip");
const source = document.getElementById("source");
const lines = document.getElementById("lines");
const query = document.getElementById("query");
const hits = document.getElementById("hits");
let segments = [];

if (id) {
  fetch(`/api/${id}`)
    .then((reply) => (reply.ok ? reply.json() : null))
    .then((data) => {
      if (!data) return;
      segments = data.segments;
      render("");
      if (clip) clip.addEventListener("timeupdate", () => follow(clip.currentTime));
    });
}
if (query) query.addEventListener("input", () => render(query.value));
document.querySelectorAll("a.stamp").forEach((stamp) => {
  stamp.addEventListener("click", (event) => {
    event.preventDefault();
    jump(Number(stamp.dataset.seg));
  });
});

function clock(seconds) {
  const total = Math.round(seconds);
  const stamp = String(Math.floor(total / 60)).padStart(2, "0");
  return `${stamp}:${String(total % 60).padStart(2, "0")}`;
}

// 检索、点击回看、随播放定位（工单 #4）
function render(term) {
  if (!lines) return;
  const needle = (term || "").trim().toLowerCase();
  const found = segments.filter((seg) => !needle || seg.text.toLowerCase().includes(needle));
  lines.replaceChildren(
    ...segments.map((seg) => {
      const li = document.createElement("li");
      const shown = found.includes(seg);
      li.hidden = !shown;
      li.dataset.seg = seg.index;
      li.dataset.start = seg.start;
      const stamp = document.createElement("b");
      stamp.className = "clock";
      stamp.textContent = clock(seg.start);
      li.append(stamp, ...matches(seg.text, needle));
      li.addEventListener("click", () => jump(seg.index));
      return li;
    })
  );
  if (hits) hits.textContent = needle ? `命中 ${found.length} / ${segments.length} 段` : "";
}

function matches(text, needle) {
  if (!needle) return [document.createTextNode(text)];
  const out = [];
  const lower = text.toLowerCase();
  let at = 0;
  for (;;) {
    const spot = lower.indexOf(needle, at);
    if (spot < 0) break;
    if (spot > at) out.push(document.createTextNode(text.slice(at, spot)));
    const mark = document.createElement("mark");
    mark.textContent = text.slice(spot, spot + needle.length);
    out.push(mark);
    at = spot + needle.length;
  }
  out.push(document.createTextNode(text.slice(at)));
  return out;
}

function jump(index) {
  const seg = segments.find((item) => item.index === index);
  if (!clip || !seg) return;
  clip.currentTime = seg.start;
  clip.play();
  fold(false);
  follow(seg.start);
}

// 播放时高亮并定位正在说的那一段
function follow(at) {
  if (!lines) return;
  let active = null;
  lines.querySelectorAll("li").forEach((line) => {
    if (!line.hidden && Number(line.dataset.start) <= at + 0.4) active = line;
    line.classList.remove("on");
  });
  if (!active) return;
  active.classList.add("on");
  if (source && source.open) active.scrollIntoView({ block: "nearest" });
}

// 折叠状态跨刷新保留（工单 #3 的验收点）
const key = `nt-fold-${id}`;
if (localStorage.getItem(key) === "closed") fold(true);
function fold(closed) {
  if (!source) return;
  source.open = !closed;
  localStorage.setItem(key, closed ? "closed" : "open");
}
if (source) {
  source.addEventListener("toggle", () => {
    localStorage.setItem(key, source.open ? "open" : "closed");
  });
}

// 从页面触发真实流水线，轮询阶段进度
const panel = document.getElementById("job");
const force = document.getElementById("force");
const buttons = Array.from(document.querySelectorAll(".steps button"));

buttons.forEach((button) => {
  button.addEventListener("click", () => start(button.dataset.step));
});

async function start(step) {
  if (step !== "prepare" && !confirm("「" + step + "」会调用云端服务，花你 key 的额度。继续吗？")) return;
  let reply;
  try {
    reply = await fetch(`/run/${id}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ step: step, force: Boolean(force && force.checked) }),
    });
  } catch (error) {
    return show({ status: "failed", stage: "连不上本地服务", detail: String(error), log: [] });
  }
  const raw = await reply.text();
  let data = null;
  try {
    data = JSON.parse(raw);
  } catch (error) {
    data = null;
  }
  if (!reply.ok) {
    return show({ status: "failed", stage: "没能启动", detail: (data && data.job) || raw, log: [] });
  }
  buttons.forEach((button) => (button.disabled = true));
  show({ status: "running", stage: "排队中", detail: "", log: [] });
  poll(data.job);
}

async function poll(name) {
  for (;;) {
    const reply = await fetch(`/job/${name}`);
    if (!reply.ok) {
      // 服务重启过就查不到这个任务了，别把按钮永久按住
      buttons.forEach((button) => (button.disabled = false));
      return show({ status: "failed", stage: "任务不在了", detail: "本地服务可能重启过，再点一次。", log: [] });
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
    if (event.lengthComputable) say(`上传 ${Math.round((event.loaded / event.total) * 100)}%`);
  };
  xhr.onload = () => {
    const note = xhr.responseText || "上传失败。";
    if (xhr.status !== 200) return say(note, true);
    let data;
    try {
      data = JSON.parse(note);
    } catch (error) {
      return say("服务端回的不是 JSON，传失败了。", true);
    }
    watch(data);
  };
  xhr.onerror = () => say("上传中断了，本地服务还开着吗？", true);
  xhr.send(file);
}

async function watch(data) {
  say(`正在导入 ${data.name}，接着转码…`);
  for (;;) {
    const reply = await fetch(`/job/${data.job}`);
    const snap = reply.ok ? await reply.json().catch(() => null) : null;
    if (!snap) return;
    if (snap.status === "done") {
      say("好了，正在打开笔记页…");
      location.href = `/p/${data.project}`;
      return;
    }
    if (snap.status === "failed") return say(snap.detail || "导入或转码失败了。", true);
    say(snap.detail || "转码中…");
    await new Promise((done) => setTimeout(done, 700));
  }
}

function say(message, failed) {
  up.textContent = message;
  up.className = failed ? "failed" : "";
}

function plain(value) {
  const node = document.createElement("span");
  node.textContent = value == null ? "" : String(value);
  return node.innerHTML;
}

// 编辑笔记、大纲定位、专注模式、导出（工单 #5）
const view = document.getElementById("view");
const editor = document.getElementById("editor");
const editButton = document.getElementById("edit");
const saveButton = document.getElementById("save");
const tip = document.getElementById("tip");
const focusButton = document.getElementById("focus");

if (view) outline();
if (editButton && saveButton && editor && view) {
  editButton.addEventListener("click", () => setEditing(editor.hidden));
  saveButton.addEventListener("click", save);
}
if (focusButton) {
  if (localStorage.getItem("nt-focus") === "on") setFocus(true);
  focusButton.addEventListener("click", () => setFocus(!document.body.classList.contains("focus")));
}

function setEditing(on) {
  view.hidden = on;
  editor.hidden = !on;
  saveButton.hidden = !on;
  tip.hidden = !on;
  editButton.textContent = on ? "关闭编辑" : "编辑笔记";
  if (!on) editor.value = editor.dataset.saved || editor.value;
}

async function save() {
  saveButton.disabled = true;
  const reply = await fetch(`/save/${id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: editor.value }),
  }).catch(() => null);
  if (!reply) {
    saveButton.disabled = false;
    return show({ status: "failed", stage: "没存上", detail: "本地服务没响应。", log: [] });
  }
  const raw = await reply.text();
  if (!reply.ok) {
    saveButton.disabled = false;
    return show({ status: "failed", stage: "没存上", detail: raw.slice(0, 200), log: [] });
  }
  editor.dataset.saved = editor.value;
  location.reload();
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
  focusButton.textContent = on ? "退出专注" : "专注模式";
}

// 工作台前端：把 note.md 里的时间标记接上播放器。没有构建步骤，直接就是这段。
const id = location.pathname.split("/")[2];
const clip = document.getElementById("clip");
const source = document.getElementById("source");
const lines = document.getElementById("lines");

fetch(`/api/${id}`)
  .then((reply) => (reply.ok ? reply.json() : null))
  .then((data) => {
    if (!data) return;
    const starts = new Map();
    lines.innerHTML = data.segments
      .map((seg) => {
        starts.set(seg.index, seg.start);
        return `<li data-seg="${seg.index}" data-start="${seg.start}"><b class="clock">${clock(seg.start)}</b>${text(seg.text)}</li>`;
      })
      .join("");
    document.querySelectorAll("a.stamp").forEach((stamp) => {
      stamp.addEventListener("click", (event) => {
        event.preventDefault();
        jump(starts, Number(stamp.dataset.seg));
      });
    });
    if (clip) {
      clip.addEventListener("timeupdate", () => follow(clip.currentTime));
    }
  });

function clock(seconds) {
  const total = Math.round(seconds);
  const stamp = String(Math.floor(total / 60)).padStart(2, "0");
  return `${stamp}:${String(total % 60).padStart(2, "0")}`;
}

function text(value) {
  const node = document.createElement("span");
  node.textContent = value;
  return node.outerHTML;
}

function jump(starts, index) {
  if (!clip || !starts.has(index)) return;
  clip.currentTime = starts.get(index);
  clip.play();
  fold(false);
  follow(starts.get(index));
}

// 播放时高亮正在说的那一段
function follow(at) {
  let active = null;
  lines.querySelectorAll("li").forEach((line) => {
    if (Number(line.dataset.start) <= at + 0.4) active = line;
    line.classList.remove("on");
  });
  if (active) active.classList.add("on");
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

function plain(value) {
  const node = document.createElement("span");
  node.textContent = value == null ? "" : String(value);
  return node.innerHTML;
}

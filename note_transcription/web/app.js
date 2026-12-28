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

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
const transcriptEmpty = document.getElementById("transcript-empty");
const historyQuery = document.getElementById("history-query");
const followButton = document.getElementById("follow");
const videoBox = document.getElementById("video-box");
const playerBar = document.getElementById("player-bar");
const progressBar = document.getElementById("progress");
const timeDisplay = document.getElementById("time");
const playButton = document.getElementById("play");
const speedButton = document.getElementById("speed");
const muteButton = document.getElementById("mute");
const fullscreenButton = document.getElementById("fullscreen");
let scrubbing = false;
let following = true;
let speed = 1;
let units = []; // 原文面板成行的单位：有句级时间就用句子，否则退回片段
let bySentence = false;
let rows = {}; // "s7" / "seg3" -> 单位，笔记里的时间标记按这个找落点
// 工单 #32 CC 元素与开关状态提前声明：syncPlayerBar() 在下方顶层就会同步执行并调用字幕渲染
const ccSubtitle = document.getElementById("cc-subtitle");
const ccMenu = document.getElementById("cc-menu");
const ccButton = document.getElementById("cc-button");
const ccClose = document.getElementById("cc-close");
const ccOriginal = document.getElementById("cc-original");
const ccNoTranscript = document.getElementById("cc-no-transcript");
let originalCaptionOn = false;
// #33 双语字幕内存态：只存本页 JS 内存（刷新/关页/切项目即销毁），不落盘也不写浏览器存储
const ccBilingual = document.getElementById("cc-bilingual");
const ccTransLang = document.getElementById("cc-trans-lang");
const ccTransStatus = document.getElementById("cc-trans-status");
const ccTransRetry = document.getElementById("cc-trans-retry");
const transCaptionCache = Object.create(null);
let bilingualCaptionOn = false;
let activeTransLang = ccTransLang ? ccTransLang.value : "en";
let lastCcRenderSig = null;
let transReqSeq = 0;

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
if (query) {
  query.addEventListener("input", () => render(query.value));
  query.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") {
      const visible = visibleLineItems();
      if (visible.length) {
        event.preventDefault();
        visible[0].focus({ preventScroll: true });
        scrollLineIntoViewOnly(visible[0]);
      }
    } else if (event.key === "Escape" && query.value) {
      event.preventDefault();
      event.stopPropagation();
      query.value = "";
      render("");
    }
  });
}
if (source) {
  source.addEventListener("toggle", () => {
    if (source.open && following && clip) follow(clip.currentTime);
  });
}
if (historyQuery) historyQuery.addEventListener("input", () => filterHistory(historyQuery.value));
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    if (document.querySelector("dialog[open]")) return;
    event.preventDefault();
    openHistorySearch();
  }
});

function openHistorySearch() {
  if (!historyQuery) return;
  if (narrowSidebar.matches) {
    if (!document.body.classList.contains("sidebar-drawer-open")) openDrawer();
  } else if (document.body.classList.contains("sidebar-collapsed")) {
    localStorage.setItem("nt-sidebar", "open");
    updateSidebar();
  }
  historyQuery.focus({ preventScroll: true });
  historyQuery.select();
}
if (followButton) followButton.addEventListener("click", toggleFollow);
if (speedButton) speedButton.addEventListener("click", toggleSpeed);
if (muteButton) muteButton.addEventListener("click", toggleMute);
if (fullscreenButton) fullscreenButton.addEventListener("click", toggleFullscreen);
if (playButton) playButton.addEventListener("click", togglePlay);
if (clip && playerBar) {
  clip.addEventListener("click", togglePlay);
  for (const eventName of ["timeupdate", "loadedmetadata", "durationchange", "play", "pause", "ended", "seeked", "volumechange"]) {
    clip.addEventListener(eventName, syncPlayerBar);
  }
  clip.addEventListener("ratechange", () => {
    speed = clip.playbackRate;
    if (speedButton) {
      speedButton.textContent = `${speed}×`;
      speedButton.classList.toggle("adjusted", speed !== 1);
    }
    syncPlayerBar();
  });
  document.addEventListener("fullscreenchange", syncPlayerBar);
  if (progressBar) {
    progressBar.addEventListener("pointerdown", () => { scrubbing = true; });
    progressBar.addEventListener("mousedown", () => { scrubbing = true; });
    window.addEventListener("pointerup", () => { if (scrubbing) { scrubbing = false; syncPlayerBar(); } });
    window.addEventListener("mouseup", () => { if (scrubbing) { scrubbing = false; syncPlayerBar(); } });
    progressBar.addEventListener("input", () => {
      if (!clip) return;
      clip.currentTime = Number(progressBar.value);
      syncPlayerBar();
    });
  }
  syncPlayerBar();
}
const noteView = document.getElementById("view");
if (noteView) {
  noteView.addEventListener("click", (event) => {
    const stamp = event.target.closest("a.stamp");
    if (!stamp) return;
    event.preventDefault();
    event.stopPropagation();
    const href = stamp.getAttribute("href") || "";
    const m = href.match(/^#(s|seg)-(\d+)$/);
    const fromHref = m ? rows[(m[1] === "s" ? "s" : "seg") + m[2]] : null;
    const unit = fromHref || (stamp.dataset.sent ? rows["s" + stamp.dataset.sent] : rows["seg" + stamp.dataset.seg]);
    seek(unit);
  });
}

// 老项目没有 sentences，继续按片段成行，跳转精度回到 25 秒（工单 #7 的回退）
function shape(data) {
  const segments = (data.segments || []).map((item) => unitOf(item, "seg" + item.index));
  const sentences = (data.sentences || []).map((item) => unitOf(item, "s" + item.id));
  bySentence = sentences.length > 0;
  units = bySentence ? sentences : segments;
  rows = Object.fromEntries([...segments, ...sentences].map((unit) => [unit.key, unit]));
  syncCcAvailability();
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
    li.tabIndex = 0;
    if (bySentence && unit.seg !== previous) li.className = "head";
    previous = unit.seg;
    const stamp = document.createElement("b");
    stamp.className = "clock";
    stamp.textContent = clock(unit.start);
    const text = document.createElement("span");
    text.append(...wordNodes(unit, needle));
    li.append(stamp, text);
    li.addEventListener("click", () => seek(unit));
    li.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        if (event.target !== li) return; // 让词按钮按自己的时间跳转
        event.preventDefault();
        seek(unit);
      } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const visible = visibleLineItems();
        const at = visible.indexOf(li);
        const next = visible[Math.max(0, Math.min(visible.length - 1, at + (event.key === "ArrowDown" ? 1 : -1)))];
        if (next) {
          next.focus({ preventScroll: true });
          scrollLineIntoViewOnly(next);
        }
      } else if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        query?.focus({ preventScroll: true });
      }
    });
    return li;
  });
  lines.replaceChildren(...items);
  const found = items.filter((item) => !item.hidden).length;
  if (hits) hits.textContent = needle ? t("js.hits", {found, total: units.length, unit: t(bySentence ? "js.hits_sentence" : "js.hits_chunk")}) : "";
  if (transcriptEmpty) transcriptEmpty.hidden = !(needle && found === 0);
  if (clip) follow(clip.currentTime);
}

function visibleLineItems() {
  return lines ? Array.from(lines.querySelectorAll("li")).filter((li) => !li.hidden) : [];
}

function scrollLineIntoViewOnly(li) {
  if (!lines || !li || li.hidden) return;
  const box = lines.getBoundingClientRect();
  const rect = li.getBoundingClientRect();
  if (rect.top < box.top) lines.scrollTop += rect.top - box.top;
  else if (rect.bottom > box.bottom) lines.scrollTop += rect.bottom - box.bottom;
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
  if (!unit || !clip) return;
  if (document.body.classList.contains("focus")) setFocus(false);
  clip.currentTime = unit.start;
  syncPlayerBar();
  const playing = clip.play();
  if (playing && playing.catch) playing.catch(() => {});
  follow(unit.start);
}

function currentDuration() {
  if (clip && Number.isFinite(clip.duration) && clip.duration > 0) return clip.duration;
  const fromBar = progressBar ? Number(progressBar.max) : 0;
  return Number.isFinite(fromBar) && fromBar > 0 ? fromBar : 0;
}

function syncPlayerBar() {
  if (!clip || !playerBar) return;
  const dur = currentDuration();
  if (progressBar) {
    if (dur > 0 && Math.abs(Number(progressBar.max) - dur) > 0.01) progressBar.max = dur;
    if (!scrubbing) progressBar.value = clip.currentTime;
    progressBar.style.setProperty("--played", `${dur ? 100 * progressBar.valueAsNumber / dur : 0}%`);
    progressBar.setAttribute("aria-valuetext", `${clock(clip.currentTime)} / ${clock(dur)}`);
  }
  if (timeDisplay) timeDisplay.textContent = `${clock(clip.currentTime)} / ${clock(dur)}`;
  if (playButton) {
    const label = clip.paused ? playerBar.dataset.play : playerBar.dataset.pause;
    playButton.classList.toggle("playing", !clip.paused);
    playButton.textContent = label;
    playButton.title = label;
    playButton.setAttribute("aria-label", label);
  }
  if (muteButton) {
    const label = clip.muted ? playerBar.dataset.unmute : playerBar.dataset.mute;
    muteButton.textContent = label;
    muteButton.title = label;
    muteButton.setAttribute("aria-label", label);
    muteButton.setAttribute("aria-pressed", String(clip.muted));
  }
  if (fullscreenButton) {
    const label = document.fullscreenElement ? playerBar.dataset.exitFullscreen : playerBar.dataset.fullscreen;
    fullscreenButton.textContent = label;
    fullscreenButton.title = label;
    fullscreenButton.setAttribute("aria-label", label);
    fullscreenButton.setAttribute("aria-pressed", String(Boolean(document.fullscreenElement)));
  }
  renderOriginalSubtitle();
}

function togglePlay() {
  if (!clip) return;
  if (clip.paused) {
    const playing = clip.play();
    if (playing && playing.catch) playing.catch(() => {});
  } else {
    clip.pause();
  }
}

function toggleSpeed() {
  if (!clip) return;
  const speeds = [1, 1.25, 1.5, 2, 0.75];
  const current = speeds.includes(clip.playbackRate) ? clip.playbackRate : 1;
  speed = speeds[(speeds.indexOf(current) + 1) % speeds.length];
  clip.playbackRate = speed;
  if (speedButton) speedButton.textContent = `${speed}×`;
}

function toggleMute() {
  if (!clip) return;
  clip.muted = !clip.muted;
}

function toggleFullscreen() {
  if (!clip) return;
  if (document.fullscreenElement) {
    const leaving = document.exitFullscreen();
    if (leaving && leaving.catch) leaving.catch(() => {});
    return;
  }
  const target = videoBox || clip;
  if (target.requestFullscreen) {
    const entering = target.requestFullscreen();
    if (entering && entering.catch) entering.catch(() => {});
  }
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
  // 键盘浏览原文时，避免播放跟随把焦点滚出视野。
  if (following && source && source.open && !lines.querySelector(":focus-visible")) scrollLineIntoViewOnly(active);
  return active;
}

function toggleFollow() {
  following = !following;
  followButton.setAttribute("aria-pressed", String(following));
  followButton.textContent = t(following ? "js.follow_on" : "js.follow_off");
  if (following && clip) follow(clip.currentTime);
}

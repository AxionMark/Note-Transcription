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
    if (speedButton) speedButton.textContent = `${speed}×`;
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
    li.append(stamp, ...wordNodes(unit, needle));
    li.addEventListener("click", () => seek(unit));
    li.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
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
    progressBar.setAttribute("aria-valuetext", `${clock(clip.currentTime)} / ${clock(dur)}`);
  }
  if (timeDisplay) timeDisplay.textContent = `${clock(clip.currentTime)} / ${clock(dur)}`;
  if (playButton) {
    const label = clip.paused ? playerBar.dataset.play : playerBar.dataset.pause;
    playButton.textContent = label;
    playButton.setAttribute("aria-label", label);
  }
  if (muteButton) {
    const label = clip.muted ? playerBar.dataset.unmute : playerBar.dataset.mute;
    muteButton.textContent = label;
    muteButton.setAttribute("aria-label", label);
    muteButton.setAttribute("aria-pressed", String(clip.muted));
  }
  if (fullscreenButton) {
    const label = document.fullscreenElement ? playerBar.dataset.exitFullscreen : playerBar.dataset.fullscreen;
    fullscreenButton.textContent = label;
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
  if (following && source && source.open) scrollLineIntoViewOnly(active);
  return active;
}

function toggleFollow() {
  following = !following;
  followButton.setAttribute("aria-pressed", String(following));
  followButton.textContent = t(following ? "js.follow_on" : "js.follow_off");
  if (following && clip) follow(clip.currentTime);
}

// 从页面触发真实流水线：引导状态按本地产物计算，云步骤先预估确认，再轮询进度（工单 #16 / #20）
const panel = document.getElementById("job");
const force = document.getElementById("force");
const stepsBox = document.querySelector(".steps");
const processTools = document.getElementById("process-tools");
const compactStatus = document.getElementById("job-compact");
const spendDialog = document.getElementById("spend-dialog");
const spendLines = document.getElementById("spend-lines");
const spendWarning = document.getElementById("spend-warning");
const spendOk = document.getElementById("spend-ok");
const spendCancel = document.getElementById("spend-cancel");
const POLL_RECONNECT_MAX = 3;
let previewing = false;
let submitting = false;
let jobRunning = false;

function stepButtons() {
  return stepsBox ? Array.from(stepsBox.querySelectorAll("button[data-step]")) : [];
}

function syncButtons(running) {
  stepButtons().forEach((button) => {
    button.disabled = Boolean(running || button.dataset.blocked === "1");
  });
}

function stepLabel(step) {
  const btn = stepButtons().find((b) => b.dataset.step === step);
  return btn ? btn.textContent : step;
}

if (stepsBox) {
  stepsBox.addEventListener("click", (event) => {
    const btn = event.target.closest("button[data-step]");
    if (!btn || btn.disabled) return;
    start(btn.dataset.step);
  });
}

if (panel) {
  panel.addEventListener("click", (event) => {
    const retry = event.target.closest(".retry-step");
    if (retry && panel.contains(retry) && !retry.disabled) start(retry.dataset.retryStep, retry.dataset.retryForce === "1");
  });
}

if (spendOk && spendDialog && spendCancel) {
  spendOk.addEventListener("click", () => {
    spendDialog.returnValue = "ok";
    spendDialog.close();
  });
  spendCancel.addEventListener("click", () => {
    spendDialog.returnValue = "cancel";
    spendDialog.close();
  });
}

if (panel && panel.dataset.jobStatus === "running" && panel.dataset.jobId) {
  jobRunning = true;
  syncButtons(true);
  poll(
    panel.dataset.jobId,
    ["prepare", "transcribe", "note"].includes(panel.dataset.jobStep) ? panel.dataset.jobStep : "",
    panel.dataset.jobForce === "1",
  );
}

async function start(step, redoOverride) {
  if (previewing || submitting || jobRunning) return;
  const redo = typeof redoOverride === "boolean" ? redoOverride : Boolean(force && force.checked);
  if (step === "prepare") return runJob(step, redo);

  const prevCompact = compactStatus ? compactStatus.textContent : "";
  previewing = true;
  if (compactStatus) compactStatus.textContent = t("js.plan_loading");
  let reply = null;
  try {
    reply = await fetch(`/plan/${id}?step=${encodeURIComponent(step)}&force=${redo ? 1 : 0}`);
  } catch (error) {
    reply = null;
  }
  previewing = false;
  if (!reply || !reply.ok) {
    const detail = reply ? (await reply.text()).slice(0, 300) : t("js.no_response");
    show({ status: "failed", stage: reply ? t("js.not_started") : t("js.plan_failed"), detail, log: [], step, force: redo });
    return;
  }
  const plan = await reply.json().catch(() => null);
  if (!plan) {
    show({ status: "failed", stage: t("js.plan_failed"), detail: t("js.not_json"), log: [], step, force: redo });
    return;
  }

  if (compactStatus) compactStatus.textContent = prevCompact;
  const infoOnly = step === "note" && plan.note_exists && !redo;
  const ok = await confirmSpend(planSummaryLines(plan), infoOnly);
  if (!ok) {
    if (compactStatus) compactStatus.textContent = prevCompact;
    return;
  }
  runJob(step, redo);
}

function planSummaryLines(plan) {
  const lines = [
    t(plan.force ? "js.mode_force" : "js.mode_reuse"),
    t("js.plan_service", { label: plan.label, model: plan.model }),
    t("js.plan_url", { url: plan.url }),
  ];
  if (plan.step === "transcribe") {
    lines.push(
      t(plan.force ? "js.plan_audio_force" : "js.plan_audio_reuse", {
        fmt: plan.fmt, total: plan.total, cached: plan.cached, upload: plan.upload, size: plan.size,
      })
    );
  } else {
    lines.push(
      t(plan.level === "sentence" ? "js.plan_note_sentence" : "js.plan_note_chunk", {
        count: plan.count, chars: plan.chars,
      })
    );
    if (!plan.note_exists) lines.push(t("js.plan_note_new"));
    else if (!plan.force) lines.push(t("js.plan_note_keep"));
    else lines.push(t("js.plan_note_overwrite", { backup: plan.backup }));
  }
  return lines;
}

function confirmSpend(lines, infoOnly) {
  if (!spendDialog || !spendLines) return Promise.resolve(false);
  const items = lines.map((text) => {
    const li = document.createElement("li");
    li.textContent = text;
    return li;
  });
  spendLines.replaceChildren(...items);
  spendOk.hidden = Boolean(infoOnly);
  spendWarning.hidden = Boolean(infoOnly);
  spendCancel.textContent = t(infoOnly ? "js.spend_close" : "js.spend_cancel");
  spendDialog.returnValue = "";
  spendDialog.showModal();
  return new Promise((resolve) => {
    spendDialog.addEventListener("close", () => resolve(spendDialog.returnValue === "ok"), { once: true });
  });
}

async function runJob(step, redo) {
  if (jobRunning) return;
  submitting = true;
  jobRunning = true;
  syncButtons(true);
  let reply;
  try {
    reply = await fetch(`/run/${id}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ step: step, force: redo }),
    });
  } catch (error) {
    reply = null;
  }
  submitting = false;
  if (!reply) {
    jobRunning = false;
    syncButtons(false);
    return show({ status: "failed", stage: t("js.no_server"), detail: t("js.no_response"), log: [], step, force: redo });
  }
  const raw = await reply.text();
  let data = null;
  try {
    data = JSON.parse(raw);
  } catch (error) {
    data = null;
  }
  if (!reply.ok || !data || !data.job) {
    jobRunning = false;
    syncButtons(false);
    return show({
      status: "failed",
      stage: t("js.not_started"),
      detail: (data && data.job) || raw,
      log: [],
      step,
      force: redo,
    });
  }
  show({ status: "running", stage: t("js.queued"), detail: "", log: [], current_step: step });
  poll(data.job, step, redo);
}

async function poll(name, stepHint, forceHint) {
  jobRunning = true;
  let failures = 0;
  for (;;) {
    let reply = null;
    try {
      reply = await fetch(`/job/${name}`);
    } catch (error) {
      reply = null;
    }
    if (!reply || !reply.ok) {
      if (reply && reply.status === 404) {
        jobRunning = false;
        syncButtons(false);
        return show({
          status: "failed",
          stage: t("js.job_gone"),
          detail: t("js.job_gone_detail"),
          log: [],
          step: stepHint,
          force: forceHint,
        });
      }
      failures += 1;
      if (failures >= POLL_RECONNECT_MAX) {
        jobRunning = false;
        syncButtons(false);
        return show({
          status: "failed",
          stage: t("js.poll_lost"),
          detail: t("js.poll_lost_detail"),
          log: [],
          step: stepHint,
          force: forceHint,
        });
      }
      if (compactStatus) compactStatus.textContent = t("js.poll_retrying", { n: failures, max: POLL_RECONNECT_MAX });
      await new Promise((done) => setTimeout(done, 700));
      continue;
    }
    const snap = await reply.json().catch(() => null);
    if (!snap) {
      failures += 1;
      if (failures >= POLL_RECONNECT_MAX) {
        jobRunning = false;
        syncButtons(false);
        return show({
          status: "failed",
          stage: t("js.poll_lost"),
          detail: t("js.poll_lost_detail"),
          log: [],
          step: stepHint,
          force: forceHint,
        });
      }
      await new Promise((done) => setTimeout(done, 700));
      continue;
    }
    failures = 0;
    show(snap);
    if (snap.status !== "running") {
      jobRunning = false;
      if (snap.status === "done") await refreshAfterJob();
      syncButtons(false);
      return;
    }
    await new Promise((done) => setTimeout(done, 700));
  }
}

// 完成后只换笔记区与导出按钮：不碰 <video> 和未保存草稿，也不把展开的面板收回去。
// 若原本没有笔记工具栏或播放器（DOM 结构变了），带着当前进度/草稿重载一次补齐控件。
async function refreshAfterJob() {
  const reloadWithState = () => {
    try {
      const state = { lang: window.NT.lang, time: clip?.currentTime };
      if (richEditor && !richEditor.hidden) state.draft = richEditor.innerHTML;
      else if (editor && !editor.hidden) state.draft = editor.value;
      sessionStorage.setItem("nt-language-switch:" + id, JSON.stringify(state));
    } catch {
      // sessionStorage 不可用时照常重载，只是不恢复编辑草稿
    }
    location.reload();
  };
  if (!clip) {
    location.reload();
    return;
  }
  const reply = await fetch(`/p/${id}`).catch(() => null);
  if (!reply || !reply.ok) return;
  const nextDoc = new DOMParser().parseFromString(await reply.text(), "text/html");
  if (!document.getElementById("edit") && nextDoc.getElementById("edit")) {
    reloadWithState();
    return;
  }
  const entry = document.querySelector(".tools-entry");
  const nextEntry = nextDoc.querySelector(".tools-entry");
  if (entry && nextEntry) entry.textContent = nextEntry.textContent;
  if (!document.querySelector("header .header-export")) {
    const nextExport = nextDoc.querySelector("header .header-export");
    if (nextExport) document.querySelector("header .lang")?.before(nextExport.cloneNode(true));
  }
  const nextHint = nextDoc.getElementById("next-step-hint");
  const curHint = document.getElementById("next-step-hint");
  if (nextHint && curHint) curHint.textContent = nextHint.textContent;
  const nextGuide = nextDoc.getElementById("step-guide");
  const curGuide = document.getElementById("step-guide");
  if (nextGuide && curGuide) curGuide.innerHTML = nextGuide.innerHTML;
  nextDoc.querySelectorAll('.steps button[data-step]').forEach((nextBtn) => {
    const curBtn = stepsBox && stepsBox.querySelector(`button[data-step="${nextBtn.dataset.step}"]`);
    if (curBtn) {
      curBtn.dataset.blocked = nextBtn.dataset.blocked || "";
      curBtn.disabled = nextBtn.disabled;
    }
  });

  // 原文列表同步刷新：首次转写完成后不用手动刷新就能展开/搜索原文（保留原搜索词与展开状态）
  const apiReply = await fetch(`/api/${id}`).catch(() => null);
  if (apiReply && apiReply.ok) {
    const apiData = await apiReply.json().catch(() => null);
    if (apiData) {
      shape(apiData);
      render(query ? query.value : "");
    }
  }
  const nextPrecision = nextDoc.querySelector("#source .hint");
  const curPrecision = document.querySelector("#source .hint");
  if (nextPrecision && curPrecision) curPrecision.textContent = nextPrecision.textContent;

  const editing = isEditing();
  const nextView = nextDoc.getElementById("view");
  if (editing || !view || !nextView) {
    if (editing && panel) {
      const note = document.createElement("p");
      note.className = "hint";
      note.textContent = t("js.note_updated_on_disk");
      panel.append(note);
    }
    return;
  }
  view.innerHTML = nextView.innerHTML;
  decorateNoteView();
  savedViewHtml = view.innerHTML;
  const nextText = nextDoc.getElementById("editor");
  if (editor && nextText) {
    editor.value = nextText.textContent || "";
    editor.dataset.saved = editor.value;
    savedMarkdown = editor.value;
  }
  const nextRich = nextDoc.getElementById("editor-rich");
  if (richEditor && nextRich) richEditor.innerHTML = nextRich.innerHTML;
  if (noteOutlineOpen()) renderOutlineItems();
}

function show(snap) {
  if (!panel) return;
  panel.hidden = false;
  panel.className = snap.status;
  panel.dataset.jobStatus = snap.status || "";
  if (snap.job) panel.dataset.jobId = snap.job;
  const b = document.createElement("b");
  const runningStep = ["prepare", "transcribe", "note"].includes(snap.current_step) ? snap.current_step : "";
  b.textContent = snap.status === "running" && runningStep
    ? `${stepLabel(runningStep)} · ${snap.stage || ""}`
    : (snap.stage || "");
  const span = document.createElement("span");
  span.textContent = snap.detail || "";
  const ul = document.createElement("ul");
  ul.append(...(snap.log || []).map((line) => {
    const li = document.createElement("li");
    li.textContent = line;
    return li;
  }));
  if (snap.status === "failed" && ["prepare", "transcribe", "note"].includes(snap.step)) {
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "retry-step";
    retry.dataset.retryStep = snap.step;
    retry.dataset.retryForce = snap.force ? "1" : "0";
    retry.textContent = t("js.retry_step");
    b.append(" ", retry);
  }
  panel.replaceChildren(b, span, ul);
  if (compactStatus) {
    compactStatus.textContent = snap.detail && snap.detail !== snap.stage
      ? `${snap.stage} · ${snap.detail}`
      : (snap.stage || "");
  }
}

function showNoteError(message) {
  const box = document.getElementById("note-error");
  if (!box) return;
  box.hidden = false;
  box.textContent = message;
}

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

if (importer && importOpen) {
  importOpen.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    importReturnFocus = importOpen;
    importSession += 1;
    importBusy = false;
    activeUpload = null;
    lastFile = null;
    pick.value = "";
    resetImportUi();
    if (clip) clip.pause();
    importer.showModal();
    drop?.focus({ preventScroll: true });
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

function failImport(message, failedStage) {
  importBusy = false;
  if (importProgress) importProgress.hidden = false;
  if (importMeter) importMeter.hidden = true;
  if (importRecovery) importRecovery.hidden = false;
  importStages?.querySelectorAll("li").forEach((li) => {
    li.classList.remove("on");
    if (li.dataset.stage === failedStage) li.classList.add("failed");
  });
  say(message, true);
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
      if (show) groupVisible += 1;
    });
    group.hidden = groupVisible === 0;
    visible += groupVisible;
  });
  const empty = document.getElementById("history-empty");
  const hasAny = sidebarHistory.querySelectorAll(".history-item").length > 0;
  if (empty && hasAny) empty.hidden = visible > 0;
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
  restoreLanguageSwitch(switchStateKey);
  languageLink.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const targetHref = languageLink.href;
    const state = {lang: languageLink.pathname.split("/").pop(), time: clip?.currentTime};
    void (async () => {
      // #30：切语言先把草稿自动落盘；万一失败仍把草稿 HTML 放 sessionStorage 兜底恢复
      if (editingNote || hasUnsavedChanges() || saveCyclePromise) await runSaveCycle(true);
      if (hasUnsavedChanges() && view) state.draft = view.innerHTML;
      else if (!editingNote && view?.hidden && editor) state.draft = editor.value;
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
  if (typeof state.draft === "string" && view) {
    const cleanHtml = view.innerHTML;
    view.replaceChildren(safeEditorDraft(state.draft));
    setEditing(true);
    lastSavedMarkdown = editor ? editor.value : lastSavedMarkdown;
    savedMarkdown = lastSavedMarkdown;
    draftBaseline = cleanHtml; // 恢复的是未落盘兜底草稿：保持脏状态以便自动重存与离开提示
    setTimeout(() => scheduleAutosave(), 50);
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

function isEditing() {
  return editingNote || Boolean((editor && !editor.hidden) || (richEditor && !richEditor.hidden));
}

function setEditing(on) {
  const enabled = Boolean(on);
  if (!view) return;
  if (enabled && editingNote) return;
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
  saveButton.hidden = !enabled;
  tip.hidden = !enabled;
  if (!enabled) hideFormatBar();
  else updateFormatBar();
  if (!enabled && saveStatus) saveStatus.hidden = true;
  if (!enabled && saveRetryButton) saveRetryButton.hidden = true;
  editButton.textContent = t(enabled ? "js.edit_close" : "js.edit_open");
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
  saveStatus.hidden = !editingNote && state !== "error";
  if (state === "clean") saveStatus.textContent = t("js.save_done");
  else if (state === "dirty") saveStatus.textContent = t("js.autosave_unsaved");
  else if (state === "saving") saveStatus.textContent = t("js.autosave_saving");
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
    body: JSON.stringify({ text, rev: ++saveSeq }),
  }).catch(() => null);
  if (!reply) return { ok: false, error: `${t("js.not_saved")}：${t("js.no_response")}` };
  const raw = await reply.text();
  if (!reply.ok) return { ok: false, error: `${t("js.not_saved")}：${raw.slice(0, 200)}` };
  try {
    const data = JSON.parse(raw);
    return { ok: true, skipped: data.skipped === "stale" };
  } catch {
    return { ok: true, skipped: false };
  }
}

function runSaveCycle(manual = false) {
  if (autoSaveTimer) { clearTimeout(autoSaveTimer); autoSaveTimer = null; }
  if (saveCyclePromise) return saveCyclePromise; // 加入正在跑的链：它的循环会一直写到最新稿
  saveCyclePromise = (async () => {
    let lastError = "";
    while (true) {
      const target = currentEditorMarkdown();
      if (target === lastSavedMarkdown) break; // 内容没变去重：不重复 POST，也不为无改动生成备份
      setAutosaveUi("saving");
      const result = await sendDraftOnce(target);
      if (!result.ok) { lastError = result.error; break; }
      if (!result.skipped) lastSavedMarkdown = target;
      savedMarkdown = target;
      if (editor) { editor.value = target; editor.dataset.saved = target; }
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
  if (!editingNote || !id) return;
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
      blocks.push(`${"#".repeat(Number(tag[1]))} ${inlineOf(el).replace(/\n/g, " ")}`);
    } else if (tag === "ul" || tag === "ol") {
      const items = [...el.children]
        .filter((x) => x.tagName.toLowerCase() === "li")
        .map((li) => `- ${inlineOf(li).replace(/\n/g, "\n  ")}`);
      if (items.length) blocks.push(items.join("\n"));
    } else if (tag === "li") {
      blocks.push(`- ${inlineOf(el)}`);
    } else {
      const text = inlineOf(el);
      if (text) blocks.push(text);
    }
  }
  return blocks.join("\n\n").trim() + "\n";
}

function currentNoteMarkdown() {
  if (editingNote && view) return hasUnsavedChanges() ? htmlToMarkdown(view) : editor.value;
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
      // 按打开时记录的第 at 个标题序号定位（重名标题各归各），只滚 #view 内部容器
      const current = outlineHeadings()[at];
      if (!current) return;
      setOutlineMode(false);
      const delta = current.getBoundingClientRect().top - view.getBoundingClientRect().top;
      view.scrollTop = view.scrollTop + delta - 8;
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
  if (ccNoTranscript) ccNoTranscript.hidden = has;
  if (!has && originalCaptionOn) {
    originalCaptionOn = false;
    ccOriginal.checked = false;
    ccButton?.classList.remove("cc-on");
  }
  renderOriginalSubtitle();
}

function captionTick() {
  if (!originalCaptionOn || !clip) return;
  renderOriginalSubtitle();
  requestAnimationFrame(captionTick); // 开关开着就持续跟帧，保证句间空白与结束边界不残留上一句
}

function setOriginalCaption(on) {
  originalCaptionOn = Boolean(on) && units.length > 0;
  if (ccOriginal) ccOriginal.checked = originalCaptionOn;
  ccButton?.classList.toggle("cc-on", originalCaptionOn);
  renderOriginalSubtitle();
  if (originalCaptionOn) requestAnimationFrame(captionTick);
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

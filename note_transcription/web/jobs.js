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
  const nextChangeBtn = nextDoc.querySelector(".change-video");
  const curChangeBtn = document.querySelector(".change-video");
  if (nextChangeBtn && curChangeBtn) curChangeBtn.hidden = nextChangeBtn.hidden;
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

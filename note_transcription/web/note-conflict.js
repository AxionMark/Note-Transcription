// 保存冲突保护（工单 #35 / #36）：拒绝旧基线覆盖新稿后，保留本窗口草稿并给出复制/下载/重载入口。
const conflictBar = document.getElementById("conflict-bar");

function enterSaveConflict(message) {
  saveConflict = true;
  noteSaveErrorShown = true;
  if (autoSaveTimer) { clearTimeout(autoSaveTimer); autoSaveTimer = null; }
  setAutosaveUi("conflict");
  showNoteError(message || t("js.save_conflict_status"));
  if (conflictBar) conflictBar.hidden = false;
}

const conflictReloadDialog = document.getElementById("conflict-reload-dialog");

document.getElementById("conflict-copy")?.addEventListener("click", () => void copyNote());
document.getElementById("conflict-download")?.addEventListener("click", () => {
  const link = document.querySelector("a.tools-export") || document.querySelector("a.header-export");
  if (link) downloadNote(link);
});
document.getElementById("conflict-reload")?.addEventListener("click", () => {
  if (conflictReloadDialog) conflictReloadDialog.showModal();
});
document.getElementById("conflict-reload-cancel")?.addEventListener("click", () => {
  conflictReloadDialog?.close();
  view?.focus({ preventScroll: true });
});
document.getElementById("conflict-reload-confirm")?.addEventListener("click", () => {
  void (async () => {
    const reply = await fetch(`/p/${id}`, { cache: "no-store" }).catch(() => null);
    if (!reply || !reply.ok || !view) { showNoteError(t("js.no_response")); return; }
    const nextDoc = new DOMParser().parseFromString(await reply.text(), "text/html");
    const nextView = nextDoc.getElementById("view");
    const nextEditor = nextDoc.getElementById("editor");
    if (!nextView || !nextEditor) { showNoteError(t("js.no_response")); return; }
    conflictReloadDialog?.close();
    view.innerHTML = nextView.innerHTML;
    view.hidden = false;
    view.contentEditable = "true";
    editingNote = true;
    decorateNoteView();
    savedViewHtml = nextView.innerHTML;
    lastSavedMarkdown = nextEditor.textContent || "";
    savedMarkdown = lastSavedMarkdown;
    draftBaseline = view.innerHTML;
    lastSavedVersion = nextDoc.querySelector(".note")?.dataset.noteVersion || "";
    if (editor) { editor.value = lastSavedMarkdown; editor.dataset.saved = lastSavedMarkdown; editor.hidden = true; }
    saveConflict = false;
    noteSaveErrorShown = false;
    if (conflictBar) conflictBar.hidden = true;
    const errorBox = document.getElementById("note-error");
    if (errorBox) { errorBox.hidden = true; errorBox.textContent = ""; }
    setAutosaveUi("clean");
    if (noteOutlineOpen()) renderOutlineItems();
    view.focus({ preventScroll: true });
  })();
});

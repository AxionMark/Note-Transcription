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

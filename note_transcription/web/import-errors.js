// 导入失败的可读说明层（工单 #45）：先用界面语言讲清原因与下一步，原始诊断折叠在 details 里供排查。
function renderUnreadableImportError(container, fileName, rawDetail) {
  container.replaceChildren();
  const lead = document.createElement("p");
  lead.className = "import-error-lead";
  lead.textContent = t("js.import_unreadable_lead", { name: fileName });
  const hint = document.createElement("p");
  hint.className = "import-error-hint";
  hint.textContent = t("js.import_unreadable_hint");
  const details = document.createElement("details");
  details.className = "import-error-details";
  const summary = document.createElement("summary");
  summary.textContent = t("js.import_error_details");
  const pre = document.createElement("pre");
  pre.textContent = rawDetail;
  details.append(summary, pre);
  container.append(lead, hint, details);
  container.hidden = false;
  container.className = "failed";
  container.setAttribute("role", "alert");
}

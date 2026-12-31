// 首页中央列表与侧栏共用同一个搜索词（工单 #46）：按笔记标题或原文件名匹配，详情页不碰正文。
function highlightTitle(item, needle) {
  const title = item.querySelector("b");
  title.replaceChildren(...matches(title.textContent, needle));
}

function filterIndexList(term) {
  const indexList = document.getElementById("index-list");
  if (!indexList) return;
  const needle = (term || "").trim().toLowerCase();
  let visible = 0;
  indexList.querySelectorAll("li").forEach((item) => {
    const show = !needle || (item.dataset.keywords || item.textContent.toLowerCase()).includes(needle);
    item.hidden = !show;
    if (show) {
      highlightTitle(item, needle);
      visible += 1;
    }
  });
  const empty = document.getElementById("index-no-match");
  if (empty) empty.hidden = !(needle && visible === 0);
}

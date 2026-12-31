// 空库首页内联导入入口（工单 #44）：与空库指引对应的真实拖放框和「选择文件」按钮，桌面与窄屏都可用。
const indexDrop = document.getElementById("index-drop");

if (indexDrop) {
  const openPickerFromInline = () => {
    openImporter(indexDrop);
    pick?.click();
  };
  indexDrop.querySelector("[data-inline-choose]")?.addEventListener("click", (event) => {
    event.stopPropagation();
    openPickerFromInline();
  });
  indexDrop.addEventListener("click", (event) => {
    if (event.target.closest("[data-inline-choose]")) return;
    openPickerFromInline();
  });
  indexDrop.addEventListener("keydown", (event) => {
    if (event.target !== indexDrop) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openPickerFromInline();
    }
  });
  indexDrop.addEventListener("dragover", (event) => {
    event.preventDefault();
    indexDrop.classList.add("over");
  });
  indexDrop.addEventListener("dragleave", () => indexDrop.classList.remove("over"));
  indexDrop.addEventListener("drop", (event) => {
    event.preventDefault();
    indexDrop.classList.remove("over");
    const file = event.dataTransfer && event.dataTransfer.files[0];
    if (file) {
      openImporter(indexDrop);
      send(file);
    }
  });
}

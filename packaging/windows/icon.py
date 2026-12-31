"""用本机浏览器将工作台标志渲染为 Windows 多尺寸 ICO。"""

import base64
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from note_transcription.brand import APP_ICON

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def render():
    paths = (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")
    roots = ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
    browsers = (Path(os.environ[k]) / path for k in roots if k in os.environ for path in paths)
    browser = next((p for p in browsers if p.is_file()), None)
    if not browser:
        raise RuntimeError("构建图标需要安装 Edge 或 Chrome")

    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "icon.html"
        svg = base64.b64encode(APP_ICON.encode()).decode()
        page.write_text(f'<img src="data:image/svg+xml;base64,{svg}">' + """
<script>
window.onload = () => {
  const source = document.createElement("canvas");
  source.width = source.height = 1024;
  source.getContext("2d").drawImage(document.images[0], 0, 0, 1024, 1024);
  const canvas = document.createElement("canvas");
  for (const size of SIZES) {
    canvas.width = canvas.height = size;
    const ctx = canvas.getContext("2d");
    ctx.imageSmoothingQuality = "medium";
    ctx.drawImage(source, 0, 0, size, size);
    document.body.append(canvas.toDataURL(), " ");
  }
};
</script>""".replace("SIZES", str(list(SIZES))), encoding="utf-8")
        output = subprocess.check_output([
            str(browser), "--headless", "--no-first-run", "--disable-background-networking", "--disable-gpu",
            "--disable-sync", f"--user-data-dir={tmp}/profile", "--dump-dom", page.as_uri(),
        ], timeout=45, creationflags=subprocess.CREATE_NO_WINDOW)
    return [base64.b64decode(p) for p in re.findall(rb"data:image/png;base64,([\w+/=]+)", output)]


def write_icon(frames, target):
    directory = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    offset = 6 + 16 * len(SIZES)
    for size, png in zip(SIZES, frames, strict=True):
        if not png.startswith(b"\x89PNG\r\n\x1a\n") or struct.unpack_from(">II", png, 16) != (size, size):
            raise ValueError(f"图标渲染失败，预期 {size}×{size}")
        # ICO 目录用 0 表示 256 像素。
        directory.extend(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset))
        offset += len(png)
    target.write_bytes(directory + b"".join(frames))


if __name__ == "__main__":
    write_icon(render(), ROOT / "build" / "app.ico")

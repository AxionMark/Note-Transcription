import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

demo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(demo.parent))
from note_transcription import workbench
from note_transcription.probe import probe
from note_transcription.storage import build_record, open_project

source = demo / "assets" / "帆船摄影 · 运动构图.mp4"
info = probe(source)
assert info.duration_seconds == 12
with tempfile.TemporaryDirectory() as td:
    old = Path.cwd()
    os.chdir(td)
    for k in list(os.environ):
        if k.startswith("NT_") or k.endswith("_API_KEY"):
            del os.environ[k]
    os.environ["NT_DATA_DIR"] = td
    base = Path(td)
    project = open_project(source, base)
    project.root.mkdir(parents=True)
    record = build_record(source, info, source.stat(), project.root)
    record["artifacts"]["playback"] = {"file":"playback.mp4"}
    project.write_source(record)
    shutil.copy2(source, project.root / "playback.mp4")
    project.write_json("transcript.json", {
        "schema_version": 1,
        "segments": [
            {"index": 1, "start": 0.0, "end": 3.5, "duration":3.5,"text": "观察帆船行驶的方向。"},
            {"index": 2, "start": 3.5, "end": 8.5, "duration":5,"text": "打开九宫格，把帆船放在左侧的三分线上。"},
            {"index": 3, "start": 8.5, "end": 12.0, "duration":3.5,"text": "给向右行驶的船留出前进空间。"},
        ],
    })
    project.write_text("note.md", """# 给帆船留出前进的空间

船向右走，画面的右侧就多留一点海面。

## 用三分法确定船的位置

- **观察方向**。看船头朝哪边，找到视线的落点。 [00:00](#seg-1)
- **打开九宫格**。让桅杆靠近左侧的三分线。 [00:03](#seg-2)

## 让视线跟着船走

把落日留在右上方，用水面的倒影平衡左侧的船帆。 [00:08](#seg-3)
""")
    with workbench.serve(base, 0) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/p/{project.root.name}"
            subprocess.run(["node", str(demo/"scripts"/"capture.cjs"), url, *sys.argv[1:]],check=True,timeout=140)
        finally:
            server.shutdown()
            os.chdir(old)

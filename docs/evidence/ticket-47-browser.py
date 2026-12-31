import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path.cwd()))
from note_transcription import workbench
from note_transcription.storage import open_project, project_id
from tests.http_support import start_server, stop_server

ROOT = Path.cwd()
EVIDENCE = ROOT / "docs" / "evidence"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
DATA = Path(tempfile.mkdtemp(prefix="nt47-data-"))
CWD = Path(tempfile.mkdtemp(prefix="nt47-cwd-"))

clean_env = {k: v for k, v in os.environ.items() if not k.startswith(("NT_ASR", "NT_LLM")) and k != "SILICONFLOW_API_KEY"}
clean_env["NT_DATA_DIR"] = str(DATA)
env_patch = mock.patch.dict(os.environ, clean_env, clear=True)
env_patch.start()
cwd_patch = mock.patch("note_transcription.config.Path.cwd", return_value=CWD)
cwd_patch.start()

src = DATA / "高亮AB对照.mp4"
src.write_bytes(b"marker")
pid = project_id(src.resolve())
prj = open_project(src, DATA)
prj.root.mkdir(parents=True, exist_ok=True)
prj.write_source({
    "schema_version": 1, "id": pid, "created_at": "2026-12-31T10:00:00+08:00",
    "source": {"path": str(src.resolve()), "file_name": "高亮AB对照.mp4"},
    "media": {"duration_seconds": 90.0}, "artifacts": {"transcript": True},
})
prj.write_json("transcript.json", {
    "segments": [
        {"index": 0, "start": 2.0, "end": 12.0, "text": "量子计算基础概念介绍。",
         "sentences": [
             {"id": 1, "seg": 0, "start": 2.0, "end": 7.0, "text": "量子计算利用量子叠加态处理信息。"},
             {"id": 2, "seg": 0, "start": 7.0, "end": 12.0, "text": "与经典计算相比并行度大幅提升。"},
         ]},
        {"index": 1, "start": 12.0, "end": 25.0, "text": "量子比特与纠缠态详解。",
         "sentences": [
             {"id": 3, "seg": 1, "start": 12.0, "end": 18.5, "text": "量子比特可以同时处于零态和一态。"},
             {"id": 4, "seg": 1, "start": 18.5, "end": 25.0, "text": "纠缠态让两个量子比特强相关。"},
         ]},
        {"index": 2, "start": 25.0, "end": 40.0, "text": "量子算法与应用前景展望。",
         "sentences": [
             {"id": 5, "seg": 2, "start": 25.0, "end": 33.0, "text": "Shor 算法能在多项式时间内分解大整数。"},
             {"id": 6, "seg": 2, "start": 33.0, "end": 40.0, "text": "量子计算预计将加速密码学与材料模拟。"},
         ]},
    ]
})
prj.write_text("note.md", (
    "# 高亮 A/B 对照笔记\n\n"
    "关键句跳转：[00:12](#s-3)（句级），片段入口：[00:02](#seg-0)（段级），尾段：[00:33](#s-6)。\n"
))
# 拷贝真实可播放的 mp4，确保 <video id="clip"> 渲染并可设置 currentTime
playback_src = EVIDENCE / "ticket-15-data" / "videos" / "10a7797c67db" / "playback.mp4"
shutil.copy(playback_src, prj.root / "playback.mp4")

server, thread = start_server(workbench.make_handler(DATA))
base = f"http://127.0.0.1:{server.server_address[1]}"
cfg = {
    "appBase": base,
    "pid": pid,
    "evidenceDir": str(EVIDENCE),
    "out": str(EVIDENCE / "ticket-47-node.json"),
}
cfg_path = CWD / "cfg.json"
cfg_path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
profile = tempfile.mkdtemp(prefix="nt47-profile-")
proc = None
try:
    proc = subprocess.Popen(
        [CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
         f"--user-data-dir={profile}", "--window-size=1280,900",
         "--remote-debugging-port=0", "about:blank"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    active = Path(profile) / "DevToolsActivePort"
    port = None
    deadline = time.time() + 20
    while time.time() < deadline:
        if active.is_file():
            ls = active.read_text(encoding="utf-8", errors="ignore").splitlines()
            if ls and ls[0]:
                port = ls[0]
                break
        time.sleep(0.2)
    r = subprocess.run(
        ["node", str(EVIDENCE / "ticket-47-cdp.mjs"), str(cfg_path), f"http://127.0.0.1:{port}"],
        capture_output=True, text=True, encoding="utf-8", timeout=240,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    print(r.stdout)
    if r.stderr:
        print("STDERR:", r.stderr[-1500:])
    node_res = json.loads(Path(cfg["out"]).read_text(encoding="utf-8"))
    raise SystemExit(0 if node_res["ok"] else 1)
finally:
    if proc is not None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
    stop_server(server, thread)
    shutil.rmtree(profile, ignore_errors=True)
    cwd_patch.stop()
    env_patch.stop()
    for d in (DATA, CWD):
        shutil.rmtree(d, ignore_errors=True)

from __future__ import annotations

import shutil
import tempfile
import unittest
import urllib.request
from pathlib import Path

from note_transcription import workbench
from note_transcription.storage import Project
from tests.provider_support import isolate_providers
from tests.http_support import fetch, start_server, stop_server

PROJECT = "a3b5ecfd27bf"
NOTE = """Kmi 发布了 3.2flash 模型。

## 基准测试
- 整体优于 1214 模型 [00:00](#seg-1)

## 测试内容
- 本次使用 12 个 bug [00:18](#seg-2)
"""


class WorkbenchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-web-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolate_providers(self, self.tmp / "空目录")
        self.project = Project(self.tmp / "videos" / PROJECT)
        self.video = self.tmp / "讲座.mp4"
        self.materialize(note=NOTE)
        self.server, self.server_thread = start_server(workbench.serve(self.tmp, 0))
        self.addCleanup(stop_server, self.server, self.server_thread)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def materialize(
        self,
        note: str | None = NOTE,
        transcript: dict | None = None,
        playback: bytes | None = None,
        artifacts: dict | None = None,
    ) -> None:
        self.project.root.mkdir(parents=True, exist_ok=True)
        self.project.write_source(
            {
                "schema_version": 1,
                "id": PROJECT,
                "source": {"path": str(self.video), "file_name": self.video.name},
                "media": {"duration_seconds": 33.2},
                "artifacts": {"audio": {"file": "audio.wav"}, **(artifacts or {})},
            }
        )
        if transcript is None:
            (self.project.root / "transcript.json").unlink(missing_ok=True)
        else:
            self.project.write_json("transcript.json", transcript)
        if note is None:
            (self.project.root / "note.md").unlink(missing_ok=True)
        else:
            self.project.write_text("note.md", note)
        if playback is not None:
            (self.project.root / "playback.mp4").write_bytes(playback)

    def get(self, path: str, headers: dict | None = None) -> tuple[int, dict, bytes]:
        request = urllib.request.Request(self.base + path, headers=headers or {})
        return fetch(request, timeout=10)

    def text(self, path: str) -> str:
        return self.get(path)[2].decode("utf-8")


SEGMENTS = {
    "schema_version": 1,
    "segments": [
        {"index": 1, "start": 0.0, "end": 17.8, "text": "整体优于 1214"},
        {"index": 2, "start": 17.798, "end": 33.2, "text": "12 个 bug"},
        {"index": 3, "start": 33.2, "end": 40.0, "text": "   "},
    ],
}


SENTENCE_SEGMENTS = {
    "schema_version": 2,
    "segments": [
        {
            "index": 1,
            "start": 0.0,
            "end": 17.8,
            "text": "整体优于 1214 模型。测试内容也写了。",
            "sentences": [
                {"id": 1, "seg": 1, "start": 0.0, "end": 9.1, "text": "整体优于 1214 模型。"},
                {"id": 2, "seg": 1, "start": 9.1, "end": 17.8, "text": "测试内容也写了。"},
            ],
        },
        {
            "index": 2,
            "start": 17.798,
            "end": 33.2,
            "text": "12 个 bug 里 9 个基础",
            "sentences": [{"id": 3, "seg": 2, "start": 17.798, "end": 33.2, "text": "12 个 bug 里 9 个基础"}],
        },
    ],
}

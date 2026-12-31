from __future__ import annotations

import json
import urllib.request

from note_transcription.note import NOTE_FILE
from tests.http_support import fetch
from tests.jobs_support import JobTest

NOTE = "# 讲座笔记\n\n## 开场\n\n- 要点甲 [00:05](#seg-1)\n- 要点乙 [00:30](#seg-2)\n"


class NoteEditTest(JobTest):
    def setUp(self) -> None:
        super().setUp()
        self.pid = self.project.root.name
        self.project.write_text(NOTE_FILE, NOTE)

    def save(self, text, **extra) -> tuple[int, str]:
        payload = json.dumps({"text": text, **extra}).encode("utf-8")
        return self.request(f"/save/{self.pid}", payload, {"Content-Type": "application/json"})

    def note(self) -> str:
        return (self.project.root / NOTE_FILE).read_text(encoding="utf-8")

    def fetch(self, path: str) -> tuple[int, dict, bytes]:
        status, headers, data = fetch(urllib.request.Request(self.base + path))
        self.assertEqual(status, 200)
        return status, headers, data

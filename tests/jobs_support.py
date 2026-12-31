from __future__ import annotations

import io
import json
import shutil
import tempfile
import time
import unittest
import urllib.request
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from note_transcription import jobs, workbench
from note_transcription.cli import main
from note_transcription.storage import open_project
from tests.transcribe_support import make_video
from tests.provider_support import isolate_providers
from tests.http_support import fetch, start_server, stop_server


class JobTest(unittest.TestCase):
    def setUp(self) -> None:
        registry = mock.patch.object(workbench, "REGISTRY", jobs.Registry())
        registry.start()
        self.addCleanup(registry.stop)
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-job-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolate_providers(self, self.tmp / "空目录")
        self.video = self.tmp / "讲座.mp4"
        make_video(self.video, loud=3, quiet=1, rounds=1)
        self.run_cli("import")
        self.project = open_project(self.video, self.tmp)
        self.server, self.server_thread = start_server(workbench.make_handler(self.tmp))
        self.addCleanup(stop_server, self.server, self.server_thread)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def run_cli(self, step: str, *extra: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([step, str(self.video), "--data-dir", str(self.tmp), *extra])
        return code, out.getvalue() + err.getvalue()

    def request(self, path: str, body: bytes | None = None, headers: dict | None = None):
        request = urllib.request.Request(self.base + path, data=body, headers=headers or {})
        status, _, data = fetch(request)
        return status, data.decode("utf-8")

    def post(self, pid: str, payload) -> tuple[int, str]:
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        return self.request(f"/run/{pid}", raw, {"Content-Type": "application/json"})

    def job(self, reply: str) -> str:
        return json.loads(reply)["job"]

    def wait(self, job_id: str, limit: float = 40.0) -> dict:
        deadline = time.time() + limit
        while time.time() < deadline:
            status, text = self.request(f"/job/{job_id}")
            self.assertEqual(status, 200, text)
            snap = json.loads(text)
            if snap["status"] != "running":
                return snap
            time.sleep(0.15)
        self.fail("任务超时没结束")

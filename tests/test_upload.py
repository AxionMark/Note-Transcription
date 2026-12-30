"""拖入上传的验收测试：真的收字节、真的导入、真的转码出播放器。"""

from __future__ import annotations

import http.client
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from note_transcription import i18n, workbench
from note_transcription.storage import UPLOAD_SUBDIR, project_id
from tests.test_jobs import JobTest


class UploadTest(JobTest):
    def upload(self, name: str, body: bytes, headers: dict | None = None):
        # 头里只能放 latin-1，页面也是先 encodeURIComponent 再发的
        request = urllib.request.Request(
            self.base + "/upload",
            data=body,
            headers={"X-File-Name": urllib.parse.quote(name), **(headers or {})},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:
                return reply.status, reply.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            text = exc.read().decode("utf-8")
            exc.close()
            return exc.code, text

    def uploads(self) -> list[Path]:
        folder = self.tmp / UPLOAD_SUBDIR
        return sorted(path for path in folder.rglob("*") if path.is_file()) if folder.is_dir() else []


class ReceiveTest(UploadTest):
    def test_upload_imports_and_prepares_without_another_command(self):
        status, text = self.upload("讲座 01.mp4", self.video.read_bytes())
        self.assertEqual(status, 200, text)
        data = json.loads(text)
        self.assertEqual(data["name"], "讲座_01.mp4")
        snap = self.wait(data["job"])
        self.assertEqual(snap["status"], "done", snap["log"])
        self.assertEqual(snap["step"], "import → prepare")

        root = self.tmp / "videos" / data["project"]
        record = json.loads((root / "source.json").read_text(encoding="utf-8"))
        self.assertEqual(record["source"]["file_name"], "讲座_01.mp4")
        self.assertTrue((root / "playback.mp4").is_file())
        self.assertIn("讲座_01.mp4", self.request("/")[1])

    def test_same_file_twice_does_not_take_disk_twice(self):
        first = json.loads(self.upload("重传.mp4", self.video.read_bytes())[1])
        self.wait(first["job"])
        projects_before = list((self.tmp / "videos").iterdir())
        second = json.loads(self.upload("重传.mp4", self.video.read_bytes())[1])
        self.wait(second["job"])
        self.assertEqual(first["project"], second["project"])
        self.assertEqual(len(self.uploads()), 1)
        self.assertEqual(list((self.tmp / "videos").iterdir()), projects_before, "重传同一文件不应多出项目目录")
        body = self.request("/")[1]
        self.assertEqual(body.count(' data-search="'), len(projects_before), "侧栏历史不重复列同一项目")

    def test_path_never_escapes_the_uploads_folder(self):
        body = self.video.read_bytes()
        for name in (r"..\..\evil.mp4", "/etc/passwd.mp4", "....//deep.mp4"):
            status, text = self.upload(name, body)
            self.assertEqual(status, 200, text)
        stored = [path.relative_to(self.tmp) for path in self.uploads()]
        self.assertTrue(stored)
        for path in stored:
            self.assertEqual(path.parts[0], UPLOAD_SUBDIR)
            self.assertEqual(len(path.parts), 3)

    def test_truncated_upload_is_not_kept_as_a_project(self):
        port = self.server.server_address[1]
        with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
            head = (
                b"POST /upload HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n"
                b"X-File-Name: half.mp4\r\nContent-Length: 999999\r\n\r\n"
            )
            sock.sendall(head + b"x" * 4096)
            sock.shutdown(socket.SHUT_WR)
            reply = b"".join(iter(lambda: sock.recv(4096), b""))
        self.assertIn(b"400", reply.split(b"\r\n")[0])
        self.assertEqual(self.uploads(), [])

    def test_rejects_shapes_a_browser_should_not_send(self):
        self.assertEqual(self.upload("病毒.exe", b"MZ\x90\x00")[0], 415)
        self.assertEqual(self.upload("没有后缀", b"abc")[0], 415)
        self.assertEqual(self.upload("空.mp4", b"")[0], 411)
        self.assertEqual(self.uploads(), [])

    def test_refuses_files_bigger_than_the_cap(self):
        original = workbench.MAX_UPLOAD
        workbench.MAX_UPLOAD = 1024
        try:
            status, text = self.upload("大.mp4", b"x" * 2048)
        finally:
            workbench.MAX_UPLOAD = original
        self.assertEqual(status, 413, text)
        self.assertIn("MB", text)
        self.assertEqual(self.uploads(), [])

    def test_upload_works_before_any_project_exists(self):
        for project in (self.tmp / "videos").iterdir():
            for path in project.rglob("*"):
                if path.is_file():
                    path.unlink()
        status, text = self.upload("第一个.mp4", self.video.read_bytes())
        self.assertEqual(status, 200, text)
        self.assertEqual(self.wait(json.loads(text)["job"])["status"], "done")


class WireTest(UploadTest):
    def test_missing_content_length_is_refused_not_hung(self):
        port = self.server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.putrequest("POST", "/upload")
        conn.putheader("X-File-Name", urllib.parse.quote("没有长度.mp4"))
        conn.endheaders()
        reply = conn.getresponse()
        status, text = reply.status, reply.read().decode("utf-8")
        conn.close()
        self.assertEqual(status, 411)
        self.assertIn("Chrome", text)

    def test_project_id_matches_the_stored_path(self):
        status, text = self.upload("对得上.mp4", self.video.read_bytes())
        self.assertEqual(status, 200, text)
        data = json.loads(text)
        stored = next(path for path in self.uploads() if path.name == "对得上.mp4")
        self.assertEqual(data["project"], project_id(stored))

    def test_index_offers_the_drop(self):
        body = self.request("/")[1]
        self.assertIn('id="drop"', body)
        self.assertIn('id="pick"', body)
        self.assertIn('id="history-query"', body)
        self.assertIn('data-name="', body)
        self.assertIn("只在本机转码", body)


class ProjectImportDialogTest(UploadTest):
    def test_dialog_is_on_both_pages_once_in_zh_and_en_with_formats_and_cloud_note(self):
        pid = next((self.tmp / "videos").iterdir()).name
        formats = ", ".join(suffix.lstrip(".").upper() for suffix in sorted(workbench.UPLOAD_SUFFIXES))
        mb = workbench.MAX_UPLOAD // 1024 // 1024
        for path in ("/", f"/p/{pid}"):
            for lang in ("zh", "en"):
                with self.subTest(path=path, lang=lang):
                    status, body = self.request(path, headers={"Cookie": f"{i18n.COOKIE}={lang}"})
                    self.assertEqual(status, 200)
                    for marker in ('id="importer"', 'id="drop"', 'id="pick"', 'class="import-link"',
                                   'id="import-progress"', 'id="import-meter"', 'id="import-stages"',
                                   'id="import-retry"', 'id="import-reselect"'):
                        self.assertEqual(body.count(marker), 1, f"{path} 上 {marker} 应恰好出现一次")
                    self.assertIn(i18n.t("index.drop", lang), body)
                    self.assertIn(i18n.t("index.drop_note", lang), body)
                    self.assertIn(i18n.t("import.choose_hint", lang), body)
                    self.assertIn(i18n.t("import.formats", lang, formats=formats, mb=mb), body)
                    self.assertIn(i18n.t("import.cloud_note", lang), body)
                    self.assertIn(f'aria-label="{i18n.t("import.close", lang)}"', body)
                    self.assertIn(f'>{i18n.t("import.retry", lang)}</button>', body)
                    self.assertIn(f'>{i18n.t("import.reselect", lang)}</button>', body)
                    self.assertIn(f'>{i18n.t("import.stage_upload", lang)}</li>', body)
                    for suffix in workbench.UPLOAD_SUFFIXES:
                        self.assertIn(suffix, body.split('id="pick"', 1)[1].split(">", 1)[0])

    def test_upload_from_project_prepares_locally_and_target_page_opens_without_cloud_step(self):
        status, text = self.upload("从项目页.mp4", self.video.read_bytes())
        self.assertEqual(status, 200, text)
        data = json.loads(text)
        snap = self.wait(data["job"])
        self.assertEqual(snap["status"], "done", snap["log"])
        self.assertEqual(snap["step"], "import → prepare")

        root = self.tmp / "videos" / data["project"]
        self.assertTrue((root / "playback.mp4").is_file())
        self.assertFalse((root / "transcript.json").exists(), "导入后不应自动发起云端转写")
        self.assertFalse((root / "note.md").exists(), "导入后不应自动生成笔记")

        status, page = self.request(f"/p/{data['project']}")
        self.assertEqual(status, 200)
        self.assertIn(f'/media/{data["project"]}/playback.mp4', page)
        self.assertIn('id="importer"', page)


class ImportProgressJobTest(UploadTest):
    def test_one_upload_creates_one_job_and_reports_real_current_step(self):
        pid_before = {j.id for j in workbench.REGISTRY._jobs.values()}
        status, text = self.upload("单任务进度.mp4", self.video.read_bytes())
        self.assertEqual(status, 200, text)
        data = json.loads(text)
        seen_steps = set()
        while True:
            job_status, body = self.request(f"/job/{data['job']}")
            self.assertEqual(job_status, 200)
            snap = json.loads(body)
            self.assertIn("current_step", snap)
            seen_steps.add(snap["current_step"])
            if snap["status"] != "running":
                break
            import time
            time.sleep(0.1)
        self.assertEqual(snap["status"], "done", snap["log"])
        self.assertEqual(snap["step"], "import → prepare")
        self.assertEqual(snap["current_step"], "prepare")
        self.assertTrue(seen_steps <= {"", "import", "prepare"}, seen_steps)
        jobs_now = [j for j in workbench.REGISTRY._jobs.values() if j.id not in pid_before]
        self.assertEqual(len(jobs_now), 1, "一次上传操作只能生成一个处理任务")

    def test_corrupted_mp4_fails_in_import_with_reason_and_can_retry_and_missing_job_is_404(self):
        status, text = self.upload("损坏文件.mp4", b"definitely not an mp4 stream")
        self.assertEqual(status, 200, text)
        first = json.loads(text)
        snap = self.wait(first["job"])
        self.assertEqual(snap["status"], "failed")
        self.assertEqual(snap["current_step"], "import")
        self.assertTrue(snap["log"] and (snap["detail"] or "").strip(), snap)
        self.assertIsNone(workbench.REGISTRY.running(first["project"]), "失败任务不应占用运行位卡死后续操作")
        pid = first["project"]
        self.assertFalse((self.tmp / "videos" / pid / "playback.mp4").is_file())

        retry_status, retry_text = self.upload("损坏文件.mp4", b"definitely not an mp4 stream")
        self.assertEqual(retry_status, 200, retry_text)
        second = json.loads(retry_text)
        self.assertNotEqual(second["job"], first["job"])
        self.assertEqual(self.wait(second["job"])["status"], "failed")

        missing_status, _ = self.request("/job/00000000")
        self.assertEqual(missing_status, 404)

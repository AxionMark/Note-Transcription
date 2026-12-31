"""工作台后台任务的验收测试：真的调 ffmpeg 跑完一步，失败要给出能照着做的提示。"""

from __future__ import annotations

import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from note_transcription import i18n, jobs, workbench
from note_transcription.cli import main
from note_transcription.storage import open_project
from tests.transcribe_support import TEST_KEY, make_video
from tests.provider_support import isolate_providers
from tests.http_support import start_server, stop_server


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
        try:
            with urllib.request.urlopen(request, timeout=30) as reply:
                return reply.status, reply.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8")
            exc.close()
            return exc.code, body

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


class RunRouteTest(JobTest):
    def test_prepare_job_actually_produces_the_player(self):
        status, text = self.post(self.project.root.name, {"step": "prepare"})
        self.assertEqual(status, 200, text)
        snap = self.wait(json.loads(text)["job"])
        self.assertEqual(snap["status"], "done", snap["log"])
        self.assertEqual(snap["exit_code"], 0, snap["log"])
        self.assertTrue((self.project.root / "playback.mp4").is_file())
        page = self.request(f"/p/{self.project.root.name}")[1]
        self.assertIn('<video id="clip"', page)
        self.assertIn("已准备素材", self.request("/")[1])

    def test_failure_message_is_the_same_one_the_cli_gives(self):
        code, output = self.run_cli("transcribe")
        status, text = self.post(self.project.root.name, {"step": "transcribe"})
        self.assertEqual(status, 200, text)
        snap = self.wait(json.loads(text)["job"])
        self.assertEqual(snap["status"], "failed")
        self.assertEqual(snap["exit_code"], code)
        self.assertIn("nt prepare", output)
        self.assertIn(output.strip(), snap["log"])

    def test_job_log_keeps_progress_lines(self):
        status, text = self.post(self.project.root.name, {"step": "prepare"})
        job_id = json.loads(text)["job"]
        self.wait(job_id)
        job = workbench.REGISTRY.get(job_id)
        self.assertTrue(any(line.startswith("正在准备") for line in job.lines), job.lines)
        self.assertTrue(any(line.startswith("已准备") for line in job.lines), job.lines)

    def test_second_job_on_the_same_project_is_refused(self):
        stuck = jobs.Job("stuck001", self.project.root.name, "prepare", stage="跑着")
        workbench.REGISTRY._jobs[stuck.id] = stuck
        status, text = self.post(self.project.root.name, {"step": "note"})
        self.assertEqual(status, 409)
        self.assertIn("在跑", text)

    def test_unknown_step_is_refused_before_any_work(self):
        status, text = self.post(self.project.root.name, {"step": "delete"})
        self.assertEqual(status, 409)
        self.assertIn("不认识的步骤", text)
        self.assertEqual(workbench.REGISTRY._jobs, {})

    def test_body_limits_and_shapes(self):
        self.assertEqual(self.post(self.project.root.name, b"{}")[0], 409)
        self.assertEqual(self.post(self.project.root.name, b"not json")[0], 400)
        self.assertEqual(self.post(self.project.root.name, b"[1,2]")[0], 400)
        self.assertEqual(self.request("/run/" + self.project.root.name, b"x" * (jobs.MAX_BODY + 1))[0], 413)

    def test_run_only_accepts_real_project_ids(self):
        self.assertEqual(self.post("deadbeef0000", {"step": "prepare"})[0], 404)
        self.assertEqual(self.post("../../etc", {"step": "prepare"})[0], 404)
        self.assertEqual(self.request("/job/nope")[0], 404)

    def test_key_never_shows_up_in_a_job_log(self):
        pid = self.project.root.name
        with mock.patch.dict(
            os.environ,
            {"NT_ASR_API_KEY": TEST_KEY, "NT_ASR_BASE_URL": "http://127.0.0.1:9/v1"},
        ):
            self.wait(self.job(self.post(pid, {"step": "prepare"})[1]))
            snap = self.wait(self.job(self.post(pid, {"step": "transcribe"})[1]))
        self.assertEqual(snap["status"], "failed", snap["log"])
        joined = " ".join(snap["log"]) + snap["detail"]
        self.assertIn("末 4 位", joined)
        self.assertNotIn(TEST_KEY, json.dumps(snap, ensure_ascii=False))

    def test_page_offers_the_steps_and_warns_about_spend(self):
        page = self.request(f"/p/{self.project.root.name}")[1]
        for step in jobs.PAGE_STEPS:
            self.assertIn(f'data-step="{step}"', page)
        self.assertIn("花你 key 的额度", page)
        self.assertIn("/static/app.js", page)


class ProcessToolsDisclosureTest(JobTest):
    """工单 #16：完成态收起处理工具但保留入口，未完成/运行/失败可见，云重做先预估且可取消。"""

    def page(self) -> str:
        return self.request(f"/p/{self.project.root.name}")[1]

    def test_incomplete_project_keeps_next_step_expanded(self):
        page = self.page()
        self.assertIn('<details class="run" id="process-tools" open>', page)
        self.assertIn("处理工具", page)
        self.assertNotIn("重新处理</span>", page)
        for step in jobs.PAGE_STEPS:
            self.assertIn(f'data-step="{step}"', page)

    def test_completed_project_collapses_tools_but_keeps_entry_and_steps(self):
        (self.project.root / "note.md").write_text("# 已有笔记\n", encoding="utf-8")
        page = self.page()
        self.assertIn('<details class="run" id="process-tools">', page)
        self.assertIn("重新处理</span>", page)
        self.assertIn('id="job-compact"', page)
        for step in jobs.PAGE_STEPS:
            self.assertIn(f'data-step="{step}"', page)
        self.assertIn('id="spend-dialog"', page)

    def test_running_job_is_visible_on_reopen_without_starting_it_again(self):
        running = jobs.Job("run12345", self.project.root.name, "transcribe", lang="zh")
        running.report("正在转写第 1 段")
        workbench.REGISTRY._jobs[running.id] = running
        page = self.page()
        self.assertIn('<details class="run" id="process-tools" open>', page)
        self.assertIn('data-job-id="run12345" data-job-status="running"', page)
        self.assertIn("正在转写第 1 段", page)
        self.assertEqual(len(workbench.REGISTRY._jobs), 1)

    def test_failed_job_shows_reason_on_page_and_later_success_clears_it(self):
        failed = jobs.Job("fail1234", self.project.root.name, "note", status="failed", lang="zh", force=True)
        failed.report("Error: 模拟的笔记生成失败原因")
        failed.stage = "失败"
        failed.exit_code = 2
        workbench.REGISTRY._jobs[failed.id] = failed
        page = self.page()
        self.assertIn('<details class="run" id="process-tools" open>', page)
        self.assertIn('data-job-status="failed"', page)
        self.assertIn("模拟的笔记生成失败原因", page)
        self.assertIn('class="retry-step" data-retry-step="note" data-retry-force="1"', page)
        self.assertIn("重试这一步", page)

        ok = jobs.Job("ok123456", self.project.root.name, "note", status="done", lang="zh")
        ok.stage = "完成"
        ok.exit_code = 0
        workbench.REGISTRY._jobs[ok.id] = ok
        self.assertNotIn("模拟的笔记生成失败原因", self.page())

    def test_plan_endpoint_estimates_without_key_or_creating_job(self):
        (self.project.root / "transcript.json").write_text(
            json.dumps({"schema_version": 1, "segments": [
                {"index": 1, "start": 0.0, "end": 5.0, "text": "第一段内容"},
                {"index": 2, "start": 5.0, "end": 10.0, "text": "第二段内容"},
            ]}), encoding="utf-8",
        )
        pid = self.project.root.name
        status, raw = self.request(f"/plan/{pid}?step=note&force=0")
        self.assertEqual(status, 200, raw)
        plan = json.loads(raw)
        self.assertEqual(plan["count"], 2)
        self.assertEqual(plan["chars"], 10)
        self.assertFalse(plan["note_exists"])
        self.assertFalse(workbench.REGISTRY._jobs, "只预估用量绝不能启动任务")

        (self.project.root / "note.md").write_text("旧笔记", encoding="utf-8")
        kept = json.loads(self.request(f"/plan/{pid}?step=note&force=0")[1])
        self.assertTrue(kept["note_exists"])
        self.assertTrue(json.loads(self.request(f"/plan/{pid}?step=note&force=1")[1])["force"])

        # 还没准备音频时给可读提示，而不是建一个必败的后台任务
        missing = self.request(f"/plan/{pid}?step=transcribe&force=0")
        self.assertEqual(missing[0], 409)
        self.assertIn("nt prepare", missing[1])
        self.assertFalse(workbench.REGISTRY._jobs)

    def test_plan_transcribe_counts_cache_only_for_non_force(self):
        self.assertEqual(self.run_cli("prepare")[0], 0)
        pid = self.project.root.name
        status, raw = self.request(f"/plan/{pid}?step=transcribe&force=0")
        self.assertEqual(status, 200, raw)
        plan = json.loads(raw)
        self.assertGreaterEqual(plan["total"], 1)
        self.assertEqual(plan["cached"], 0)
        self.assertEqual(plan["upload"], plan["total"])
        self.assertTrue(plan["size"])
        self.assertEqual(self.request(f"/plan/{pid}?step=bogus")[0], 409)

    def test_english_plan_error_follows_request_language(self):
        pid = self.project.root.name
        status, _ = self.request(f"/plan/{pid}?step=note")
        self.assertEqual(status, 409)
        status, body = self.request(
            f"/plan/{pid}?step=note", headers={"Cookie": "nt-lang=en"}
        )
        self.assertEqual(status, 409)
        self.assertIn("nt transcribe", body)
        self.assertNotIn("还没有", body)


class RegistryTest(JobTest):
    def test_snapshot_reports_elapsed_and_stage(self):
        status, text = self.post(self.project.root.name, {"step": "prepare"})
        snap = self.wait(json.loads(text)["job"])
        self.assertGreaterEqual(snap["seconds"], 0.0)
        self.assertEqual(snap["stage"], "完成")
        self.assertEqual(snap["project"], self.project.root.name)

    def test_forced_prepare_rebuilds_existing_playback(self):
        self.assertEqual(self.run_cli("prepare")[0], 0)
        playback = self.project.root / "playback.mp4"
        playback.write_bytes(b"old playback")
        status, text = self.post(self.project.root.name, {"step": "prepare", "force": True})
        self.assertEqual(status, 200, text)
        snap = self.wait(self.job(text))
        self.assertEqual(snap["status"], "done", snap["log"])
        self.assertNotEqual(playback.read_bytes(), b"old playback")

    def test_unhandled_exception_marks_the_job_failed(self):
        with mock.patch("note_transcription.pipeline.run", side_effect=RuntimeError("炸了")):
            status, text = self.post(self.project.root.name, {"step": "prepare"})
            snap = self.wait(json.loads(text)["job"])
        self.assertEqual(snap["status"], "failed")
        self.assertIn("炸了", " ".join(snap["log"]))

    def test_two_projects_run_one_at_a_time(self):
        windows: list[list[float]] = []

        def fake_run(*args, **kwargs):
            mark = [time.time()]
            windows.append(mark)
            time.sleep(0.3)
            mark.append(time.time())

        with mock.patch("note_transcription.pipeline.run", fake_run):
            first = workbench.REGISTRY.start(self.tmp / "甲.mp4", self.tmp, "prepare")
            second = workbench.REGISTRY.start(self.tmp / "乙.mp4", self.tmp, "note")
            self.wait(first.id)
            self.wait(second.id)
        self.assertEqual(len(windows), 2)
        self.assertTrue(
            windows[0][1] <= windows[1][0] or windows[1][1] <= windows[0][0], windows
        )

    def test_stage_is_a_label_while_the_last_line_carries_the_detail(self):
        release = threading.Event()

        def fake_run(step, video, base_dir, report, **kwargs):
            report("API key   已配置（末 4 位 9876543210）")
            report("  转写中 1/2 段  第 1 段 上传")
            release.wait(5)

        with mock.patch("note_transcription.pipeline.run", fake_run):
            console = sys.stdout
            first = workbench.REGISTRY.start(self.tmp / "甲.mp4", self.tmp, "transcribe")
            second = workbench.REGISTRY.start(self.tmp / "乙.mp4", self.tmp, "transcribe")
            deadline = time.time() + 5
            while time.time() < deadline and workbench.REGISTRY.get(first.id).stage == "排队中":
                time.sleep(0.05)
            self.assertIs(sys.stdout, console)
            out = io.StringIO()
            with redirect_stdout(out):
                print("终端消息")
            running = workbench.REGISTRY.get(first.id).snapshot()
            self.assertEqual(running["stage"], "运行中")
            self.assertIn("转写中 1/2", running["detail"])
            self.assertEqual(out.getvalue().strip(), "终端消息")
            self.assertNotIn("终端消息", running["log"])
            self.assertEqual(workbench.REGISTRY.get(second.id).stage, "排队中")
            release.set()
            self.wait(first.id)
            self.wait(second.id)


class ProcessGuidanceTest(JobTest):
    """工单 #20：四种本地产物状态下，下一步提示、可用按钮与缺前置原因一致（中英双语）。"""

    def page(self, lang: str = "zh") -> str:
        return self.request(f"/p/{self.project.root.name}", headers={"Cookie": f"nt-lang={lang}"})[1]

    def test_only_imported_blocks_cloud_steps_and_explains_missing_audio_and_transcript(self):
        page = self.page()
        self.assertIn('<details class="run" id="process-tools" open>', page)
        self.assertIn(i18n.t("guide.next_prepare", "zh"), page)
        self.assertIn('data-guide-step="prepare" class="is-next"', page)
        self.assertIn('<button type="button" data-step="prepare">', page)
        self.assertIn('<button type="button" data-step="transcribe" data-blocked="1" disabled>', page)
        self.assertIn('<button type="button" data-step="note" data-blocked="1" disabled>', page)
        self.assertIn(i18n.t("guide.why_need_audio", "zh"), page)
        self.assertIn(i18n.t("guide.why_need_transcript", "zh"), page)

        en = self.page("en")
        self.assertIn(i18n.t("guide.next_prepare", "en"), en)
        self.assertIn(i18n.t("guide.why_need_audio", "en"), en)
        self.assertIn(i18n.t("guide.why_need_transcript", "en"), en)

    def test_prepared_transcript_and_note_states_move_next_step_and_unblock_buttons(self):
        self.assertEqual(self.run_cli("prepare")[0], 0)
        page = self.page()
        self.assertIn(i18n.t("guide.next_transcribe", "zh"), page)
        self.assertIn('data-guide-step="transcribe" class="is-next"', page)
        self.assertIn('<button type="button" data-step="transcribe">', page)
        self.assertIn(i18n.t("guide.next_why_transcribe", "zh"), page)
        self.assertIn('<button type="button" data-step="note" data-blocked="1" disabled>', page)

        self.project.write_json("transcript.json", {
            "schema_version": 2,
            "segments": [{"index": 1, "start": 0.0, "end": 3.0, "duration": 3.0, "text": "引导测试原文"}],
        })
        page = self.page()
        self.assertIn(i18n.t("guide.next_note", "zh"), page)
        self.assertIn('data-guide-step="note" class="is-next"', page)
        self.assertIn('<button type="button" data-step="note">', page)
        self.assertNotIn('data-blocked="1"', page)

        self.project.write_text("note.md", "# 已有笔记标题\n\n- 要点 [00:00](#seg-1)\n")
        done = self.page()
        self.assertIn('<details class="run" id="process-tools">', done)
        self.assertIn(i18n.t("guide.all_done", "zh"), done)
        self.assertIn("已有笔记标题", done)
        self.assertNotIn('data-blocked="1"', done)
        self.assertIn(i18n.t("guide.all_done", "en"), self.page("en"))


if __name__ == "__main__":
    unittest.main()

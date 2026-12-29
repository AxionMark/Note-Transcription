"""nt note 的验收测试：编号换成时间标记、未知引用、服务失败时不毁掉已有笔记。"""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest import mock

from note_transcription.cli import main
from note_transcription.storage import open_project
from note_transcription.note import NOTE_FILE
from tests.http_support import start_server, stop_server

TEST_KEY = "sk-fake-local-test-key-9876543210"


class NoteHarness(unittest.TestCase):
    """造一个已转写好的项目目录，用真实 HTTP 服务器收 chat/completions 请求。"""

    def setUp(self) -> None:
        global FAKE
        FAKE = FakeLlm()
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-note-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.server, self.server_thread = start_server(Handler)
        self.addCleanup(stop_server, self.server, self.server_thread)
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"

        self.video = self.tmp / "讲座.mp4"
        self.video.write_text("占位，note 不需要真的读视频内容", encoding="utf-8")
        self.project = open_project(self.video, self.tmp)
        self.write_transcript(
            [
                {"index": 1, "start": 0.0, "end": 25.0, "duration": 25.0, "text": "第一段讲选型"},
                {"index": 2, "start": 25.0, "end": 48.0, "duration": 23.0, "text": "第二段讲部署"},
            ]
        )
        self.project.write_source(
            {"schema_version": 1, "id": self.project.root.name, "source": {"path": str(self.video)}}
        )

        self.environ = mock.patch.dict(
            "os.environ",
            {"NT_LLM_BASE_URL": self.base_url, "NT_LLM_API_KEY": TEST_KEY},
            clear=False,
        )
        self.environ.start()
        self.addCleanup(self.environ.stop)
        for name in ("NT_ASR_API_KEY", "SILICONFLOW_API_KEY"):
            os_environ_pop(name)
        cwd_patch = mock.patch("note_transcription.config.Path.cwd", return_value=self.tmp / "空目录")
        cwd_patch.start()
        self.addCleanup(cwd_patch.stop)

    def write_transcript(self, segments: list[dict]) -> None:
        self.project.write_json(
            "transcript.json",
            {"schema_version": 1, "segments": segments, "stats": {"total": len(segments)}},
        )

    def cli(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([*args, str(self.video), "--data-dir", str(self.tmp)])
        return code, out.getvalue() + err.getvalue()

    def read_note(self) -> str:
        return (self.project.root / NOTE_FILE).read_text(encoding="utf-8")


def os_environ_pop(name: str) -> None:
    import os

    os.environ.pop(name, None)


class FakeLlm:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.reply: str = "- 选型先看团队熟悉度 [seg:1]"
        self.status: int = 200


FAKE = FakeLlm()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass

    def do_POST(self) -> None:  # noqa: N802 - 方法名由 BaseHTTPRequestHandler 规定
        body = self.rfile.read(int(self.headers["Content-Length"]))
        FAKE.requests.append(
            {
                "path": self.path,
                "auth": self.headers.get("Authorization"),
                "payload": json.loads(body.decode("utf-8")),
            }
        )
        if FAKE.status != 200:
            self._respond(FAKE.status, {"message": "模拟服务商故障"})
            return
        raw = json.dumps(
            {"choices": [{"message": {"content": FAKE.reply}, "finish_reason": "stop"}]},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _respond(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class NoteTest(NoteHarness):
    def test_dry_run_sends_nothing(self):
        code, text = self.cli("note", "--dry-run")
        self.assertEqual(code, 0, text)
        self.assertIn("只出计划，没有联网", text)
        self.assertIn("/chat/completions", text)
        self.assertEqual(FAKE.requests, [])
        self.assertFalse((self.project.root / NOTE_FILE).exists())

    def test_two_segments_in_the_same_minute_get_different_times(self):
        FAKE.reply = "- 选型看团队熟悉度 [seg:1]\n- 部署先容器化 [seg:2]"
        code, text = self.cli("note")
        self.assertEqual(code, 0, text)
        note = self.read_note()
        self.assertIn("[00:00](#seg-1)", note)
        self.assertIn("[00:25](#seg-2)", note)
        self.assertNotIn("[seg:", note)

    def test_program_time_wins_even_when_model_adds_its_own(self):
        # 提示词已禁止模型自己写时间戳；真写了也不删——那可能是正文里的合法内容。
        # 这里保证的是：可点击标记始终由程序按片段起点生成。
        FAKE.reply = "- 结论 [seg:1]（07:13）"
        self.assertEqual(self.cli("note")[0], 0)
        note = self.read_note()
        self.assertIn("[00:00](#seg-1)", note)
        self.assertNotIn("[seg:", note)

    def test_unknown_reference_is_dropped_but_note_survives(self):
        FAKE.reply = "- 靠谱 [seg:1]\n- 幻觉 [seg:7]"
        code, text = self.cli("note")
        self.assertEqual(code, 0, text)
        note = self.read_note()
        self.assertIn("[00:00](#seg-1)", note)
        self.assertNotIn("seg-7", note)
        self.assertIn("不存在的片段 7", text)

    def test_markdown_fence_is_removed(self):
        FAKE.reply = "```markdown\n- 选型 [seg:1]\n```"
        self.assertEqual(self.cli("note")[0], 0)
        note = self.read_note()
        self.assertNotIn("```", note)
        self.assertIn("- 选型 [00:00](#seg-1)", note)

    def test_note_registered_in_source_json(self):
        self.assertEqual(self.cli("note")[0], 0)
        record = self.project.read_source()
        entry = record["artifacts"]["note"]
        self.assertEqual(entry["file"], NOTE_FILE)
        self.assertEqual(entry["size_bytes"], (self.project.root / NOTE_FILE).stat().st_size)
        self.assertEqual(entry["citations"], 1)

    def test_prompt_numbers_every_segment(self):
        self.assertEqual(self.cli("note")[0], 0)
        messages = FAKE.requests[0]["payload"]["messages"]
        user = messages[-1]["content"]
        self.assertIn("[seg:1] 00:00 第一段讲选型", user)
        self.assertIn("[seg:2] 00:25 第二段讲部署", user)

    def test_existing_note_survives_service_failure(self):
        (self.project.root / NOTE_FILE).write_text("旧笔记 [00:00](#seg-1)\n", encoding="utf-8")
        before = self.read_note()
        transcript_before = self.project.read_json("transcript.json")

        FAKE.status = 500
        code, text = self.cli("note", "--force")
        self.assertEqual(code, 2)
        self.assertIn("笔记生成失败", text)
        self.assertIn("已有的笔记和转写原文都没有被动过", text)
        self.assertEqual(self.read_note(), before)
        self.assertEqual(self.project.read_json("transcript.json"), transcript_before)

    def test_key_never_reaches_disk_or_output(self):
        code, text = self.cli("note", "--force")
        self.assertEqual(code, 0, text)
        self.assertNotIn(TEST_KEY, text)
        self.assertNotIn(TEST_KEY, self.read_note())
        self.assertEqual(FAKE.requests[0]["auth"], f"Bearer {TEST_KEY}")
        for path in self.project.root.iterdir():
            if path.is_file():
                self.assertNotIn(TEST_KEY, path.read_text(encoding="utf-8", errors="ignore"))

    def test_missing_transcript_tells_what_to_run(self):
        (self.project.root / "transcript.json").unlink()
        code, text = self.cli("note")
        self.assertEqual(code, 2)
        self.assertIn("nt transcribe", text)

    def test_existing_note_not_overwritten_without_force(self):
        FAKE.reply = "- 第一版 [seg:1]"
        self.assertEqual(self.cli("note")[0], 0)
        first = self.read_note()
        FAKE.reply = "- 第二版 [seg:1]"
        code, text = self.cli("note")
        self.assertEqual(code, 2)
        self.assertIn("--force", text)
        self.assertEqual(self.read_note(), first)
        self.assertEqual(len(FAKE.requests), 1, "拒绝重写时不该先花钱")

    def test_forced_regeneration_backs_up_current_note_before_overwrite(self):
        self.assertEqual(self.cli("note")[0], 0)
        edited = "# 用户改过的笔记\n\n- 手工补充的重点\n"
        (self.project.root / NOTE_FILE).write_text(edited, encoding="utf-8")
        FAKE.reply = "- 重新生成的第二版 [seg:1]"

        self.assertEqual(self.cli("note", "--force")[0], 0)
        backup = self.project.root / "note.prev.md"
        self.assertTrue(backup.is_file(), "覆盖重做前应把旧笔记备份到 note.prev.md")
        self.assertEqual(backup.read_text(encoding="utf-8"), edited)
        self.assertIn("重新生成的第二版", self.read_note())

        FAKE.status = 500
        FAKE.reply = "- 不应写入 [seg:1]"
        self.assertEqual(self.cli("note", "--force")[0], 2)
        self.assertEqual(backup.read_text(encoding="utf-8"), edited, "生成失败时旧备份不能被半成品覆盖")


class SentenceUnitNoteTest(NoteHarness):
    """转写带句级时间时，笔记引用的是句子，跳过去落到句子起点（工单 #7）。"""

    def setUp(self) -> None:
        super().setUp()
        self.write_transcript(
            [
                {
                    "index": 1,
                    "start": 0.0,
                    "end": 25.0,
                    "duration": 25.0,
                    "text": "第一句讲选型。第二句讲部署。",
                    "sentences": [
                        {"id": 1, "seg": 1, "start": 0.0, "end": 12.4, "text": "第一句讲选型。"},
                        {"id": 2, "seg": 1, "start": 12.4, "end": 25.0, "text": "第二句讲部署。"},
                    ],
                },
                {
                    "index": 2,
                    "start": 25.0,
                    "end": 48.0,
                    "duration": 23.0,
                    "text": "第三句讲监控。",
                    "sentences": [{"id": 3, "seg": 2, "start": 25.0, "end": 48.0, "text": "第三句讲监控。"}],
                },
            ]
        )

    def test_prompt_numbers_sentences_not_chunks(self):
        self.assertEqual(self.cli("note")[0], 0)
        user = FAKE.requests[0]["payload"]["messages"][-1]["content"]
        self.assertIn("以下是视频转写句子", user)
        self.assertIn("[seg:1] 00:00 第一句讲选型。", user)
        self.assertIn("[seg:2] 00:12 第二句讲部署。", user)
        self.assertIn("[seg:3] 00:25 第三句讲监控。", user)
        self.assertNotIn("第一句讲选型。第二句讲部署。", user, "整段文本又被塞回了一行")

    def test_stamps_point_at_sentence_starts(self):
        FAKE.reply = "- 选型看团队熟悉度 [seg:1]\n- 部署先容器化 [seg:3]\n- 幻觉 [seg:9]"
        code, text = self.cli("note")
        self.assertEqual(code, 0, text)
        note = self.read_note()
        self.assertIn("[00:00](#s-1)", note)
        self.assertIn("[00:25](#s-3)", note)
        self.assertNotIn("#seg-", note)
        self.assertNotIn("[seg:", note)
        self.assertIn("不存在的句子 9", text)

    def test_transcript_without_sentences_keeps_chunk_stamps(self):
        # 老项目没有句级数据，笔记和跳转都留在片段级，不重写转写也能用。
        self.write_transcript(
            [
                {"index": 1, "start": 0.0, "end": 25.0, "duration": 25.0, "text": "第一段讲选型"},
                {"index": 2, "start": 25.0, "end": 48.0, "duration": 23.0, "text": "第二段讲部署"},
            ]
        )
        FAKE.reply = "- 选型看团队熟悉度 [seg:1]\n- 部署先容器化 [seg:2]"
        self.assertEqual(self.cli("note")[0], 0)
        note = self.read_note()
        self.assertIn("[00:00](#seg-1)", note)
        self.assertIn("[00:25](#seg-2)", note)
        self.assertNotIn("(#s-", note)


if __name__ == "__main__":
    unittest.main()

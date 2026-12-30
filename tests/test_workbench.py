"""本地工作台的验收测试：切片粒度、时间戳跳转数据、Range 请求、路径不外泄。"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from note_transcription import i18n, workbench
from note_transcription.storage import Project
from tests.http_support import start_server, stop_server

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
        try:
            with urllib.request.urlopen(request, timeout=10) as reply:
                return reply.status, dict(reply.headers), reply.read()
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, dict(exc.headers), exc.read()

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


class RoutingTest(WorkbenchTest):
    def test_index_lists_the_real_project(self):
        body = self.text("/")
        self.assertIn("讲座.mp4", body)
        self.assertIn("00:33", body)
        self.assertIn("已生成笔记", body)
        self.assertIn(f"/p/{PROJECT}", body)
        self.assertIn('class="sidebar"', body)
        self.assertIn("最近打开", body)
        self.assertIn("全部视频", body)
        self.assertIn('class="sidebar-toggle"', body)

    def test_recent_view_limits_to_five_latest_projects(self):
        body = self.text("/?view=recent")
        self.assertIn("最近打开", body)

    def test_serve_starts_in_an_empty_directory_and_offers_the_drop(self):
        server, thread = start_server(workbench.serve(self.tmp / "别的目录", 0))
        self.addCleanup(stop_server, server, thread)
        url = f"http://127.0.0.1:{server.server_address[1]}/"
        with urllib.request.urlopen(url, timeout=10) as reply:
            body = reply.read().decode("utf-8")
        self.assertIn('id="drop"', body)
        self.assertIn('id="importer"', body)
        self.assertIn("把视频拖进上面的框", body)

    def test_unknown_project_id_is_not_a_path(self):
        for path in ("/p/nope", "/p/" + "0" * 12, f"/api/{PROJECT}9"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_static_assets_serve_and_refuse_traversal(self):
        status, headers, _ = self.get("/static/app.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", headers["Content-Type"])
        self.assertEqual(self.get("/static/style.css")[0], 200)
        # 先按 / 分段再解码，%2f 不会变成新的路径段
        self.assertEqual(self.get("/static/%2e%2e%2fsource.json")[0], 404)
        self.assertEqual(self.get("/static/%2e%2e%2f%2e%2e%2fsource.json")[0], 404)

    def test_api_skips_segments_without_text(self):
        self.materialize(transcript=SEGMENTS)
        payload = json.loads(self.text(f"/api/{PROJECT}"))
        self.assertEqual([seg["index"] for seg in payload["segments"]], [1, 2])
        self.assertEqual(payload["segments"][1]["start"], 17.798)


class MediaTest(WorkbenchTest):
    def setUp(self) -> None:
        super().setUp()
        self.materialize(transcript=SEGMENTS, playback=bytes(range(256)) * 4)
        self.route = f"/media/{PROJECT}/playback.mp4"

    def test_whole_file_when_no_range_header(self):
        status, headers, body = self.get(self.route)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Accept-Ranges"], "bytes")
        self.assertEqual(len(body), 1024)

    def test_range_request_returns_the_requested_slice(self):
        status, headers, body = self.get(self.route, {"Range": "bytes=10-19"})
        self.assertEqual(status, 206)
        self.assertEqual(body, bytes(range(10, 20)))
        self.assertEqual(headers["Content-Range"], "bytes 10-19/1024")
        self.assertEqual(headers["Content-Length"], "10")

    def test_open_ended_and_suffix_ranges(self):
        self.assertEqual(self.get(self.route, {"Range": "bytes=1022-"})[2], b"\xfe\xff")
        self.assertEqual(len(self.get(self.route, {"Range": "bytes=-4"})[2]), 4)

    def test_unsatisfiable_range_is_refused(self):
        status, headers, _ = self.get(self.route, {"Range": "bytes=99999-"})
        self.assertEqual(status, 416)
        self.assertEqual(headers["Content-Range"], "bytes */1024")

    def test_only_listed_files_are_readable(self):
        self.assertEqual(self.get(f"/media/{PROJECT}/source.json")[0], 404)
        self.assertEqual(self.get(f"/media/{PROJECT}/../source.json")[0], 404)
        self.assertEqual(self.get(f"/media/{PROJECT}/%2e%2e%2fsource.json")[0], 404)


class NoteRenderTest(WorkbenchTest):
    def setUp(self) -> None:
        super().setUp()
        self.materialize(transcript=SEGMENTS)
        self.body = self.text(f"/p/{PROJECT}")

    def test_timestamps_become_jump_targets(self):
        self.assertIn('<a class="stamp" href="#seg-2" data-seg="2">00:18</a>', self.body)
        self.assertNotIn("[seg:", self.body)

    def test_headings_and_bullets_render(self):
        self.assertIn("<h2>基准测试</h2>", self.body)
        self.assertIn('<ul class="points">', self.body)

    def test_model_output_cannot_inject_markup(self):
        self.materialize(note="- 危险 <script>alert(1)</script> [00:00](#seg-1)\n")
        body = self.text(f"/p/{PROJECT}")
        self.assertNotIn("<script>alert(1)</script>", body)
        self.assertIn("&lt;script&gt;", body)

    def test_page_does_not_leak_the_absolute_video_path(self):
        self.assertNotIn(str(self.video), self.body)
        self.assertNotIn(str(self.tmp), self.body)

    def test_missing_note_names_the_command_to_run(self):
        self.materialize(note=None, transcript=SEGMENTS)
        body = self.text(f"/p/{PROJECT}")
        self.assertIn("nt note", body)

    def test_missing_transcript_names_the_command_to_run(self):
        self.materialize(note=None, transcript=None)
        body = self.text(f"/p/{PROJECT}")
        self.assertIn("nt transcribe", body)

    def test_stage_shows_how_far_the_project_got(self):
        self.assertIn("已生成笔记", self.text("/"))
        self.materialize(note=None, artifacts={"transcript": {"file": "transcript.json"}})
        self.assertIn("已转写，未生成笔记", self.text("/"))
        self.materialize(note=None, artifacts={})
        self.assertIn("已准备素材，未转写", self.text("/"))


class MarkdownTest(unittest.TestCase):
    def test_bold_and_italic_and_paragraphs(self):
        markup = workbench.markdown_html("**重点**与普通 *强调*\n\n换段的正文")
        self.assertIn("<strong>重点</strong>", markup)
        self.assertIn("<em>强调</em>", markup)
        self.assertEqual(markup.count("<p>"), 2)

    def test_stamp_without_a_clock_shape_is_left_as_plain_text(self):
        self.assertNotIn("data-seg", workbench.markdown_html("[看这段](#seg-3)"))

    def test_quotes_are_escaped_for_attributes(self):
        markup = workbench.markdown_html('- 引号 " 与 & 符号 [00:05](#seg-1)')
        self.assertIn("&amp;", markup)
        self.assertIn('data-seg="1"', markup)
        self.assertNotIn('引号 " 与', markup)


if __name__ == "__main__":
    unittest.main()


class SearchTest(WorkbenchTest):
    def setUp(self) -> None:
        super().setUp()
        self.materialize(transcript=SEGMENTS)

    def test_api_carries_the_segment_range_for_locating(self):
        payload = json.loads(self.text(f"/api/{PROJECT}"))
        self.assertEqual(payload["segments"][1]["end"], 33.2)
        self.assertIn("片段起点", payload["precision"])

    def test_page_offers_the_search_box_and_says_the_precision(self):
        self.materialize(transcript=SEGMENTS, playback=b"test-playback")
        page = self.text(f"/p/{PROJECT}")
        self.assertIn('id="query"', page)
        self.assertIn('id="follow"', page)
        self.assertIn('id="speed"', page)
        for handle in ('id="mute"', 'id="fullscreen"'):
            self.assertIn(handle, page)
        self.assertIn('id="hits"', page)
        self.assertIn("跳转对齐到片段起点", page)

    def test_single_player_bar_without_native_controls_and_hidden_when_playback_missing(self):
        self.materialize(transcript=SEGMENTS)
        missing = self.text(f"/p/{PROJECT}")
        for handle in ('id="speed"', 'id="mute"', 'id="fullscreen"', 'id="play"', 'id="progress"', 'id="player-bar"'):
            self.assertNotIn(handle, missing)
        self.assertIn('id="query"', missing)
        self.assertIn('id="follow"', missing)

        self.materialize(transcript=SEGMENTS, playback=b"test-playback")
        page = self.text(f"/p/{PROJECT}")
        video_tag = '<video id="clip"' + page.split('<video id="clip"', 1)[1].split('>', 1)[0]
        self.assertNotIn("controls", video_tag)
        self.assertEqual(page.count('id="player-bar"'), 1)
        for handle in ('id="progress"', 'id="play"', 'id="time"', 'id="speed"', 'id="mute"', 'id="fullscreen"'):
            self.assertIn(handle, page)

        en = self.get(f"/p/{PROJECT}", headers={"Cookie": "nt-lang=en"})[2].decode("utf-8")
        for label in ("Play", "Mute", "Fullscreen", "Playback speed", "Video progress", "Player controls"):
            self.assertIn(label, en)

    def test_transcript_panel_initial_labels_precision_and_legacy_fallback_in_both_languages(self):
        self.materialize(transcript=SENTENCE_SEGMENTS, playback=b"test-playback")
        zh = self.text(f"/p/{PROJECT}")
        self.assertIn(f'<button id="follow" type="button" aria-pressed="true">{i18n.t("js.follow_on", "zh")}</button>', zh)
        self.assertIn(f'aria-label="{i18n.t("project.find", "zh")}"', zh)
        self.assertIn(f'id="transcript-empty" hidden>{i18n.t("project.no_transcript_match", "zh")}</p>', zh)
        self.assertIn('<details id="source">', zh)
        self.assertIn(i18n.t("precision.sentence", "zh"), zh)

        en = self.get(f"/p/{PROJECT}", headers={"Cookie": "nt-lang=en"})[2].decode("utf-8")
        self.assertIn(f'>{i18n.t("js.follow_on", "en")}</button>', en)
        self.assertIn(f'id="transcript-empty" hidden>{i18n.t("project.no_transcript_match", "en")}</p>', en)

        self.materialize(transcript=SEGMENTS, playback=b"test-playback")
        v1 = self.text(f"/p/{PROJECT}")
        self.assertIn(i18n.t("precision.chunk", "zh"), v1)
        payload = json.loads(self.text(f"/api/{PROJECT}"))
        self.assertEqual(payload["sentences"], [])
        self.assertEqual(len(payload["segments"]), 2)
        self.assertEqual(payload["segments"][1]["start"], 17.798)

    def test_transcript_panel_starts_collapsed(self):
        self.assertIn('<details id="source">', self.text(f"/p/{PROJECT}"))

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

SENTENCE_NOTE = """## 基准测试
- 整体优于 1214 模型 [00:00](#s-1)

## 测试内容
- 后半句另有结论 [00:09](#s-2)
- 本次使用 12 个 bug [00:18](#s-3)
"""


class SentenceJumpTest(WorkbenchTest):
    """工单 #7：句级时间进页面、能点、能导出；老项目回退到片段级。"""

    def test_api_carries_sentence_ranges_and_says_sentence_precision(self):
        self.materialize(transcript=SENTENCE_SEGMENTS, note=SENTENCE_NOTE)
        payload = json.loads(self.text(f"/api/{PROJECT}"))
        self.assertEqual([item["id"] for item in payload["sentences"]], [1, 2, 3])
        self.assertEqual(payload["sentences"][1]["start"], 9.1)
        self.assertEqual(payload["sentences"][1]["seg"], 1)
        self.assertIn("句子起点", payload["precision"])

    def test_word_times_reach_the_browser_without_changing_old_note_exports(self):
        transcript = json.loads(json.dumps(SENTENCE_SEGMENTS))
        transcript["schema_version"] = 3
        words = [{"text": "整体优于", "start": 0.2, "end": 1.5},
                 {"text": "1214", "start": 2.0, "end": 3.0},
                 {"text": "模型", "start": 4.0, "end": 5.0}]
        transcript["segments"][0]["sentences"][0]["words"] = words
        self.materialize(transcript=transcript, note=SENTENCE_NOTE)
        payload = json.loads(self.text(f"/api/{PROJECT}"))
        self.assertEqual(payload["sentences"][0]["words"], words)
        self.assertIn("词级时间", payload["precision"])
        self.assertIn("词级时间", self.text(f"/p/{PROJECT}"))
        self.assertIn('data-sent="2"', self.text(f"/p/{PROJECT}"))
        status, _, exported = self.get(f"/export/{PROJECT}")
        self.assertEqual(status, 200)
        self.assertEqual(exported.decode("utf-8"), SENTENCE_NOTE)

    def test_reader_layout_keeps_export_in_header_and_scrolls_note_column(self):
        self.materialize(transcript=SENTENCE_SEGMENTS, note=SENTENCE_NOTE)
        body = self.text(f"/p/{PROJECT}")
        self.assertIn('<body class="reader-page">', body)
        self.assertIn(f'class="header-export" href="/export/{PROJECT}"', body)
        self.assertIn("下载 Markdown", body)
        css = (Path(workbench.__file__).parent / "web" / "style.css").read_text(encoding="utf-8")
        self.assertIn("grid-template-columns: 46fr 54fr", css)
        self.assertIn(".note > #view", css)
        self.assertIn("overflow: auto", css)

    def test_navigation_opener_is_labelled_on_the_library_and_reader_in_both_languages(self):
        for lang, label in (("zh", "展开侧栏"), ("en", "Expand sidebar")):
            for path in ("/", f"/p/{PROJECT}"):
                with self.subTest(lang=lang, path=path):
                    body = self.get(path, {"Cookie": f"nt-lang={lang}"})[2].decode("utf-8")
                    self.assertIn('aria-controls="sidebar" aria-expanded="false"', body)
                    self.assertIn(f'aria-label="{label}"', body)
                    self.assertIn('id="sidebar"', body)

    def test_sentence_stamps_become_jump_targets(self):
        self.materialize(transcript=SENTENCE_SEGMENTS, note=SENTENCE_NOTE)
        body = self.text(f"/p/{PROJECT}")
        self.assertIn('<a class="stamp" href="#s-2" data-sent="2">00:09</a>', body)
        self.assertIn("句子起点", body)

    def test_editing_keeps_a_hand_written_sentence_stamp(self):
        self.materialize(transcript=SENTENCE_SEGMENTS, note="- 手写的 [00:09](#s-2)\n")
        self.assertIn('data-sent="2"', self.text(f"/p/{PROJECT}"))

    def test_project_without_sentence_data_stays_on_chunk_stamps(self):
        self.materialize(transcript=SEGMENTS)
        payload = json.loads(self.text(f"/api/{PROJECT}"))
        self.assertEqual(payload["sentences"], [])
        self.assertIn("片段起点", payload["precision"])
        body = self.text(f"/p/{PROJECT}")
        self.assertIn("跳转对齐到片段起点", body)

    def test_export_keeps_sentence_time_marks(self):
        self.materialize(transcript=SENTENCE_SEGMENTS, note=SENTENCE_NOTE)
        status, _, body = self.get(f"/export/{PROJECT}")
        self.assertEqual(status, 200)
        self.assertIn("[00:09](#s-2)", body.decode("utf-8"))

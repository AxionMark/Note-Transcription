"""工单 #5 的验收：页面上改笔记 → 存盘 → 重开还在 → 导出还是同一份。"""

from __future__ import annotations

import json
import unittest
import urllib.parse
import urllib.request
from unittest import mock

from note_transcription import web_notes, workbench
from note_transcription.note import NOTE_FILE
from tests.note_edit_support import NoteEditTest, NOTE


class SaveTest(NoteEditTest):
    def test_saved_text_survives_a_reopen(self):
        edited = NOTE + "\n## 补一段\n\n- 手工加的 [01:00](#seg-3)\n"
        status, text = self.save(edited)
        self.assertEqual(status, 200, text)
        data = json.loads(text)
        self.assertEqual(data["saved"], len(edited))
        self.assertEqual(data["stamps"], 3)
        self.assertEqual(self.note(), edited)
        page = self.request(f"/p/{self.pid}")[1]
        self.assertIn("手工加的", page)
        self.assertIn('data-seg="3"', page)

    def test_the_generated_original_is_kept_once(self):
        # 笔记是花 key 的额度生成的，误清空得能翻回来
        self.assertEqual(json.loads(self.save("第一版改动")[1])["backup"], "note.orig.md")
        self.save("第二版改动")
        self.assertEqual(self.note(), "第二版改动")
        self.assertEqual((self.project.root / "note.orig.md").read_text(encoding="utf-8"), NOTE)

    def test_text_must_be_text(self):
        for payload, needle in [
            ({"text": 5}, "text 要是一段文本"),
            ({"text": None}, "text 要是一段文本"),
            ({}, "text 要是一段文本"),
        ]:
            status, reply = self.request(
                f"/save/{self.pid}",
                json.dumps(payload).encode("utf-8"),
                {"Content-Type": "application/json"},
            )
            self.assertEqual(status, 400, reply)
            self.assertIn(needle, reply)
            self.assertEqual(self.note(), NOTE)

    def test_body_must_be_a_json_object(self):
        self.assertEqual(self.request(f"/save/{self.pid}", b"not json")[0], 400)
        self.assertEqual(self.request(f"/save/{self.pid}", b"[1,2]")[0], 400)
        self.assertEqual(self.note(), NOTE)

    def test_an_oversized_note_is_refused_and_left_alone(self):
        with mock.patch.object(workbench, "MAX_NOTE", 64):
            status, reply = self.save("太" * 300)
        self.assertEqual(status, 413, reply)
        self.assertIn("笔记太长了", reply)
        self.assertEqual(self.note(), NOTE)
        self.assertFalse((self.project.root / "note.orig.md").is_file())

    def test_only_a_known_project_can_be_saved(self):
        self.assertEqual(self.request("/save/deadbeef0000", b'{"text":"x"}')[0], 404)
        self.assertEqual(self.request("/save/../../etc", b'{"text":"x"}')[0], 404)
        self.assertEqual(self.note(), NOTE)

    def test_html_from_the_model_stays_plain_text(self):
        status, reply = self.save("# 标题\n\n<script>alert(1)</script>\n")
        self.assertEqual(status, 200, reply)
        page = self.request(f"/p/{self.pid}")[1]
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;alert", page)


class ExportTest(NoteEditTest):
    def test_export_is_the_note_as_an_attachment(self):
        status, headers, body = self.fetch(f"/export/{self.pid}")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/markdown; charset=utf-8")
        self.assertEqual(body.decode("utf-8"), NOTE)
        shown = urllib.parse.quote("讲座.md")  # 导入时的文件名，中文走 RFC 5987
        self.assertIn('filename="note.md"', headers["Content-Disposition"])
        self.assertIn(f"filename*=UTF-8''{shown}", headers["Content-Disposition"])

    def test_export_follows_edits(self):
        self.save(NOTE + "\n改过的\n")
        self.assertEqual(self.fetch(f"/export/{self.pid}")[2].decode("utf-8"), NOTE + "\n改过的\n")

    def test_exported_bytes_equal_the_file_on_disk(self):
        self.save(NOTE.replace("要点甲", "要点甲改过"))
        status, headers, body = self.fetch(f"/export/{self.pid}")
        self.assertEqual(status, 200)
        self.assertEqual(body, (self.project.root / NOTE_FILE).read_bytes())
        self.assertEqual(int(headers["Content-Length"]), len(body))
        self.assertNotIn(b"\r\n", body)  # Windows 上文本写入会把换行改成 CRLF

    def test_two_stamp_generations_survive_save_export_reopen_without_renaming_source(self):
        base_note = "# 原标题\n\n- 句级 [00:03](#s-2)\n- 段级 [00:16](#seg-3)\n"
        self.project.write_text(NOTE_FILE, base_note)
        edited1 = "# 新笔记标题\n\n第一行说明\n换行第二行 **粗** 与 *斜*\n\n- 句级改 [00:03](#s-2)\n- 段级保留 [00:16](#seg-3)\n"
        status, reply = self.save(edited1)
        self.assertEqual(status, 200, reply)
        self.assertEqual((self.project.root / "note.md").read_text(encoding="utf-8"), edited1)
        self.assertEqual((self.project.root / "note.orig.md").read_text(encoding="utf-8"), base_note)

        edited2 = edited1.replace("换行第二行", "换行第二行再改")
        self.assertEqual(self.save(edited2)[0], 200)
        self.assertEqual((self.project.root / "note.orig.md").read_text(encoding="utf-8"), base_note, "第二次保存不应覆盖首次原稿备份")
        self.assertEqual(self.fetch(f"/export/{self.pid}")[2], (self.project.root / NOTE_FILE).read_bytes())

        page = self.request(f"/p/{self.pid}")[1]
        self.assertIn('id="save-status"', page)
        self.assertIn("<h1>新笔记标题</h1>", page)
        self.assertIn('href="#s-2" data-sent="2"', page)
        self.assertIn('href="#seg-3" data-seg="3"', page)
        self.assertIn("<strong>粗</strong>", page)
        self.assertIn("<em>斜</em>", page)
        self.assertIn("换行第二行再改", page)
        record = json.loads((self.project.root / "source.json").read_text(encoding="utf-8"))
        self.assertEqual(record["source"]["file_name"], self.video.name)
        self.assertEqual(web_notes.summarize(self.project)["name"], self.video.name)

    def test_a_project_without_a_note_says_what_to_run(self):
        (self.project.root / NOTE_FILE).unlink()
        status, reply = self.request(f"/export/{self.pid}")
        self.assertEqual(status, 404, reply)
        self.assertIn("nt note", reply)

    def test_export_rejects_anything_that_is_not_a_project_id(self):
        self.assertEqual(self.request("/export/deadbeef0000")[0], 404)
        self.assertEqual(self.request("/export/..%2F..%2Fetc")[0], 404)


class PageTest(NoteEditTest):
    def test_the_page_offers_editor_tools(self):
        page = self.request(f"/p/{self.pid}")[1]
        for handle in ('id="edit"', 'id="save"', 'id="copy"', 'id="editor"', 'id="editor-rich"', 'id="focus"', 'id="view"'):
            self.assertIn(handle, page)
        self.assertIn(f"/export/{self.pid}", page)
        self.assertIn("下载 Markdown", page)
        self.assertIn("[00:05](#seg-1)", page)  # 编辑框里是原始 Markdown
        self.assertIn("note.orig.md", page)
        for handle in ('id="format"', 'id="bold"', 'id="italic"'):
            self.assertIn(handle, page)

    def test_a_project_without_a_note_has_no_editor(self):
        (self.project.root / NOTE_FILE).unlink()
        page = self.request(f"/p/{self.pid}")[1]
        self.assertNotIn('id="edit"', page)
        self.assertNotIn('id="editor"', page)

    def test_summarize_carries_the_raw_markdown(self):
        self.assertEqual(web_notes.summarize(self.project)["note_source"], NOTE)

    def test_the_export_link_keeps_server_href_and_carries_expected_download_name(self):
        # href 保留 /export 作兜底；左键点击时由前端下载此刻草稿，文件名与服务端一致
        page = self.request(f"/p/{self.pid}")[1]
        self.assertIn(f'class="tools-export" href="/export/{self.pid}"', page)
        self.assertIn(f'class="header-export" href="/export/{self.pid}"', page)
        self.assertEqual(page.count('data-filename="讲座.md"'), 2)
        self.assertIn('data-filename="讲座.md">下载 Markdown</a>', page)


if __name__ == "__main__":
    unittest.main()


class EmptyGuidanceReadOnlyTest(NoteEditTest):
    def test_untranscribed_project_marks_note_absent_and_renders_no_tools(self):
        (self.project.root / NOTE_FILE).unlink()
        page = self.request(f"/p/{self.pid}")[1]
        self.assertIn('data-note-exists="0"', page)
        self.assertIn('class="empty"', page)
        self.assertNotIn('id="edit"', page)
        self.assertNotIn('tools-export', page)
        self.project.write_json("transcript.json", {"schema_version": 1, "segments": [{"index": 1, "start": 0, "end": 5, "text": "原句"}]})
        page_tr = self.request(f"/p/{self.pid}")[1]
        self.assertIn('data-note-exists="0"', page_tr)
        self.assertIn(i18n_empty_note(self), page_tr)
        self.assertNotIn('id="edit"', page_tr)

    def test_emptied_note_keeps_editor_tools_without_guidance_text(self):
        self.project.write_text(NOTE_FILE, "")
        page = self.request(f"/p/{self.pid}")[1]
        self.assertIn('data-note-exists="1"', page)
        self.assertIn('id="edit"', page)
        self.assertIn('<div id="view"><p><br></p></div>', page)
        self.assertNotIn("project.empty_note", page)


def i18n_empty_note(case):
    from note_transcription.i18n import t
    return t("project.empty_note", "zh").split("<code>")[0]

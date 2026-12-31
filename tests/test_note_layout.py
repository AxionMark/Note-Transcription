"""工单 #28：标题/摘要/分节展示层次不改原稿、不重复正文、回退标题不进 #view。"""

from __future__ import annotations

import re

from note_transcription import web_notes
from note_transcription.note import NOTE_FILE
from tests.note_edit_support import NOTE, NoteEditTest


def view_fragment(page: str) -> str:
    m = re.search(r'<div id="view">(.*)</div></section>', page, re.S)
    assert m, "#view block not found"
    return m.group(1)


class NoteLayoutTest(NoteEditTest):
    def test_view_keeps_multi_source_note_paragraphs_once_and_export_equals_disk(self):
        note = (
            "# 复杂结构标题\n\n"
            "首段一句话概括内容供识别。\n\n"
            "第二段普通正文，含 **粗体** 与 *斜体*，不应被吞进摘要或重复。\n\n"
            "## 分节一\n\n"
            "- 同一要点带两处来源 [00:05](#seg-1) 与句级 [00:03](#s-2) 还有 [00:05](#seg-1)\n\n"
            "末尾独立段落必须原样保留。\n"
        )
        self.project.write_text(NOTE_FILE, note)
        before_bytes = (self.project.root / NOTE_FILE).read_bytes()
        page = self.request(f"/p/{self.pid}")[1]
        frag = view_fragment(page)

        for text in ("首段一句话概括内容供识别。", "第二段普通正文，", "末尾独立段落必须原样保留。"):
            self.assertEqual(frag.count(text), 1, f"{text} 在 #view 里应恰好出现一次")
        self.assertEqual(frag.count('href="#seg-1"'), 2)
        self.assertEqual(frag.count('href="#s-2"'), 1)
        self.assertIn('<a class="stamp" href="#s-2" data-sent="2">00:03</a>', frag)
        self.assertIn('id="note-project-title"', page)
        self.assertNotIn('id="note-project-title"', frag, "回退项目名标题必须在 #view 外，不能进编辑序列化")

        self.assertEqual((self.project.root / NOTE_FILE).read_bytes(), before_bytes)
        self.assertEqual(self.fetch(f"/export/{self.pid}")[2], before_bytes)

    def test_markdown_html_stays_clean_for_storage_and_export_ignores_view(self):
        markup = web_notes.markdown_html("一句话概括。\n\n普通段落 [00:05](#seg-1)")
        self.assertIn("<p>一句话概括。</p>", markup)
        self.assertNotIn("note-summary", markup)
        status, headers, body = self.fetch(f"/export/{self.pid}")
        self.assertEqual(status, 200)
        self.assertEqual(body.decode("utf-8"), NOTE)

    def test_stylesheet_matches_approved_workbench_a_visual_contract(self):
        css = self.fetch("/static/style.css")[2].decode("utf-8")
        compact = re.sub(r"\s+", " ", css)

        self.assertIn("body { margin: 0; min-height: 100dvh; color: var(--ink); font: 14px/1.6", compact)
        self.assertIn("background: #fff", compact)
        self.assertIn("grid-template-columns: 46fr 54fr", css)
        self.assertIn(".split { display: grid; grid-template-columns: 46fr 54fr; gap: 24px; padding: 20px", compact)
        self.assertIn(".note { display: flex; flex-direction: column; min-width: 0; min-height: 0; overflow: hidden; border-left: 1px solid var(--line); padding-left: 20px", compact)
        self.assertIn(".note > #view { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; padding-right: 4px", compact)
        self.assertIn(":where(button, .tools-export, .header-export, .import-link) {", compact)
        self.assertIn("border: 1px solid var(--control-border); background: #fff; border-radius: var(--radius)", compact)
        self.assertIn(".tools button, .tools a { padding-inline: 10px", compact)
        self.assertIn("#view h1 { margin: 2px 0 12px; font-size: 20px", compact)
        self.assertIn("#view > h2 { margin: 20px 0 8px; font-size: 15px", compact)
        self.assertIn("#view a.stamp { position: relative; display: inline-flex", compact)
        self.assertIn("background: #e6f0fd", compact)
        self.assertIn("@media (max-width: 850px)", css)
        self.assertIn("grid-template-columns: minmax(0, 1fr)", css)

    def test_stylesheet_has_hierarchy_stamp_focus_and_bilingual_play_hints(self):
        css = self.fetch("/static/style.css")[2].decode("utf-8")
        self.assertIn(".note:not(:has(#view h1)) .note-project-title", css)
        self.assertIn("#view p.note-summary", css)
        self.assertIn("#view a.stamp:focus-visible", css)
        self.assertIn("点击播放", css)
        self.assertIn("Play from here", css)

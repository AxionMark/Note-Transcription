"""工单 #29：智能笔记 / 大纲标签与独立大纲面板结构。"""

from __future__ import annotations

from note_transcription.note import NOTE_FILE
from tests.note_edit_support import NoteEditTest


class NoteOutlineTest(NoteEditTest):
    def test_tabs_and_separate_hidden_outline_panel_without_inline_toc(self):
        self.project.write_text(NOTE_FILE, "# 标题\n\n## 唯一小节\n\n正文\n")
        zh = self.request(f"/p/{self.pid}")[1]
        self.assertIn('id="tab-note"', zh)
        self.assertIn('id="tab-outline"', zh)
        self.assertIn('id="outline-panel"', zh)
        self.assertIn('id="outline-panel" class="outline-panel" role="tabpanel" aria-labelledby="tab-outline" hidden', zh)
        self.assertIn('role="tablist"', zh)
        self.assertIn("智能笔记", zh)
        self.assertIn("大纲", zh)
        self.assertNotIn('class="toc"', zh)

        en = self.request(f"/p/{self.pid}", headers={"Cookie": "nt-lang=en"})[1]
        self.assertIn("Smart Notes", en)
        self.assertIn("Outline", en)
        self.assertNotIn("智能笔记", en)

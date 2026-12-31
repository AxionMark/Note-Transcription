"""工单 #31：选区浮动工具（加粗/斜体/清除格式）标记与清理后结构兼容。"""

from __future__ import annotations

from note_transcription import workbench
from note_transcription.note import NOTE_FILE
from tests.note_edit_support import NoteEditTest


class SelectionToolbarTest(NoteEditTest):
    def test_floating_toolbar_has_three_controls_and_explicit_hidden_css(self):
        zh = self.request(f"/p/{self.pid}")[1]
        self.assertIn('id="format" class="format-float" role="toolbar"', zh)
        self.assertIn('id="bold"', zh)
        self.assertIn('id="italic"', zh)
        self.assertIn('id="clear-format" type="button">清除格式</button>', zh)
        self.assertIn('aria-label="选中文字格式工具" hidden>', zh)
        en = self.request(f"/p/{self.pid}", headers={"Cookie": "nt-lang=en"})[1]
        self.assertIn('>Clear format</button>', en)
        css = (workbench.WEB_DIR / "style.css").read_text(encoding="utf-8")
        self.assertIn("#format[hidden] { display: none !important; }", css)
        self.assertIn("position: fixed;", css)

    def test_cleared_format_note_with_list_and_two_stamps_saves_and_exports_intact(self):
        original = "# 标题\n\n- **粗体词** 普通 [00:03](#s-2)\n- *斜体* 与 [00:16](#seg-3)\n"
        self.project.write_text(NOTE_FILE, original)
        cleared = "# 标题\n\n- 粗体词 普通 [00:03](#s-2)\n- *斜体* 与 [00:16](#seg-3)\n"
        status, _ = self.save(cleared)
        self.assertEqual(status, 200)
        self.assertEqual(self.fetch(f"/export/{self.pid}")[2].decode("utf-8"), cleared)
        page = self.request(f"/p/{self.pid}")[1]
        self.assertIn("粗体词 普通", page)
        self.assertIn('<a class="stamp" href="#s-2" data-sent="2">00:03</a>', page)
        self.assertIn('<a class="stamp" href="#seg-3" data-seg="3">00:16</a>', page)
        self.assertEqual((self.project.root / "note.orig.md").read_text(encoding="utf-8"), original)

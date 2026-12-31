"""工单 #30：/save 的 rev 单调防旧覆盖、无 rev 兼容、重试入口与状态文案。"""

from __future__ import annotations

import json

from note_transcription.note import NOTE_FILE
from tests.note_edit_support import NOTE, NoteEditTest


class AutosaveRevTest(NoteEditTest):
    def test_monotonic_rev_blocks_late_old_writes_and_keeps_original_backup(self):
        r1 = self.save("第二版内容 # 新标题 [00:05](#seg-1)\n", rev=100)
        self.assertEqual(r1[0], 200, r1[1])
        self.assertEqual(self.note(), "第二版内容 # 新标题 [00:05](#seg-1)\n")
        backup = (self.project.root / "note.orig.md").read_text(encoding="utf-8")
        self.assertEqual(backup, NOTE)

        status, raw = self.save("迟到的第一版旧内容 rev=99，绝不能覆盖新稿\n", rev=99)
        self.assertEqual(status, 200, raw)
        self.assertEqual(json.loads(raw).get("skipped"), "stale")
        self.assertEqual(self.note(), "第二版内容 # 新标题 [00:05](#seg-1)\n")
        self.assertEqual((self.project.root / "note.orig.md").read_text(encoding="utf-8"), NOTE)

        # 不带 rev 的旧客户端/测试请求仍然照常保存
        status, _ = self.save(NOTE + "手工无rev\n")
        self.assertEqual(status, 200)
        self.assertEqual(self.note(), NOTE + "手工无rev\n")
        self.assertEqual((self.project.root / "note.orig.md").read_text(encoding="utf-8"), NOTE)

    def test_save_status_and_retry_entry_render_in_both_languages(self):
        zh = self.request(f"/p/{self.pid}")[1]
        self.assertIn('id="save-status" class="save-status" role="status" aria-live="polite" hidden>', zh)
        self.assertIn('id="save-retry" class="retry-save" hidden>重试保存</button>', zh)
        en = self.request(f"/p/{self.pid}", headers={"Cookie": "nt-lang=en"})[1]
        self.assertIn(">Retry save</button>", en)


class BaseVersionConflictTest(NoteEditTest):
    def page_version(self) -> str:
        import re

        html = self.request(f"/p/{self.pid}")[1]
        match = re.search(r'data-note-version="([0-9a-f]+)"', html)
        self.assertIsNotNone(match, "笔记页应带正文版本号")
        return match.group(1)

    def test_second_window_stale_base_is_refused_and_first_save_survives_refresh(self):
        from note_transcription.web_notes import note_version

        v0 = self.page_version()
        text_a = NOTE + "\n窗口甲修改第一节 [00:05](#seg-1)\n"
        text_b = NOTE + "\n窗口乙修改第二节 [00:30](#seg-2)\n"

        s1, body1 = self.save(text_a, base=v0, rev=11)
        self.assertEqual(s1, 200, body1)
        v1 = json.loads(body1)["version"]
        self.assertEqual(v1, note_version(text_a))

        s2, body2 = self.save(text_b, base=v0, rev=99)
        self.assertEqual(s2, 409, body2)
        self.assertIn("另一个窗口", body2)
        self.assertEqual(self.note(), text_a, "冲突时磁盘必须保留第一个成功保存的正文")
        self.assertEqual((self.project.root / "note.orig.md").read_text(encoding="utf-8"), NOTE)
        self.assertIn("窗口甲修改第一节", self.request(f"/p/{self.pid}")[1])

    def test_swapped_save_order_also_protects_first_writer(self):
        v0 = self.page_version()
        text_b = NOTE + "\n乙先存\n"
        self.assertEqual(self.save(text_b, base=v0, rev=5)[0], 200)
        status, _ = self.save(NOTE + "\n甲后存旧稿\n", base=v0, rev=9999999999999)
        self.assertEqual(status, 409)
        self.assertEqual(self.note(), text_b)

    def test_single_window_continuous_saves_update_base_cleanly(self):
        v0 = self.page_version()
        s1, b1 = self.save(NOTE + "\n第一次\n", base=v0)
        self.assertEqual(s1, 200)
        v1 = json.loads(b1)["version"]
        s2, b2 = self.save(NOTE + "\n第二次\n", base=v1)
        self.assertEqual(s2, 200)
        self.assertEqual(self.note(), NOTE + "\n第二次\n")
        self.assertNotEqual(v1, json.loads(b2)["version"])


class ConflictUiRenderTest(NoteEditTest):
    def test_conflict_actions_and_confirm_dialog_render_in_both_languages(self):
        zh = self.request(f"/p/{self.pid}")[1]
        for needle in ('id="conflict-bar" class="conflict-bar" role="status" hidden>', 'id="conflict-copy"', 'id="conflict-download"', 'id="conflict-reload"', 'id="conflict-reload-dialog"', 'id="conflict-reload-cancel"', 'id="conflict-reload-confirm"'):
            self.assertIn(needle, zh)
        self.assertIn("舍弃本窗口当前未保存的草稿", zh)
        en = self.request(f"/p/{self.pid}", headers={"Cookie": "nt-lang=en"})[1]
        self.assertIn("Discard draft and reload", en)
        self.assertIn("Reload saved version", en)

    def test_conflict_ui_absent_without_note(self):
        (self.project.root / NOTE_FILE).unlink()
        page = self.request(f"/p/{self.pid}")[1]
        self.assertNotIn('id="conflict-bar"', page)
        self.assertNotIn('id="conflict-reload-dialog"', page)


class LanguageRestoreOrderTest(NoteEditTest):
    def test_restore_call_runs_after_editor_state_declarations(self):
        bundle = self.request("/static/app.js")[1]
        self.assertIn('restoreLanguageSwitch("nt-language-switch:" + id);', bundle)
        last_call = bundle.rfind('restoreLanguageSwitch("nt-language-switch:" + id);')
        self.assertGreater(last_call, bundle.index("let lastSavedMarkdown"))
        self.assertGreater(last_call, bundle.index("let saveConflict"))

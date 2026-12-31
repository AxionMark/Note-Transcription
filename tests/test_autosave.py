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

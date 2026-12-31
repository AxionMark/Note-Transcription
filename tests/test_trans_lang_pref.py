"""工单 #34：设置页与 CC 菜单共享默认翻译语言的页面结构与中英文案。"""

from __future__ import annotations

from tests.workbench_support import PROJECT, SEGMENTS, WorkbenchTest


class TransLangPrefStructureTest(WorkbenchTest):
    def test_settings_and_cc_controls_and_hints_present_in_both_languages(self):
        self.materialize(transcript=SEGMENTS, note="# 标题\n\n- 要点 [00:00](#seg-1)\n", playback=b"fake-playback")
        zh = self.get(f"/p/{PROJECT}")[2].decode("utf-8")
        self.assertIn('id="settings-trans-pref-card"', zh)
        self.assertIn('id="settings-trans-lang"', zh)
        self.assertIn('id="settings-trans-pref-status"', zh)
        self.assertIn("默认翻译语言", zh)
        self.assertIn("临时切换只影响当前视频", zh)
        self.assertIn("不保存任何译文", zh)
        self.assertIn('id="cc-save-default-lang"', zh)
        self.assertIn("将当前语言设为默认", zh)
        self.assertIn('id="cc-pref-status"', zh)

        en = self.get(f"/p/{PROJECT}", headers={"Cookie": "nt-lang=en"})[2].decode("utf-8")
        self.assertIn("Playback & subtitles", en)
        self.assertIn("Default caption language", en)
        self.assertIn("Set current language as default", en)
        self.assertIn("never any translations", en)
        self.assertNotIn("默认翻译语言", en)

    def test_settings_pref_card_present_even_without_playback_and_no_server_storage_written(self):
        self.materialize(transcript=SEGMENTS, note=None, playback=None)
        before_env = (self.project.root.parent.parent / ".env").read_bytes() if (self.project.root.parent.parent / ".env").exists() else None
        page = self.get(f"/p/{PROJECT}")[2].decode("utf-8")
        self.assertIn('id="settings-trans-lang"', page)
        self.assertNotIn('id="cc-save-default-lang"', page)
        env_file = self.project.root.parent.parent / ".env"
        after_env = env_file.read_bytes() if env_file.exists() else None
        self.assertEqual(after_env, before_env)

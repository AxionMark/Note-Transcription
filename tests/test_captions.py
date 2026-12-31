"""工单 #32：CC 按钮/菜单/字幕层结构与无转写时的引导。"""

from __future__ import annotations

from tests.workbench_support import PROJECT, SEGMENTS, WorkbenchTest


class CaptionStructureTest(WorkbenchTest):
    def test_cc_controls_render_with_playback_and_respect_language(self):
        self.materialize(transcript=SEGMENTS, note=None, playback=b"fake-playback")
        zh = self.get(f"/p/{PROJECT}")[2].decode("utf-8")
        for handle in ('id="cc-button"', 'id="cc-menu"', 'id="cc-original"', 'id="cc-close"', 'id="cc-subtitle"'):
            self.assertIn(handle, zh)
        self.assertIn('type="checkbox" id="cc-original">', zh)  # 有转写时未禁用
        self.assertIn('<p class="cc-hint" id="cc-no-transcript" hidden>', zh)
        self.assertIn("显示原文字幕", zh)
        self.assertIn("字幕菜单（CC）", zh)

        en = self.get(f"/p/{PROJECT}", headers={"Cookie": "nt-lang=en"})[2].decode("utf-8")
        self.assertIn("Show transcript captions", en)
        self.assertIn("Captions menu (CC)", en)
        self.assertIn("Close subtitle menu", en)
        self.assertIn("No transcript for this video yet.", en)

    def test_cc_absent_without_playback_and_hint_when_no_transcript(self):
        self.materialize(transcript=SEGMENTS, playback=None)
        missing_playback = self.get(f"/p/{PROJECT}")[2].decode("utf-8")
        self.assertNotIn('id="cc-button"', missing_playback)
        self.assertNotIn('id="player-bar"', missing_playback)

        self.materialize(transcript=None, note=None, playback=b"fake-playback")
        no_tr = self.get(f"/p/{PROJECT}")[2].decode("utf-8")
        self.assertIn('id="cc-button"', no_tr)
        self.assertIn('type="checkbox" id="cc-original" disabled>', no_tr)
        self.assertNotIn('class="cc-hint" id="cc-no-transcript" hidden', no_tr)
        self.assertIn("「转写」", no_tr)
        self.assertNotIn("风光摄影", no_tr)
        self.assertNotIn("Move left", no_tr)

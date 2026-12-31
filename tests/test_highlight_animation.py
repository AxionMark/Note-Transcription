"""正式版原文标记与时间戳反馈。"""

from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "note_transcription" / "web" / "app.js"
STYLE_CSS = ROOT / "note_transcription" / "web" / "style.css"
READER_CSS = STYLE_CSS.with_name("reader.css")


class HighlightAnimationTest(unittest.TestCase):
    def test_focus_playback_and_search_keep_separate_cues(self):
        css = STYLE_CSS.read_text(encoding="utf-8")
        self.assertRegex(css, r"#lines :focus-visible\s*\{[^}]*outline: 2px solid")
        self.assertRegex(css, r"#lines li\.on \.clock\s*\{[^}]*background:")
        self.assertRegex(css, r"#lines mark[^{]*\{[^}]*text-decoration: underline")
        self.assertRegex(css, r"#lines \.word\.on mark\s*\{[^}]*background: transparent")

    def test_timestamp_color_transition_requires_motion_preference(self):
        css = READER_CSS.read_text(encoding="utf-8")
        self.assertRegex(
            css,
            r"@media \(prefers-reduced-motion: no-preference\)\s*\{\s*"
            r"#view a\.stamp, \.clock\s*\{\s*transition: background-color 120ms",
        )

    def test_highlight_uses_formal_120ms_fade_without_experiment_gate(self):
        script = APP_JS.read_text(encoding="utf-8")
        css = STYLE_CSS.read_text(encoding="utf-8")

        self.assertNotIn("dataset.hl", script)
        self.assertNotIn('[data-hl="b"]', css)
        rule = re.search(r"#lines\s+li\.on\s*\{(?P<body>[^}]*)\}", css)
        self.assertIsNotNone(rule)
        self.assertRegex(rule.group("body"), r"transition:\s*background-color\s+120ms\s+ease-in\s*;")

    def test_reduced_motion_disables_highlight_transition(self):
        css = STYLE_CSS.read_text(encoding="utf-8")

        self.assertRegex(
            css,
            r"@media\s*\(prefers-reduced-motion:\s*reduce\)\s*\{\s*"
            r"#lines\s+li\.on\s*\{\s*transition:\s*none\s*;\s*\}\s*\}",
        )


if __name__ == "__main__":
    unittest.main()

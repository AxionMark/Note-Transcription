"""对照原文当前句高亮的正式动画约束。"""

from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "note_transcription" / "web" / "app.js"
STYLE_CSS = ROOT / "note_transcription" / "web" / "style.css"


class HighlightAnimationTest(unittest.TestCase):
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

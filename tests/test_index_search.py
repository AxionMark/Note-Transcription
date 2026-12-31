"""工单 #46：首页两个列表共用搜索词，可同时按笔记标题和原文件名匹配。"""

from note_transcription.note import NOTE_FILE
from tests.workbench_support import WorkbenchTest, PROJECT


class IndexSearchRenderTest(WorkbenchTest):
    def test_central_rows_carry_title_and_filename_keywords_and_no_match_hint(self):
        self.project.write_text(NOTE_FILE, "# 独特标题甲\n\n正文\n")
        zh = self.get("/", headers={"Cookie": "nt-lang=zh"})[2].decode("utf-8")
        self.assertIn('id="index-list"', zh)
        self.assertIn("data-keywords=", zh)
        self.assertIn("独特标题甲 讲座.mp4", zh)
        self.assertIn('id="index-no-match" hidden>没有匹配的笔记</p>', zh)
        self.assertIn('data-name="讲座.mp4"', zh)

        en = self.get("/", headers={"Cookie": "nt-lang=en"})[2].decode("utf-8")
        self.assertIn('id="index-no-match" hidden>No matching notes</p>', en)

    def test_bundle_exposes_shared_filter_hook(self):
        bundle = self.get("/static/app.js")[2].decode("utf-8")
        self.assertIn("filterIndexList(term);", bundle)
        self.assertIn("function filterIndexList(term)", bundle)

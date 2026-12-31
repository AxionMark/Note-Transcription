"""工单 #43：最近打开按实际访问先后排列只读项目，浏览列表不改顺序，重启保持。"""

import json
import re
import unittest
import urllib.request

from note_transcription import workbench
from note_transcription.storage import open_project
from tests import temp_dir
from tests.http_support import fetch, start_server, stop_server


class RecentOpenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = temp_dir(self, "nt-recent-")
        self.pids = []
        for i in range(7):
            src = self.tmp / f"视频{i}.mp4"
            src.write_text("x", encoding="utf-8")
            project = open_project(src, self.tmp)
            project.write_source({
                "schema_version": 1, "id": project.root.name,
                "created_at": f"2026-12-0{i + 1}T12:00:00",
                "source": {"path": str(src), "file_name": src.name},
                "media": {"duration_seconds": 10 + i}, "artifacts": {},
            })
            self.pids.append(project.root.name)
        self.start()
        self.addCleanup(self.stop)

    def start(self):
        self.server, self.thread = start_server(workbench.serve(self.tmp, 0))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def stop(self):
        stop_server(self.server, self.thread)

    def html(self, path: str, lang="zh") -> str:
        request = urllib.request.Request(self.base + path, headers={"Cookie": f"nt-lang={lang}"})
        status, _, body = fetch(request)
        self.assertEqual(status, 200)
        return body.decode()

    def main_content(self, view, lang="zh"):
        return self.html(f"/?view={view}", lang).split("<main", 1)[1].split("</main>", 1)[0]

    def ids(self, view="recent"):
        return re.findall(r'href="/p/([0-9a-f]{12})"', self.main_content(view))

    def test_views_have_distinct_titles_and_empty_history_points_to_all(self):
        for lang, recent, all_videos in (("zh", "最近打开", "全部视频"), ("en", "Recently opened", "All videos")):
            for view, title in (("recent", recent), ("all", all_videos)):
                page = self.html(f"/?view={view}", lang)
                self.assertIn(f"<h1>{title}</h1>", page)
                self.assertIn(f"<title>帧记 · {title}</title>", page)
            main = self.main_content("recent", lang)
            self.assertIn(f'<a href="/?view=all">{all_videos}</a>', main)
        self.assertEqual(self.ids(), [])
        self.html(f"/p/{self.pids[0]}")
        self.assertEqual(self.ids(), self.pids[:1])
        self.assertEqual(self.ids("all"), self.pids[::-1])
        self.assertIn("导入于 2026-12-07", self.main_content("all"))
        self.assertIn("Imported on 2026-12-07", self.main_content("all", "en"))

    def test_readonly_open_moves_to_top_capped_at_five_without_duplicates(self):
        for pid in self.pids + self.pids[:1]:
            self.html(f"/p/{pid}")
        expected = [self.pids[i] for i in (0, 6, 5, 4, 3)]
        self.assertEqual(self.ids(), expected)
        self.html("/")
        self.assertEqual(self.ids("all"), self.pids[::-1])
        self.assertEqual(self.ids(), expected)
        self.stop()
        self.start()
        self.assertEqual(self.ids(), expected)

    def test_recent_skips_missing_and_duplicate_records_before_limiting(self):
        ids = ["ffffffffffff", self.pids[0], *self.pids]
        (self.tmp / "recent.json").write_text(json.dumps(ids), encoding="utf-8")
        self.assertEqual(self.ids(), self.pids[:5])

    def test_sidebar_duration_belongs_to_its_video(self):
        page = self.html("/?view=all")
        for i in range(7):
            self.assertIn(f"<b>视频{i}.mp4</b><small>00:{10 + i}</small>", page)

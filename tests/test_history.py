"""工单 #17 验收：侧栏真实历史分组、标题回退、预览/占位、重启可找回、空库导入入口。"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from note_transcription import i18n, tools, workbench
from note_transcription.storage import open_project
from tests.http_support import start_server, stop_server


class HistorySidebarTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-history-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.running = list(self.start())
        self.addCleanup(self._stop_current)
        self.base = f"http://127.0.0.1:{self.running[0].server_address[1]}"

    def start(self):
        return start_server(workbench.make_handler(self.tmp))

    def _stop_current(self):
        if self.running:
            stop_server(*self.running)
            self.running = []

    def get(self, path: str, lang: str = "zh") -> tuple[int, dict, bytes]:
        base = f"http://127.0.0.1:{self.running[0].server_address[1]}"
        request = urllib.request.Request(base + path, headers={"Cookie": f"nt-lang={lang}"})
        try:
            with urllib.request.urlopen(request, timeout=15) as reply:
                return reply.status, dict(reply.headers), reply.read()
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, dict(exc.headers), exc.read()

    def text(self, path: str, lang: str = "zh") -> str:
        return self.get(path, lang)[2].decode("utf-8")

    def add_project(self, name: str, *, days_ago: int = 0, months_back: int = 0, note: str | None = None) -> str:
        source = self.tmp / f"{name}.mp4"
        source.write_text("fake source path marker", encoding="utf-8")
        project = open_project(source, self.tmp)
        project.root.mkdir(parents=True, exist_ok=True)
        now = datetime.now().astimezone()
        stamp = (now - timedelta(days=days_ago)).replace(tzinfo=None).astimezone()
        if months_back:
            month = now.month - months_back
            year = now.year + (month - 1) // 12
            month = (month - 1) % 12 + 1
            stamp = datetime(year, month, min(now.day, 15), 10, 0).astimezone()
        project.write_source(
            {
                "schema_version": 1,
                "id": project.root.name,
                "created_at": stamp.isoformat(timespec="seconds"),
                "source": {"path": str(source), "file_name": source.name},
                "media": {"duration_seconds": 75.0},
                "artifacts": {},
            }
        )
        if note is not None:
            project.write_text("note.md", note)
        return project.root.name

    def test_groups_by_real_local_date_and_keeps_older_months(self):
        now = datetime.now().astimezone()
        today_id = self.add_project("today", days_ago=0, note="# 今天标题\n")
        yesterday_id = self.add_project("yesterday", days_ago=1, note="无一级标题段落\n")
        self.add_project("week", days_ago=3)
        month_id = self.add_project("old", months_back=2)
        other_month_id = self.add_project("older", months_back=4)

        html = self.text("/")
        for label in ("今天", "昨天", "过去 7 天"):
            self.assertIn(f">{label}<", html)
        # 按真实月份标签验证（分别对两个月计算准确中文标签）
        expected_months = []
        for offset in (2, 4):
            m = now.month - offset
            y = now.year + (m - 1) // 12
            m = (m - 1) % 12 + 1
            expected_months.append(f"{y}年{m}月")
        for label in expected_months:
            self.assertIn(f">{label}<", html)
        self.assertIn(">今天标题</b>", html)
        self.assertIn(">yesterday.mp4</b>", html, "无一级标题时应回退到文件名")
        self.assertIn("01:15", html)
        self.assertEqual(html.count(' data-search="'), 5, "五个真实项目都应出现在侧栏")
        self.assertIn(f"/p/{today_id}", html)
        self.assertIn(f"/p/{yesterday_id}", html)
        self.assertIn(f"/p/{month_id}", html)
        self.assertIn(f"/p/{other_month_id}", html)

        en = self.text("/", "en")
        for label in ("Today", "Yesterday", "Past 7 days"):
            self.assertIn(f">{label}<", en)
        self.assertNotIn(">今天<", en)
        self.assertNotIn(">过去 7 天<", en)
        m = now.month - 2
        y = now.year + (m - 1) // 12
        m = (m - 1) % 12 + 1
        self.assertIn(f">{workbench.MONTH_SHORT_EN[m - 1]} {y}<", en)

    def test_selected_state_and_thumb_or_placeholder(self):
        without_play = self.add_project("no-thumb", days_ago=1, note="# 没有预览图\n")
        with_play_id = self.add_project("with-thumb", days_ago=0, note="# 有本地预览\n")
        project = open_project(self.tmp / "with-thumb.mp4", self.tmp)
        if tools.which("ffmpeg"):
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:duration=4:rate=10", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(project.root / "playback.mp4")],
                check=True,
            )

        page = self.text(f"/p/{without_play}")
        self.assertIn(f'href="/p/{without_play}" aria-current="page"', page)
        self.assertIn('class="history-item selected"', page)
        self.assertEqual(page.count('class="history-item selected"'), 1)
        self.assertIn('src="/thumb/' + with_play_id + '"', page)
        self.assertIn('class="thumb-fallback"', page)

        status, _, _ = self.get(f"/thumb/{without_play}")
        self.assertEqual(status, 404, "没有 playback.mp4 时不伪造封面，前端用占位块")
        status, _, _ = self.get("/thumb/not-a-project")
        self.assertEqual(status, 404)
        if tools.which("ffmpeg"):
            status, headers, body = self.get(f"/thumb/{with_play_id}")
            self.assertEqual(status, 200, body)
            self.assertEqual(headers["Content-Type"], "image/jpeg")
            self.assertTrue(body.startswith(b"\xff\xd8"), "应返回真实 JPEG 帧")
            self.assertTrue((project.root / "thumb.jpg").is_file())
            self.assertFalse((Path(workbench.__file__).parent.parent / "thumb.jpg").exists())

    def test_search_box_in_sidebar_on_both_pages_and_only_real_projects(self):
        self.add_project("one", note="# 侧栏甲\n")
        index = self.text("/")
        reader = self.text(f"/p/{list((self.tmp / 'videos').iterdir())[0].name}")
        for html in (index, reader):
            self.assertIn('id="history-query"', html)
            self.assertIn('class="history-scroll"', html)
        self.assertEqual(index.count('id="history-query"'), 1, "搜索框 id 在页面里唯一")

    def test_survives_server_restart(self):
        pid = self.add_project("persist", days_ago=15, note="# 重启后还在的笔记\n")
        before = self.text(f"/p/{pid}")
        self.assertIn("重启后还在的笔记", before)

        self._stop_current()
        self.running = list(self.start())
        after = self.text(f"/p/{pid}")
        self.assertIn(f'href="/p/{pid}" aria-current="page"', after)
        self.assertIn("重启后还在的笔记", after)
        self.assertIn(pid, self.text("/"))

    def test_empty_library_keeps_import_entry_and_no_demo_history(self):
        html = self.text("/")
        self.assertIn('class="import-link"', html)
        self.assertIn("导入视频", html)
        self.assertIn('id="drop"', html)
        self.assertIn("还没有历史笔记", html)
        self.assertNotIn('class="history-item', html)

        en = self.text("/", "en")
        self.assertIn("Import video", en)
        self.assertIn(i18n.t("sidebar.empty", "en"), en)
        self.assertNotIn("山谷晨光", en, "不得混入 demo 演示历史")


if __name__ == "__main__":
    unittest.main()

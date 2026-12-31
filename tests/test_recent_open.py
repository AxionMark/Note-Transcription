"""工单 #43：最近打开按实际访问先后排列只读项目，浏览列表不改顺序，重启保持。"""

import json
import os
import re
import time
from pathlib import Path

from note_transcription import workbench
from note_transcription.storage import open_project
from tests import temp_dir
from tests.http_support import fetch, start_server, stop_server
from unittest import TestCase


class RecentOpenTest(TestCase):
    def setUp(self):
        self.tmp = temp_dir(self, "nt-recent-")
        self.pids = []
        base_time = time.time() - 1000
        for i in range(7):
            src = self.tmp / f"视频{i}.mp4"
            src.write_text("x", encoding="utf-8")
            project = open_project(src, self.tmp)
            project.root.mkdir(parents=True)
            project.write_source({
                "schema_version": 1, "id": project.root.name,
                "created_at": "2026-12-01T08:00:00+00:00",
                "source": {"path": str(src), "file_name": src.name},
                "media": {"duration_seconds": 10.0}, "artifacts": {},
            })
            stamp = base_time + i * 10
            os.utime(project.root, (stamp, stamp))
            self.pids.append(project.root.name)
        self.server, self.thread = start_server(workbench.serve(self.tmp, 0))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.addCleanup(self._stop)

    def _stop(self):
        stop_server(self.server, self.thread)

    def html(self, path: str) -> str:
        import urllib.request
        with urllib.request.urlopen(self.base + path, timeout=10) as r:
            return r.read().decode("utf-8")

    def recent_ids(self) -> list[str]:
        page = self.html("/?view=recent")
        m = re.search(r'<ul class="list"[^>]*>(.*?)</ul>', page, re.S)
        return re.findall(r'href="/p/([0-9a-f]{12})"', m.group(1)) if m else []

    def test_readonly_open_moves_to_top_capped_at_five_without_duplicates(self):
        before = self.recent_ids()
        self.assertEqual(len(before), 5)

        # 仅浏览首页与全部视频不改变最近顺序
        self.html("/")
        self.html("/?view=all")
        self.assertEqual(self.recent_ids(), before)

        target = [p for p in self.pids if p not in before][0]
        self.html(f"/p/{target}")  # 只读打开，不修改
        after = self.recent_ids()
        self.assertEqual(after[0], target)
        self.assertEqual(len(after), 5)
        self.assertEqual(len(set(after)), len(after))
        self.assertIn(target, after)
        self.assertTrue(before[0] in after)

        # 连续重开不同项目再回到同一项目：顺序正确且无重复
        other = [p for p in self.pids if p != target][0]
        self.html(f"/p/{other}")
        self.html(f"/p/{target}")
        order2 = self.recent_ids()
        self.assertEqual(order2[:2], [target, other])
        self.assertEqual(len(set(order2)), len(order2))

        # 全部视频仍能访问完整 7 个项目
        all_page = self.html("/?view=all")
        for pid in self.pids:
            self.assertIn(f'href="/p/{pid}"', all_page)

        # 重启服务后顺序不变
        self._stop()
        self.server, self.thread = start_server(workbench.serve(self.tmp, 0))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.assertEqual(self.recent_ids(), order2)

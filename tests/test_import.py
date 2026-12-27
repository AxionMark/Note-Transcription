"""导入功能的验收测试：真实调用 CLI，只用 ffmpeg 生成素材。"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from note_transcription.cli import main
from note_transcription.storage import project_id


def make_video(target: Path) -> None:
    if shutil.which("ffmpeg") is None:
        raise unittest.SkipTest("本机没有 ffmpeg，无法生成测试视频")
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc=size=320x240:rate=15:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-c:v", "libx264", "-c:a", "aac", "-shortest", str(target),
        ],
        check=True,
    )


class ImportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-import-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data_dir = self.tmp / "data"
        self.video = self.tmp / "素材.mp4"
        make_video(self.video)

    def source(self) -> dict:
        projects = list((self.data_dir / "videos").iterdir())
        self.assertEqual(len(projects), 1, f"项目目录数量应为 1，实际 {[p.name for p in projects]}")
        return json.loads((projects[0] / "source.json").read_text(encoding="utf-8"))

    def test_record_roundtrip(self):
        code = main(["import", str(self.video), "--data-dir", str(self.data_dir)])
        self.assertEqual(code, 0)

        record = self.source()
        self.assertEqual(record["id"], project_id(self.video))
        self.assertEqual(record["source"]["path"], str(self.video))
        self.assertEqual(record["source"]["file_name"], "素材.mp4")
        self.assertEqual(record["source"]["size_bytes"], self.video.stat().st_size)
        self.assertTrue(record["media"]["has_audio"])
        self.assertEqual(record["media"]["width"], 320)
        self.assertEqual(record["media"]["height"], 240)
        self.assertAlmostEqual(record["media"]["duration_seconds"], 2.0, delta=0.5)

    def test_reimport_keeps_one_project(self):
        main(["import", str(self.video), "--data-dir", str(self.data_dir)])
        first = self.source()

        code = main(["import", str(self.video), "--data-dir", str(self.data_dir)])
        self.assertEqual(code, 0)
        second = self.source()

        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["created_at"], second["created_at"])

    def test_missing_path_writes_nothing(self):
        code = main(["import", str(self.tmp / "不存在.mp4"), "--data-dir", str(self.data_dir)])
        self.assertEqual(code, 2)
        self.assertFalse((self.data_dir / "videos").exists())

    def test_non_video_rejected(self):
        fake = self.tmp / "伪装.mp4"
        fake.write_text("这不是视频", encoding="utf-8")

        code = main(["import", str(fake), "--data-dir", str(self.data_dir)])
        self.assertEqual(code, 2)
        self.assertFalse((self.data_dir / "videos").exists())


if __name__ == "__main__":
    unittest.main()

"""doctor 的验收测试：真实环境能过、缺 ffmpeg 会说清楚、key 不脱敏不外泄。"""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from note_transcription.cli import main


def run_doctor(data_dir: Path) -> tuple[int, str]:
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(["doctor", "--data-dir", str(data_dir)])
    return code, out.getvalue() + err.getvalue()


class DoctorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="nt-doctor-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.environ = mock.patch.dict("os.environ", {}, clear=False)
        self.environ.start()
        self.addCleanup(self.environ.stop)
        import os

        os.environ.pop("GROQ_API_KEY", None)

    def test_ready_machine_passes(self):
        if shutil.which("ffmpeg") is None:
            self.skipTest("本机没有 ffmpeg，跳过正向用例")
        code, text = run_doctor(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("可以导入和转码", text)
        self.assertIn("ffmpeg", text)

    def test_missing_ffmpeg_is_actionable(self):
        with mock.patch("note_transcription.doctor.shutil.which", return_value=None):
            code, text = run_doctor(self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("不在 PATH 里", text)
        self.assertIn("安装 ffmpeg", text)

    def test_key_from_env_file_is_masked(self):
        secret = "本地测试用的假密钥-abcdef123456"
        (self.tmp / ".env").write_text(f"GROQ_API_KEY={secret}\n", encoding="utf-8")
        code, text = run_doctor(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("已配置", text)
        self.assertIn(str(self.tmp / ".env"), text)
        self.assertNotIn(secret, text)
        self.assertIn(secret[-4:], text)

    def test_key_from_environment_variable(self):
        import os

        os.environ["GROQ_API_KEY"] = "另一个本地测试假密钥-9999"
        code, text = run_doctor(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("来源 环境变量", text)

    def test_data_dir_unwritable_is_reported(self):
        blocked = self.tmp / "被占用的目录"
        blocked.write_text("我是文件，不是目录", encoding="utf-8")
        code, text = run_doctor(blocked)
        self.assertEqual(code, 1)
        self.assertIn("写不了", text)

    def test_project_count_matches_disk(self):
        project = self.tmp / "videos" / "abc123def456"
        project.mkdir(parents=True)
        (project / "source.json").write_text(json.dumps({"id": "abc123def456"}), encoding="utf-8")
        _, text = run_doctor(self.tmp)
        self.assertIn("已导入 1 个视频", text)


if __name__ == "__main__":
    unittest.main()

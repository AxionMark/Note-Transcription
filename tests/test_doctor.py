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
        import os

        for name in ("NT_ASR_API_KEY", "SILICONFLOW_API_KEY", "NT_ASR_BASE_URL", "NT_ASR_MODEL"):
            os.environ.pop(name, None)
        self.environ = mock.patch.dict("os.environ", {}, clear=False)
        self.environ.start()
        self.addCleanup(self.environ.stop)
        # 不把开发机仓库里的 .env 卷进用例。
        cwd = mock.patch("note_transcription.config.Path.cwd", return_value=self.tmp / "空目录")
        cwd.start()
        self.addCleanup(cwd.stop)

    def test_ready_machine_passes(self):
        if shutil.which("ffmpeg") is None:
            self.skipTest("本机没有 ffmpeg，跳过正向用例")
        code, text = run_doctor(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("可以导入和转码", text)
        self.assertIn("ffmpeg", text)

    def test_missing_ffmpeg_is_actionable(self):
        with mock.patch("note_transcription.tools.shutil.which", return_value=None):
            code, text = run_doctor(self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("PATH 和常见安装目录都没找到", text)
        self.assertIn("tools 子目录", text)
        self.assertIn("安装 ffmpeg", text)

    def test_key_from_env_file_is_masked(self):
        secret = "本地测试用的假密钥-abcdef123456"
        (self.tmp / ".env").write_text(f"NT_ASR_API_KEY={secret}\n", encoding="utf-8")
        code, text = run_doctor(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("已配置", text)
        self.assertIn(str(self.tmp / ".env"), text)
        self.assertNotIn(secret, text)
        self.assertIn(secret[-4:], text)

    def test_key_from_environment_variable(self):
        import os

        os.environ["SILICONFLOW_API_KEY"] = "另一个本地测试假密钥-9999"
        code, text = run_doctor(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("来源 环境变量（SILICONFLOW_API_KEY）", text)

    def test_default_provider_is_reachable_from_china(self):
        _, text = run_doctor(self.tmp)
        self.assertIn("硅基流动", text)
        self.assertIn("FunAudioLLM/SenseVoiceSmall", text)
        self.assertIn("https://api.siliconflow.cn/v1", text)
        self.assertIn("50 MB", text)

    def test_provider_can_be_swapped_by_config(self):
        env = "NT_ASR_BASE_URL=https://asr.example.com/v1/\nNT_ASR_MODEL=Some/Whisper-Large\n"
        (self.tmp / ".env").write_text(env, encoding="utf-8")
        code, text = run_doctor(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("https://asr.example.com/v1", text)
        self.assertIn("Some/Whisper-Large", text)
        self.assertIn("自定义服务", text)
        self.assertIn("25 MB", text)
        self.assertNotIn("api.siliconflow.cn", text)

    def test_invalid_base_url_only_blocks_transcribe(self):
        import os

        os.environ["NT_ASR_BASE_URL"] = "api.example.com/v1"
        code, text = run_doctor(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("接口地址不合法", text)
        self.assertIn("转写还差", text)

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

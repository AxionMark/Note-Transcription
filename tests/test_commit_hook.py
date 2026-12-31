"""用临时仓库验证提交时检查的是暂存内容。"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("git"), "需要 Git 才能验证提交钩子")
class CommitHookTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q")

    def git(self, *args, check=True):
        hooks = Path(__file__).resolve().parents[1] / ".githooks"
        return subprocess.run(
            ["git", "-c", f"core.hooksPath={hooks.as_posix()}", "-c", "user.name=Test",
             "-c", "user.email=test@example.invalid", "-c", "commit.gpgSign=false", *args],
            cwd=self.root, capture_output=True, check=check,
            env={k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")},
        )

    def test_forced_add_cannot_publish_local_files(self):
        for name in (".env.local", "clip.MP4", "credentials.json", "client.pem", "preview.generated.PNG"):
            (self.root / name).write_bytes(b"fixture")
        self.git("add", "-f", ".")
        blocked = self.git("commit", "-m", "private files", check=False)
        self.assertNotEqual(blocked.returncode, 0)
        for file in self.root.iterdir():
            if file.is_file():
                self.assertIn(file.name.encode(), blocked.stderr)

    def test_staged_size_limit_and_split(self):
        source = self.root / "测试 file.py"
        source.write_bytes(b"x" * 20_001)
        self.git("add", ".")
        source.write_bytes(b"x" * 20_000)
        blocked = self.git("commit", "-m", "large", check=False)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn(b"20,001", blocked.stderr)

        (self.root / "part.py").write_bytes(b"x")
        (self.root / "pnpm-lock.yaml").write_bytes(b"x" * 20_001)
        (self.root / ".env.example").write_text("NT_ASR_API_KEY=")
        self.git("add", "-f", ".")
        self.git("commit", "-m", "split")

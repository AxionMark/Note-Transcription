"""用临时仓库验证提交时检查的是暂存内容。"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("git"), "需要 Git 才能验证提交钩子")
class CommitHookTest(unittest.TestCase):
    def test_staged_size_limit_and_split(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            hooks = Path(__file__).resolve().parents[1] / ".githooks"

            def git(*args, check=True):
                return subprocess.run(
                    ["git", "-c", f"core.hooksPath={hooks.as_posix()}", "-c", "user.name=Test",
                     "-c", "user.email=test@example.invalid", "-c", "commit.gpgSign=false", *args],
                    cwd=root, capture_output=True, check=check,
                )

            git("init", "-q")
            source = root / "测试 file.py"
            source.write_bytes(b"x" * 20_001)
            git("add", ".")
            source.write_bytes(b"x" * 20_000)
            blocked = git("commit", "-m", "large", check=False)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn(b"20,001", blocked.stderr)

            (root / "part.py").write_bytes(b"x")
            (root / "pnpm-lock.yaml").write_bytes(b"x" * 20_001)
            git("add", ".")
            git("commit", "-m", "split")

"""打包配置不会把用户数据带进安装包（工单 #9 验收第 5 条）。

媒体、密钥和测试数据都住在数据目录里，正常情况下压根进不了构建产物；
这里盯的是配置写错的那次：datas 多塞一个目录、[Files] 指到仓库根，
包就会悄悄带上别人的视频和 .env。
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
WINDOWS = PACKAGING / "windows"
SPEC = WINDOWS / "desktop.spec"
ISS = WINDOWS / "installer.iss"
ENTRY = WINDOWS / "entry.py"

MEDIA_SUFFIXES = {
    ".mp4", ".mkv", ".mov", ".webm", ".avi", ".ts", ".mpg", ".flv", ".wmv",
    ".m4a", ".mp3", ".wav", ".png", ".jpg", ".jpeg", ".webp", ".gif",
}
PROJECT_FILES = {"source.json", "transcript.json", "note.md", "desktop.json", ".env"}
# 只盯「名字 = 真值」这种写法，文档里提一句变量名不算泄密。
SECRET_IN_TEXT = re.compile(
    rb"sk-[A-Za-z0-9]{16,}"
    rb"|(?:NT_ASR_API_KEY|NT_LLM_API_KEY|SILICONFLOW_API_KEY|ANTHROPIC_API_KEY)\s*=\s*[A-Za-z0-9\-]{12,}"
)


class PackagingSourceTest(unittest.TestCase):
    def test_packaging_tree_has_no_user_data(self):
        for path in sorted(PACKAGING.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            self.assertNotIn(path.suffix.lower(), MEDIA_SUFFIXES, str(path))
            self.assertNotIn(path.name, PROJECT_FILES, str(path))
            if path.suffix.lower() in {".md", ".ps1", ".iss", ".py", ".spec", ".txt"}:
                self.assertIsNone(SECRET_IN_TEXT.search(path.read_bytes()), str(path))

    def test_spec_only_ships_the_web_assets(self):
        spec = SPEC.read_text(encoding="utf-8")
        datas = re.findall(r"datas=\[(.*?)\]", spec, re.S)
        self.assertEqual(len(datas), 1, spec)
        self.assertIn('(str(ROOT / "note_transcription" / "web"), "note_transcription/web")', datas[0])
        self.assertNotIn("*", datas[0])
        self.assertIn("console=False", spec)

    def test_installer_sources_only_the_frozen_tree(self):
        iss = ISS.read_text(encoding="utf-8-sig")
        files = iss.split("[Files]", 1)[1].split("[", 1)[0]
        sources = re.findall(r'^Source:\s*"([^"]+)"', files, re.M)
        self.assertEqual(len(sources), 1, files)
        self.assertIn("DistDir", sources[0])
        for banned in ("..\\..\\*", ".env", "tests", "note_transcription", "demo", "examples"):
            self.assertNotIn(banned, sources[0], sources[0])
        # 卸载不能顺手删掉用户的项目
        self.assertNotIn("[UninstallDelete]", iss)

    def test_version_comes_from_the_package(self):
        self.assertIn("note_transcription\\__init__.py", (WINDOWS / "build.ps1").read_text(encoding="utf-8-sig"))
        self.assertIn("MyAppVersion", ISS.read_text(encoding="utf-8-sig"))

    def test_entry_does_not_bundle_the_cli(self):
        entry = ENTRY.read_text(encoding="utf-8")
        self.assertIn("desktop", entry)
        self.assertNotIn("workbench.serve", entry)


class BuildOutputTest(unittest.TestCase):
    def test_frozen_tree_carries_no_user_data(self):
        dist = ROOT / "build" / "dist"
        if not dist.is_dir():
            self.skipTest("还没构建，先跑 packaging\\windows\\build.ps1")
        offenders: list[str] = []
        for path in dist.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() in MEDIA_SUFFIXES or path.name in PROJECT_FILES:
                offenders.append(str(path.relative_to(dist)))
            elif path.suffix.lower() in {".py", ".js", ".json", ".txt", ".css"}:
                if SECRET_IN_TEXT.search(path.read_bytes()):
                    offenders.append(f"{path.relative_to(dist)} 里有可疑密钥")
        self.assertEqual(offenders, [])

    def test_build_output_stays_out_of_git(self):
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("build/", ignored)
        self.assertIn("dist/", ignored)


if __name__ == "__main__":
    unittest.main()

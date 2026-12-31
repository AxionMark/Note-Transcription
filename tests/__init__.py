import tempfile
from pathlib import Path
from unittest import TestCase


def temp_dir(case: TestCase, prefix: str) -> Path:
    folder = tempfile.TemporaryDirectory(prefix=prefix)
    case.addCleanup(folder.cleanup)
    # Windows 的 TEMP 可能是 8.3 短路径，测试与 CLI 必须用相同的绝对路径计算项目编号。
    return Path(folder.name).resolve()

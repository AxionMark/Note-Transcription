"""隔离本机的服务配置，失败的 setUp 也会恢复环境。"""

import os
from pathlib import Path
from unittest import TestCase, mock


def isolate_providers(case: TestCase, cwd: Path, **settings: str) -> None:
    # Windows 还原整个环境会丢失空值变量，导致后续 Git 子进程配置不完整。
    def take_settings():
        return {
            key: os.environ.pop(key)
            for key in list(os.environ)
            if key.startswith(("NT_ASR_", "NT_LLM_")) or key in ("SILICONFLOW_API_KEY", "ANTHROPIC_API_KEY")
        }

    original = take_settings()
    case.addCleanup(os.environ.update, original)
    case.addCleanup(take_settings)
    os.environ.update(settings)
    directory = mock.patch("note_transcription.config.Path.cwd", return_value=cwd)
    directory.start()
    case.addCleanup(directory.stop)

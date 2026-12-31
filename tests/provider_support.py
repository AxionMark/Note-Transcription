"""隔离本机的服务配置，失败的 setUp 也会恢复环境。"""

import os
from pathlib import Path
from unittest import TestCase, mock


def isolate_providers(case: TestCase, cwd: Path, **settings: str) -> None:
    env = mock.patch.dict(os.environ)
    env.start()
    case.addCleanup(env.stop)
    for name in list(os.environ):
        if name.startswith(("NT_ASR_", "NT_LLM_")) or name in ("SILICONFLOW_API_KEY", "ANTHROPIC_API_KEY"):
            del os.environ[name]
    os.environ.update(settings)
    directory = mock.patch("note_transcription.config.Path.cwd", return_value=cwd)
    directory.start()
    case.addCleanup(directory.stop)

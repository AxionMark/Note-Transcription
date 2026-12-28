"""API key 读取：环境变量优先，其次本地 .env 文件。"""

from __future__ import annotations

import os
from pathlib import Path

KEY_NAME = "GROQ_API_KEY"


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value:
            values[name.strip()] = value
    return values


def find_api_key(base_dir: Path, cwd: Path | None = None) -> tuple[str | None, str]:
    """返回 key 和它来自哪里，找不到时 value 为 None。"""
    from_environ = os.environ.get(KEY_NAME)
    if from_environ:
        return from_environ, "环境变量"

    for folder in (cwd or Path.cwd(), base_dir):
        env_file = folder / ".env"
        if env_file.is_file():
            value = read_env_file(env_file).get(KEY_NAME)
            if value:
                return value, str(env_file)
    return None, ""


def describe_key(value: str) -> str:
    if len(value) <= 8:
        return f"已配置（长度 {len(value)}）"
    return f"已配置（末 4 位 {value[-4:]}）"

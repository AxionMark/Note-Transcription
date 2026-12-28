"""工作台后台任务：把命令行已经跑通的那条流水线搬进浏览器。见工单 #3。

这里刻意调用 cli.main 而不是自己重排一遍流程：产物登记、缺 key 的提示、
--force 的取舍都只有一份实现，页面报错和用户敲命令报错是同一句话。
代价是进度靠转发标准输出拿到，等真要细粒度回调时再抽 pipeline 层。
"""

from __future__ import annotations

import contextlib
import io
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .storage import project_id

STEPS = ("import", "prepare", "transcribe", "note")
PAGE_STEPS = ("prepare", "transcribe", "note")  # import 由上传自己带上，不给按钮
FORCEABLE = {"prepare", "transcribe", "note"}
MAX_BODY = 4096


class JobError(Exception):
    """任务没能启动，原因直接给用户看。"""


@dataclass
class Job:
    id: str
    project_id: str
    steps: tuple[str, ...] | str
    stage: str = "排队中"
    lines: list[str] = field(default_factory=list)
    status: str = "running"
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    exit_code: int | None = None

    def __post_init__(self) -> None:
        if isinstance(self.steps, str):
            self.steps = (self.steps,)

    @property
    def step(self) -> str:
        return " → ".join(self.steps)

    @property
    def detail(self) -> str:
        for line in reversed(self.lines):
            if line.strip():
                return line.strip()[-90:]
        return self.stage

    def snapshot(self) -> dict:
        return {
            "job": self.id,
            "project": self.project_id,
            "step": self.step,
            "stage": self.stage,
            "detail": self.detail,
            "status": self.status,
            "seconds": round((self.finished_at or time.time()) - self.started_at, 1),
            "exit_code": self.exit_code,
            "log": self.lines[-14:],
        }


class Tee(io.TextIOBase):
    """把 CLI 写出的每一行挂到任务上，重复的进度行只留最后一条。

    阶段名只走「排队中 / 运行中 / 完成 / 失败」四档，具体在做什么看最后一行，
    免得把「API key 已配置（末 4 位 …）」这类抬头截断成看不懂的标题。
    """

    def __init__(self, job: Job) -> None:
        self.job = job

    def write(self, text: str) -> int:
        for piece in text.replace("\r", "\n").split("\n"):
            piece = piece.strip()
            if not piece or (self.job.lines and self.job.lines[-1] == piece):
                continue
            self.job.lines.append(piece)
            self.job.stage = "运行中"
        return len(text)

    def flush(self) -> None:
        pass


class Registry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._gate = threading.Lock()
        self._jobs: dict[str, Job] = {}

    def start(self, video_path, base_dir, steps, force: bool = False) -> Job:
        from . import cli  # 延迟导入：cli 已经导入了 workbench

        steps = (steps,) if isinstance(steps, str) else tuple(steps)
        unknown = [step for step in steps if step not in STEPS]
        if unknown:
            raise JobError(f"不认识的步骤 {unknown[0]}，可选：{'、'.join(STEPS)}")
        video = Path(video_path)
        job = Job(uuid.uuid4().hex[:8], project_id(video), steps)
        with self._lock:
            busy = next(
                (j for j in self._jobs.values() if j.status == "running" and j.project_id == job.project_id),
                None,
            )
            if busy:
                raise JobError(f"这个项目已经有一个 {busy.step} 在跑，等它结束再试。")
            self._jobs[job.id] = job
        thread = threading.Thread(target=self._run, args=(job, cli, video_path, base_dir, force), daemon=True)
        thread.start()
        return job

    def _run(self, job: Job, cli, video_path, base_dir, force: bool) -> None:
        tee = Tee(job)
        # redirect_stdout 是进程级的：两个任务同时跑会把日志灌进对方的任务里，
        # 所以一次只让一条流水线占用标准输出，后来的停在「排队中」。
        with self._gate:
            try:
                with contextlib.redirect_stdout(tee), contextlib.redirect_stderr(tee):
                    code = 0
                    for step in job.steps:
                        args = [step, str(video_path), "--data-dir", str(base_dir)]
                        if force and step in FORCEABLE:
                            args.append("--force")
                        code = cli.main(args)
                        if code:
                            break
                    job.exit_code = code
                job.status = "done" if job.exit_code == 0 else "failed"
                job.stage = "完成" if job.status == "done" else "失败"
            except Exception as exc:  # 后台线程里抛出去就没人接住了
                job.lines.append(f"未预期的错误：{exc}")
                job.status = "failed"
                job.stage = "失败"
            finally:
                job.finished_at = time.time()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def running(self, project_id: str) -> Job | None:
        with self._lock:
            return next(
                (j for j in self._jobs.values() if j.status == "running" and j.project_id == project_id),
                None,
            )

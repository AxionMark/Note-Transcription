"""工作台后台任务与进度。"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import pipeline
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


    def report(self, message: str) -> None:
        for line in message.splitlines():
            line = line.strip()
            if not line or (self.lines and self.lines[-1] == line):
                continue
            self.lines.append(line)
            self.stage = "运行中"


class Registry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._gate = threading.Lock()
        self._jobs: dict[str, Job] = {}

    def start(self, video_path, base_dir, steps, force: bool = False) -> Job:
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
        thread = threading.Thread(target=self._run, args=(job, video, base_dir, force), daemon=True)
        thread.start()
        return job

    def _run(self, job: Job, video: Path, base_dir: Path, force: bool) -> None:
        with self._gate:
            try:
                for step in job.steps:
                    pipeline.run(step, video, base_dir, job.report, force=force and step in FORCEABLE)
                job.exit_code = 0
                job.stage = "完成"
            except pipeline.UserError as exc:
                job.report(f"错误：{exc}")
                job.exit_code = 2
                job.stage = "失败"
            except Exception as exc:  # 后台线程里抛出去就没人接住了
                job.lines.append(f"未预期的错误：{exc}")
                job.stage = "失败"
            finally:
                job.finished_at = time.time()
                job.status = "done" if job.exit_code == 0 else "failed"

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def running(self, project_id: str) -> Job | None:
        with self._lock:
            return next(
                (j for j in self._jobs.values() if j.status == "running" and j.project_id == project_id),
                None,
            )

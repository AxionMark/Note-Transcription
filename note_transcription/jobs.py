"""工作台后台任务与进度。"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import pipeline
from .i18n import DEFAULT, t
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
    stage: str = ""
    lines: list[str] = field(default_factory=list)
    status: str = "running"
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    exit_code: int | None = None
    lang: str = DEFAULT
    force: bool = False
    current_step: str = ""
    error_kind: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.steps, str):
            self.steps = (self.steps,)
        # 语言在任务建立时就定下：进度面板中途换界面语言不该把一半中文一半英文拼在一起。
        self.stage = self.stage or t("job.queued", self.lang)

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
            "force": self.force,
            "current_step": self.current_step,
            "error_kind": self.error_kind,
        }


    def report(self, message: str) -> None:
        for line in message.splitlines():
            line = line.strip()
            if not line or (self.lines and self.lines[-1] == line):
                continue
            self.lines.append(line)
            self.stage = t("job.running", self.lang)


class Registry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._gate = threading.Lock()
        self._jobs: dict[str, Job] = {}

    def start(self, video_path, base_dir, steps, force: bool = False, lang: str = DEFAULT) -> Job:
        steps = (steps,) if isinstance(steps, str) else tuple(steps)
        unknown = [step for step in steps if step not in STEPS]
        if unknown:
            raise JobError(t("job.unknown_step", lang, step=unknown[0], steps=t("list.sep", lang).join(STEPS)))
        video = Path(video_path)
        job = Job(uuid.uuid4().hex[:8], project_id(video), steps, lang=lang, force=force)
        with self._lock:
            busy = next(
                (j for j in self._jobs.values() if j.status == "running" and j.project_id == job.project_id),
                None,
            )
            if busy:
                raise JobError(t("job.busy", lang, step=busy.step))
            self._jobs[job.id] = job
        thread = threading.Thread(target=self._run, args=(job, video, base_dir, force), daemon=True)
        thread.start()
        return job

    def _run(self, job: Job, video: Path, base_dir: Path, force: bool) -> None:
        with self._gate:
            try:
                for step in job.steps:
                    job.current_step = step
                    pipeline.run(
                        step, video, base_dir, job.report, force=force and step in FORCEABLE, lang=job.lang
                    )
                job.exit_code = 0
                job.stage = t("job.done", job.lang)
            except pipeline.UserError as exc:
                job.error_kind = exc.kind
                job.report(t("job.error_prefix", job.lang, text=exc))
                job.exit_code = 2
                job.stage = t("job.failed", job.lang)
            except Exception as exc:  # 后台线程里抛出去就没人接住了
                job.lines.append(t("job.unexpected", job.lang, exc=exc))
                job.stage = t("job.failed", job.lang)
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

    def latest(self, project_id: str) -> Job | None:
        with self._lock:
            return next(
                (j for j in reversed(list(self._jobs.values())) if j.project_id == project_id),
                None,
            )

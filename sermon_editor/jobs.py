"""Background jobs: progress, remaining time and cancellation."""

from __future__ import annotations

import queue
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field


class Cancelled(Exception):
    """The user stopped the job."""


class Progress:
    """A task reports to this object. A cancelled job stops at its next report.

    `stages` gives the name and the approximate share of the time of each stage.
    """

    def __init__(self, stages: dict[str, float] | None = None,
                 report: Callable[[str, float], None] | None = None):
        self._stages = stages or {}
        self._report = report
        self._stop = threading.Event()
        self._stage = ""

    def plan(self, stages: dict[str, float]) -> None:
        """Set the stages when the work is known. Saved stages are not in the list."""
        self._stages = stages

    def cancel(self) -> None:
        self._stop.set()

    def check(self) -> None:
        if self._stop.is_set():
            raise Cancelled("The job was cancelled.")

    def beside(self) -> Progress:
        """Progress for work at the same time as the main stage. It stops together with this job."""
        other = Progress(report=lambda _, part: setattr(other, "part", part))
        other.plan({"": 1.0})
        other._stop, other.part = self._stop, 0.0
        return other

    def start(self, stage: str) -> None:
        self._stage = stage
        self.update(0.0)

    def update(self, part: float) -> None:
        """`part` is the completed part of the current stage, from 0 to 1."""
        self.check()
        if not self._report:
            return
        done = 0.0
        for name, share in self._stages.items():
            if name == self._stage:
                done += share * min(1.0, max(0.0, part))
                break
            done += share
        self._report(self._stage, done / (sum(self._stages.values()) or 1.0))


@dataclass
class Job:
    kind: str
    work: Callable[[Progress], object] = field(repr=False)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    state: str = "queued"           # queued, running, done, failed or cancelled
    stage: str = ""
    fraction: float = 0.0
    error: str = ""
    result: object = None
    started: float | None = None
    progress: Progress = field(init=False, repr=False)
    finished: threading.Event = field(default_factory=threading.Event, repr=False)

    def __post_init__(self) -> None:
        self.progress = Progress(report=self._update)

    def _update(self, stage: str, fraction: float) -> None:
        self.stage = stage
        self.fraction = max(self.fraction, fraction)    # the bar must not go back

    @property
    def remaining(self) -> float | None:
        """Estimated seconds. None until there is sufficient data."""
        if self.state != "running" or self.started is None or self.fraction < 0.03:
            return None
        return (time.monotonic() - self.started) * (1 - self.fraction) / self.fraction

    def status(self) -> dict:
        left = self.remaining
        return {"id": self.id, "kind": self.kind, "state": self.state, "stage": self.stage,
                "fraction": round(self.fraction, 3), "remaining": None if left is None else round(left),
                "error": self.error}


class JobRunner:
    """Do one job at a time, because each job uses all of the computer."""

    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self._queue: queue.Queue[Job] = queue.Queue()
        threading.Thread(target=self._loop, daemon=True, name="jobs").start()

    def add(self, kind: str, work: Callable[[Progress], object]) -> Job:
        job = Job(kind, work)
        self.jobs[job.id] = job
        self._queue.put(job)
        return job

    def cancel(self, job_id: str) -> None:
        self.jobs[job_id].progress.cancel()

    def _loop(self) -> None:
        while True:
            job = self._queue.get()
            try:
                job.progress.check()
                job.started = time.monotonic()
                job.state = "running"
                job.result = job.work(job.progress)
                job.fraction, job.state = 1.0, "done"
            except Cancelled:
                job.state = "cancelled"
            except Exception as error:      # a failed job must not stop the next job
                job.error, job.state = str(error) or type(error).__name__, "failed"
            finally:
                job.finished.set()

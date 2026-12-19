"""작업 상태와 이벤트 저장소. 지금은 메모리에 두며, 요청 처리 코드는 이 클래스의 메서드로만 읽고 쓴다.

나중에 파일이나 DB로 바꿀 때 `JobStore`와 같은 메서드를 가진 클래스로 갈아 끼운다.
작업마다 잠금이 하나씩 있고, 그 작업의 상태·중단 표시·이벤트는 그 잠금 안에서만 바꾼다.
키는 여기에 두지 않는다(`engine.Secrets`는 실행 함수만 들고 있는다).
"""

import secrets
import threading
from dataclasses import dataclass, field
from pathlib import Path

from parser_router.server.engine import SearchSpec

QUEUED, RUNNING, STOPPING, STOPPED, FINISHED, FAILED = "queued", "running", "stopping", "stopped", "finished", "failed"
ACTIVE = (QUEUED, RUNNING, STOPPING)  # 아직 끝나지 않은 상태. 저장 폴더를 쓰고 있을 수 있다


class JobNotFound(KeyError):
    pass


@dataclass
class _Job:
    job_id: str
    upload_id: str
    spec: SearchSpec
    store_dir: Path
    status: str = QUEUED
    error: str | None = None
    result: dict | None = None
    stop_requested: bool = False
    events: list[dict] = field(default_factory=list)
    progress: dict = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)


@dataclass(frozen=True)
class JobView:
    """읽기 전용 복사본. 잠금 밖에서 안전하게 쓴다."""

    job_id: str
    upload_id: str
    spec: SearchSpec
    store_dir: Path
    status: str
    error: str | None
    result: dict | None
    progress: dict
    events: list[dict]
    next_after: int


class JobStore:
    def __init__(self, data_dir: Path):
        self._jobs_dir = data_dir / "jobs"
        self._jobs: dict[str, _Job] = {}
        self._registry_lock = threading.Lock()

    def create(self, upload_id: str, spec: SearchSpec) -> str:
        job_id = "j_" + secrets.token_hex(16)  # 128비트
        store_dir = self._jobs_dir / job_id  # 작업마다 저장 폴더를 나눈다
        with self._registry_lock:
            self._jobs[job_id] = _Job(job_id, upload_id, spec, store_dir)
        return job_id

    def _get(self, job_id: str) -> _Job:
        with self._registry_lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise JobNotFound(job_id)
        return job

    def view(self, job_id: str, after: int = 0) -> JobView:
        job = self._get(job_id)
        with job.lock:
            events = [event for event in job.events if event["n"] > after]
            return JobView(
                job.job_id, job.upload_id, job.spec, job.store_dir, job.status, job.error, job.result,
                dict(job.progress), events, job.events[-1]["n"] if job.events else after,
            )

    def active_for_upload(self, upload_id: str) -> bool:
        with self._registry_lock:
            jobs = list(self._jobs.values())
        for job in jobs:
            with job.lock:
                if job.upload_id == upload_id and job.status in ACTIVE:
                    return True
        return False

    def transition(self, job_id: str, allowed_from: tuple[str, ...], to: str, error: str | None = None) -> bool:
        """현재 상태가 `allowed_from`에 있을 때만 `to`로 바꾼다. 바꿨으면 True."""
        job = self._get(job_id)
        with job.lock:
            if job.status not in allowed_from:
                return False
            job.status = to
            if to == QUEUED:  # 이어하기: 이전 실행의 오류와 중단 표시를 지운다
                job.error, job.stop_requested = None, False
            if error is not None:
                job.error = error
            return True

    def request_stop(self, job_id: str) -> bool:
        """대기·실행 중이면 중단 표시를 켜고 stopping으로 바꾼다. 이미 끝났거나 멈췄으면 False."""
        job = self._get(job_id)
        with job.lock:
            if job.status not in (QUEUED, RUNNING):
                return False
            job.stop_requested = True
            job.status = STOPPING
            return True

    def should_stop(self, job_id: str) -> bool:
        job = self._get(job_id)
        with job.lock:
            return job.stop_requested

    def add_event(self, job_id: str, event: dict) -> int:
        """이벤트에 번호(1부터)를 붙여 저장하고 진행 값을 갱신한다."""
        job = self._get(job_id)
        with job.lock:
            n = len(job.events) + 1
            job.events.append({"n": n, **event})
            for key in ("page", "pages", "iteration", "max_iterations"):
                if key in event:
                    job.progress[key] = event[key]
            if event.get("type") == "page_done":
                job.progress["spent_usd"] = round(job.progress.get("spent_usd", 0.0) + event.get("cost_usd", 0.0), 6)
            return n

    def finish(self, job_id: str, result: dict) -> None:
        job = self._get(job_id)
        with job.lock:
            job.result = result
            job.status = FINISHED

    def delete_if_not_active(self, job_id: str) -> bool:
        """도는 중이 아닐 때만 지운다. 상태 확인과 제거가 한 잠금 안에서 일어나, 이어하기와 겹치지 않는다."""
        job = self._get(job_id)
        with job.lock:
            if job.status in ACTIVE:
                return False
            with self._registry_lock:
                self._jobs.pop(job_id, None)
            return True

    def all_ids(self) -> list[str]:
        with self._registry_lock:
            return list(self._jobs)

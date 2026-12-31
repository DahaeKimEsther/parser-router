"""작업 실행. `submit`과 `run_job` 둘로 나뉜다.

- `ThreadSubmitter.submit(fn)`: 작업 시작을 맡는 곳이다. 동시에 `MAX_CONCURRENT_JOBS`개만 돌고 나머지는 queued로 기다린다.
  나중에 작업 큐로 바꿀 때 같은 `submit(fn)` 모양의 클래스로 갈아 끼운다.
- `run_job`: 한 작업의 실행. 상태와 이벤트는 `JobStore`로만 바꾼다. 한 작업 안의 쪽은 엔진이 공용 쪽 스레드(`sampling.PAGE_THREADS`)에서 동시에 처리한다.

uvicorn은 프로세스 하나로만 띄운다(--workers 금지). 작업 상태는 DB(SQLite)에 있지만, 작업 스레드와 동시 작업 상한, 한도 검사·업로드 삭제를 맞추는 잠금이 이 프로세스 안에 있어 프로세스가 둘이면 어긋난다.
"""

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from parser_router.errors import RouterError, describe_error
from parser_router.sampling import SamplePage
from parser_router.server import store as states
from parser_router.server.config import MAX_CONCURRENT_JOBS
from parser_router.server.db import Database
from parser_router.server.engine import (
    SearchEngine,
    SearchRequest,
    SearchStopped,
    Secrets,
)
from parser_router.server.logs import job_context, logger
from parser_router.server.page_images import render_page_images
from parser_router.server.store import JobStore
from parser_router.server.uploads import UploadStore

LIMIT_REASON = "남은 한도가 부족해 멈췄습니다"

# 계정별로 도는 작업들이 잡아 둔 쪽 수(사용자 번호 → 작업 번호 → 처리 중인 쪽 + 방금 통과해 곧 시작할 쪽).
# 한도 검사와 자리 잡기가 작업 스레드끼리 겹치지 않게 같은 잠금 안에서 한다.
_slots_lock = threading.Lock()
_slots: dict[int, dict[str, int]] = {}


class ThreadSubmitter:
    def __init__(self, max_workers: int = MAX_CONCURRENT_JOBS):
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="job")

    def submit(self, fn: Callable[[], None]) -> None:
        self._pool.submit(fn)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


def scrub(message: str, secrets: Secrets, data_dir: Path, names: dict[str, str]) -> str:
    """사용자에게 보일 오류 글에서 키 값과 서버 경로를 뺀다. 저장용 파일 이름(f0.pdf)은 올릴 때의 이름으로 바꾼다."""
    for value in secrets.values():
        message = message.replace(value, "***")
    message = message.replace(str(data_dir.resolve()), "").replace(str(data_dir), "")
    for stored, original in names.items():
        message = message.replace(stored, original)
    return message[:500]


def run_job(job_id: str, store: JobStore, engine: SearchEngine, uploads: UploadStore, db: Database, secrets: Secrets, data_dir: Path) -> None:
    """작업 스레드에서 돈다. 어떤 오류도 밖으로 내지 않고 상태(failed)로 남긴다."""
    with job_context(job_id):
        try:
            _run(job_id, store, engine, uploads, db, secrets, data_dir)
        except Exception as error:  # noqa: BLE001 - 작업 스레드는 어떤 오류도 failed 상태로 남겨야 한다
            store.transition(job_id, (states.QUEUED, states.RUNNING, states.STOPPING), states.FAILED, "서버 내부 오류입니다.")
            logger.error("작업 실패: %s", describe_error(error))  # 원인 글에 파일 이름 등이 있을 수 있어 종류와 위치만 남긴다


def _run(job_id: str, store: JobStore, engine: SearchEngine, uploads: UploadStore, db: Database, secrets: Secrets, data_dir: Path) -> None:
    if not store.transition(job_id, (states.QUEUED,), states.RUNNING):
        # 대기 중에 중단됐다(stopping). 엔진을 부르지 않고 멈춘다.
        store.transition(job_id, (states.STOPPING,), states.STOPPED)
        logger.info("대기 중 중단됨")
        return
    view = store.view(job_id)
    files = {file.name: file for file in uploads.files(view.upload_id)}
    names = {file.path.name: file.name for file in files.values()}
    request = SearchRequest(
        view.spec,
        tuple(SamplePage(files[ref.file].path, ref.page) for ref in view.spec.pages),
        view.store_dir,
    )
    logger.info("작업 시작: 쪽 %d개", len(request.samples))
    render_page_images(request.samples, request.store_dir)  # 화면의 '원본 쪽' 그림. 엔진은 그림을 저장하지 않는다
    paid = engine.kind == "real"  # 가짜 엔진은 돈이 나가지 않아 차감하지 않는다
    estimate = engine.estimate(list(request.samples), view.spec.cheap, view.spec.expensive)
    one_page = (estimate.parsers_usd + estimate.jev_usd_approx) / estimate.pages
    over_limit = []
    in_flight = set()  # 처리 중인 쪽 번호
    pending = [False]  # 검사를 통과해 곧 page_start가 될 쪽을 자리 잡아 두었는지

    def publish() -> None:  # _slots_lock 안에서 부른다
        _slots.setdefault(view.user_id, {})[job_id] = len(in_flight) + pending[0]

    started: dict[int, float] = {}  # 쪽 순번 → page_start 때의 시각

    def is_stored(event: dict) -> bool:
        """page_done에서 새로 부른 것이 없는(비용 0, parser_usd가 빈) 쪽."""
        return not event.get("parser_usd") and not event.get("cost_usd")

    def log_page_done(event: dict) -> None:
        """쪽 완료 한 줄(DEBUG). 로그 때문에 자리 풀기나 차감이 멈추지 않게 어떤 오류도 삼킨다."""
        try:
            sample = request.samples[event["page"] - 1]
            where = f"{sample.pdf.stem} {sample.page}쪽"  # 올린 이름이 아니라 저장 이름(f0)
            if is_stored(event):
                logger.debug("쪽 완료: %s, 저장본 사용", where)
            else:
                seconds = time.monotonic() - started.get(event["page"], time.monotonic())
                logger.debug("쪽 완료: %s, %.1f초, $%.4f", where, seconds, event.get("cost_usd", 0.0))
        except Exception:  # noqa: BLE001, S110 - 로그는 작업을 멈추게 하지 않는다
            pass

    lap = {}  # 지금 반복의 값: first(첫 page_start 시각), last(마지막 page_done 시각), cost, pages, stored

    def log_iteration(event: dict) -> None:
        """반복이 끝날 때 요약 한 줄(INFO). 로그 수준과 상관없이 값을 센다. 어떤 오류도 삼킨다."""
        try:
            kind = event.get("type")
            if kind == "iteration_start":
                lap.clear()
                lap.update(first=None, last=0.0, cost=0.0, pages=0, stored=0)
            elif kind == "page_start" and lap and lap["first"] is None:
                lap["first"] = time.monotonic()
            elif kind == "page_done" and lap:
                lap["last"], lap["pages"] = time.monotonic(), lap["pages"] + 1
                lap["cost"] += event.get("cost_usd", 0.0)
                lap["stored"] += is_stored(event)
            elif kind == "iteration_done" and lap and lap["pages"]:
                head = f"{event['iteration']}번째 확인 끝: 쪽 {lap['pages']}개"
                if lap["stored"] == lap["pages"]:
                    logger.info("%s, 모두 저장본 사용", head)
                else:
                    note = f"(저장본 {lap['stored']}개)" if lap["stored"] else ""
                    logger.info("%s%s, %.1f초, $%.4f", head, note, lap["last"] - lap["first"], lap["cost"])
        except Exception:  # noqa: BLE001, S110 - 로그는 작업을 멈추게 하지 않는다
            pass

    def on_progress(event: dict) -> None:
        if event.get("type") == "stopped" and over_limit:
            event = {**event, "stop_reason": LIMIT_REASON}
        if event.get("type") == "page_start":  # 자리는 먼저 잡는다
            started[event.get("page")] = time.monotonic()
            with _slots_lock:
                in_flight.add(event.get("page"))
                pending[0] = False
                publish()
        log_iteration(event)
        if event.get("type") == "page_done":
            log_page_done(event)
        try:
            store.add_event(job_id, event)
            if paid:
                store.charge(job_id, event.get("cost_usd", 0.0) if event.get("type") == "questions_added" else 0.0)
        finally:
            if event.get("type") == "page_done":  # 자리는 차감이 끝난 뒤에 푼다(그 사이 다른 작업의 검사가 통과하지 않게)
                with _slots_lock:
                    in_flight.discard(event.get("page"))
                    publish()

    def should_stop() -> bool:
        if store.should_stop(job_id):
            return True
        if paid and not over_limit:
            try:
                with _slots_lock:
                    user = db.user(view.user_id)
                    # 같은 계정의 모든 작업에서 처리 중인 쪽이 새로 과금된다고 보고, 한 쪽을 더 맡길 여유가 있는지 본다
                    others = sum(count for other, count in _slots.get(view.user_id, {}).items() if other != job_id)
                    if user.spent_usd + one_page * (others + len(in_flight) + 1) > user.limit_usd + 1e-9:
                        over_limit.append(True)
                    else:
                        pending[0] = True  # 통과한 자리를 바로 잡아, 다른 작업의 검사가 이 쪽을 세게 한다
                        publish()
            except Exception as error:  # noqa: BLE001 - 엔진은 should_stop의 예외를 삼키고 계속하므로, 확인하지 못하면 멈춘다
                logger.error("한도 확인 실패, 멈춥니다: %s", describe_error(error))
                over_limit.append(True)
        return bool(over_limit)

    try:
        try:
            result = engine.search(request, secrets, on_progress, should_stop)
        finally:
            try:
                if paid:
                    store.charge(job_id)  # 실패하거나 멈춰도 받은 결과의 비용은 차감한다
            finally:
                with _slots_lock:  # 차감이 끝난 뒤(차감이 실패해도) 이 작업 몫을 뺀다
                    mine = _slots.get(view.user_id, {})
                    mine.pop(job_id, None)
                    if not mine:
                        _slots.pop(view.user_id, None)
    except SearchStopped:
        store.transition(job_id, (states.RUNNING, states.STOPPING), states.STOPPED, LIMIT_REASON if over_limit else None)
        logger.info("중단됨")
        return
    except RouterError as error:
        store.transition(job_id, (states.RUNNING, states.STOPPING), states.FAILED, scrub(str(error), secrets, data_dir, names))
        logger.error("작업 실패: %s", describe_error(error))  # 글에 파일 이름이 있을 수 있어 종류와 위치만 남긴다
        return
    store.finish(job_id, result)
    logger.info("작업 끝남: %s", "규칙 찾음" if result.get("found") else "규칙 못 찾음")

"""작업 상태와 이벤트 저장소(SQLite). 요청 처리 코드는 이 클래스의 메서드로만 읽고 쓴다.

상태 확인과 변경은 `Database.open()` 한 블록 안에서 한다. 서버가 꺼질 때 끝나지 않은 작업은 다음에 켤 때 `stopped`가 되어 이어할 수 있다.
키는 여기에 두지 않는다(`engine.Secrets`는 실행 함수만 들고 있는다).
"""

import json
import secrets
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from parser_router.parsers import get_parser
from parser_router.server.db import Database
from parser_router.server.engine import PageRef, SearchSpec

QUEUED, RUNNING, STOPPING, STOPPED, FINISHED, FAILED = "queued", "running", "stopping", "stopped", "finished", "failed"
ACTIVE = (QUEUED, RUNNING, STOPPING)  # 아직 끝나지 않은 상태. 저장 폴더를 쓰고 있을 수 있다
RESTARTED = "서버가 다시 시작되어 멈췄습니다. 이어하기를 누르면 저장된 쪽은 건너뜁니다."
_ACTIVE_SQL = "('queued', 'running', 'stopping')"
_KST = timezone(timedelta(hours=9))


class JobNotFound(KeyError):
    pass


@dataclass(frozen=True)
class JobView:
    """읽기 전용 복사본."""

    job_id: str
    user_id: int
    upload_id: str
    spec: SearchSpec
    store_dir: Path
    status: str
    error: str | None
    result: dict | None
    progress: dict
    events: list[dict]
    next_after: int
    created_at: str


def _spec(text: str) -> SearchSpec:
    data = json.loads(text)
    return SearchSpec(**{**data, "pages": tuple(PageRef(**page) for page in data["pages"])})


def job_cost(store_dir: Path) -> float:
    """작업 폴더의 기록으로 센 파서·Jev 비용. 쪽 중간에 실패해도 받은 결과의 비용은 남는다."""
    total = 0.0
    for path in store_dir.glob("*.json"):
        if path.name.endswith(".job.json"):  # 만들었지만 결과를 못 받은 작업은 과금됐다고 본다
            base, parser = path.name.removesuffix(".job.json").rsplit(".", 1)
            record_path = store_dir / f"{base}.json"
            if record_path.is_file() and parser in json.loads(record_path.read_text(encoding="utf-8")).get("parses", {}):
                continue  # 결과를 적고 작업 파일을 지우기 직전이다. 기록 쪽에서 한 번만 센다
            total += get_parser(parser).cost_per_page
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        total += sum(parse["cost_usd"] for parse in record.get("parses", {}).values())
        total += (record.get("jev") or {}).get("cost_usd", 0.0)
    return total


class JobStore:
    def __init__(self, data_dir: Path, db: Database):
        self._jobs_dir = data_dir / "jobs"
        self._db = db

    def recover(self) -> list[str]:
        """서버를 켤 때 부른다. 끝나지 않은 채 남은 작업을 멈춤으로 바꾸고 그 번호를 돌려준다."""
        with self._db.open() as db:
            ids = [row[0] for row in db.execute(f"SELECT job_id FROM jobs WHERE status IN {_ACTIVE_SQL}")]
            db.execute(f"UPDATE jobs SET status = ?, error = ?, stop_requested = 0 WHERE status IN {_ACTIVE_SQL}", (STOPPED, RESTARTED))
        return ids

    def create(self, user_id: int, upload_id: str, spec: SearchSpec, reserved_usd: float) -> str:
        job_id = "j_" + secrets.token_hex(16)  # 128비트
        with self._db.open() as db:
            db.execute(
                "INSERT INTO jobs(job_id, user_id, upload_id, spec, status, reserved_usd, created_at) VALUES(?, ?, ?, ?, ?, ?, ?)",
                (job_id, user_id, upload_id, json.dumps(asdict(spec), ensure_ascii=False), QUEUED, reserved_usd,
                 datetime.now(_KST).isoformat(timespec="seconds")),
            )
        return job_id

    def view(self, job_id: str, after: int = 0) -> JobView:
        with self._db.open() as db:
            row = db.execute(
                "SELECT user_id, upload_id, spec, status, error, result, progress, created_at FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            if row is None:
                raise JobNotFound(job_id)
            events = [json.loads(data) for (data,) in db.execute("SELECT data FROM events WHERE job_id = ? AND n > ? ORDER BY n", (job_id, after))]
            last = db.execute("SELECT MAX(n) FROM events WHERE job_id = ?", (job_id,)).fetchone()[0]
        user_id, upload_id, spec, status, error, result, progress, created_at = row
        return JobView(
            job_id, user_id, upload_id, _spec(spec), self._jobs_dir / job_id,  # 작업마다 저장 폴더를 나눈다
            status, error, json.loads(result) if result else None, json.loads(progress), events,
            last if last is not None else after, created_at,
        )

    def list_for_user(self, user_id: int) -> list[JobView]:
        """최근 것부터. 이벤트는 담지 않는다."""
        with self._db.open() as db:
            ids = [row[0] for row in db.execute("SELECT job_id FROM jobs WHERE user_id = ? ORDER BY created_at DESC, rowid DESC", (user_id,))]
            return [self.view(job_id, after=2**62) for job_id in ids]

    def uses_upload(self, upload_id: str) -> bool:
        """상태와 상관없이 이 업로드를 쓰는 작업이 하나라도 있으면 True."""
        with self._db.open() as db:
            return db.execute("SELECT 1 FROM jobs WHERE upload_id = ?", (upload_id,)).fetchone() is not None

    def reserved_usd(self, user_id: int) -> float:
        """도는 작업이 앞으로 더 쓸 것으로 잡아 둔 금액."""
        with self._db.open() as db:
            return db.execute(
                f"SELECT COALESCE(SUM(MAX(reserved_usd - charged_usd, 0)), 0) FROM jobs WHERE user_id = ? AND status IN {_ACTIVE_SQL}",
                (user_id,),
            ).fetchone()[0]

    def charge(self, job_id: str, question_gen_usd: float = 0.0) -> None:
        """작업 폴더 기록에서 늘어난 만큼과 질문 만들기 비용을 계정 사용액에 더한다. 여러 번 불러도 두 번 더하지 않는다."""
        cost = job_cost(self._jobs_dir / job_id)
        with self._db.open() as db:
            row = db.execute("SELECT user_id, charged_usd, progress FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                raise JobNotFound(job_id)
            user_id, charged, progress = row[0], row[1], json.loads(row[2])
            generated = progress.get("question_gen_usd", 0.0) + question_gen_usd
            added = max(cost + generated - charged, 0.0)
            progress["question_gen_usd"] = generated
            db.execute("UPDATE jobs SET charged_usd = charged_usd + ?, progress = ? WHERE job_id = ?", (added, json.dumps(progress), job_id))
            db.execute("UPDATE users SET spent_usd = spent_usd + ? WHERE id = ?", (added, user_id))

    def reserve(self, job_id: str, reserved_usd: float) -> None:
        with self._db.open() as db:
            db.execute("UPDATE jobs SET reserved_usd = charged_usd + ? WHERE job_id = ?", (reserved_usd, job_id))

    def _status(self, db, job_id: str) -> str:
        row = db.execute("SELECT status FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        if row is None:
            raise JobNotFound(job_id)
        return row[0]

    def transition(self, job_id: str, allowed_from: tuple[str, ...], to: str, error: str | None = None) -> bool:
        """현재 상태가 `allowed_from`에 있을 때만 `to`로 바꾼다. 바꿨으면 True."""
        with self._db.open() as db:
            if self._status(db, job_id) not in allowed_from:
                return False
            if to == QUEUED:  # 이어하기: 이전 실행의 오류와 중단 표시를 지운다
                db.execute("UPDATE jobs SET error = NULL, stop_requested = 0 WHERE job_id = ?", (job_id,))
            db.execute("UPDATE jobs SET status = ?, error = COALESCE(?, error) WHERE job_id = ?", (to, error, job_id))
            return True

    def request_stop(self, job_id: str) -> bool:
        """대기·실행 중이면 중단 표시를 켜고 stopping으로 바꾼다. 이미 끝났거나 멈췄으면 False."""
        with self._db.open() as db:
            if self._status(db, job_id) not in (QUEUED, RUNNING):
                return False
            db.execute("UPDATE jobs SET stop_requested = 1, status = ? WHERE job_id = ?", (STOPPING, job_id))
            return True

    def should_stop(self, job_id: str) -> bool:
        with self._db.open() as db:
            self._status(db, job_id)
            return bool(db.execute("SELECT stop_requested FROM jobs WHERE job_id = ?", (job_id,)).fetchone()[0])

    def add_event(self, job_id: str, event: dict) -> int:
        """이벤트에 번호(1부터)를 붙여 저장하고 진행 값을 갱신한다."""
        with self._db.open() as db:
            self._status(db, job_id)
            progress = json.loads(db.execute("SELECT progress FROM jobs WHERE job_id = ?", (job_id,)).fetchone()[0])
            n = db.execute("SELECT COALESCE(MAX(n), 0) + 1 FROM events WHERE job_id = ?", (job_id,)).fetchone()[0]
            db.execute("INSERT INTO events VALUES(?, ?, ?)", (job_id, n, json.dumps({"n": n, **event}, ensure_ascii=False)))
            for key in ("pages", "iteration", "max_iterations"):
                if key in event:
                    progress[key] = event[key]
            # `page`는 이번 반복에서 끝난 쪽 수다. 쪽이 순서대로 끝나지 않아 이벤트의 쪽 번호를 쓰지 않는다
            if event.get("type") == "iteration_start":
                progress["page"] = 0
            if event.get("type") == "page_done":
                progress["page"] = progress.get("page", 0) + 1
                progress["spent_usd"] = round(progress.get("spent_usd", 0.0) + event.get("cost_usd", 0.0), 6)
            db.execute("UPDATE jobs SET progress = ? WHERE job_id = ?", (json.dumps(progress), job_id))
            return n

    def finish(self, job_id: str, result: dict) -> None:
        with self._db.open() as db:
            db.execute("UPDATE jobs SET result = ?, status = ? WHERE job_id = ?", (json.dumps(result, ensure_ascii=False), FINISHED, job_id))

    def delete_if_not_active(self, job_id: str) -> bool:
        """도는 중이 아닐 때만 지운다. 상태 확인과 제거가 한 블록에서 일어나, 이어하기와 겹치지 않는다. 사용액은 남는다."""
        with self._db.open() as db:
            if self._status(db, job_id) in ACTIVE:
                return False
            db.execute("DELETE FROM jobs WHERE job_id = ?", (job_id,))
            db.execute("DELETE FROM events WHERE job_id = ?", (job_id,))
            return True

    def all_ids(self) -> list[str]:
        with self._db.open() as db:
            return [row[0] for row in db.execute("SELECT job_id FROM jobs")]

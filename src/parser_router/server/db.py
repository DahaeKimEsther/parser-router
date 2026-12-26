"""SQLite 저장소(`<데이터>/app.db`). 계정(접속 코드와 한도), 올린 문서의 주인, 작업과 이벤트를 둔다. API 키는 두지 않는다.

연결 하나를 잠금 하나로 나눠 쓴다(서버 프로세스가 하나라 충분하다). 접속 코드는 해시만 저장한다.
"""

import hashlib
import math
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

DEFAULT_LIMIT_USD = 5.0

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, code_hash TEXT NOT NULL UNIQUE,
    limit_usd REAL NOT NULL, spent_usd REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS uploads(upload_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(
    job_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, upload_id TEXT NOT NULL, spec TEXT NOT NULL, status TEXT NOT NULL,
    error TEXT, result TEXT, stop_requested INTEGER NOT NULL DEFAULT 0, progress TEXT NOT NULL DEFAULT '{}',
    reserved_usd REAL NOT NULL DEFAULT 0, charged_usd REAL NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(job_id TEXT NOT NULL, n INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(job_id, n));
"""


@dataclass(frozen=True)
class User:
    id: int
    name: str
    limit_usd: float
    spent_usd: float


def _check_limit(limit_usd: float) -> None:
    """무한대·음수·NaN 한도는 거절한다. 무한대는 한도가 없는 것과 같고, NaN은 저장하다 엉뚱한 오류가 난다."""
    if not math.isfinite(limit_usd) or limit_usd < 0:
        raise ValueError(f"한도는 0 이상의 유한한 금액이어야 합니다: {limit_usd}")


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


class Database:
    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(data_dir / "app.db", check_same_thread=False, timeout=10)
        self._lock = threading.RLock()
        with self.open() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def open(self):
        """잠금을 잡고 연결을 준다. 블록이 정상으로 끝나면 커밋, 오류면 되돌린다."""
        with self._lock, self._connection:
            yield self._connection

    def _user(self, where: str, value) -> User | None:
        with self.open() as db:
            row = db.execute(f"SELECT id, name, limit_usd, spent_usd FROM users WHERE {where} = ?", (value,)).fetchone()
        return User(*row) if row else None

    def user_by_code(self, code: str) -> User | None:
        return self._user("code_hash", _hash(code))

    def user(self, user_id: int) -> User:
        return self._user("id", user_id)

    def users(self) -> list[User]:
        with self.open() as db:
            return [User(*row) for row in db.execute("SELECT id, name, limit_usd, spent_usd FROM users ORDER BY id")]

    def add_user(self, name: str, code: str, limit_usd: float = DEFAULT_LIMIT_USD) -> None:
        """이름이나 코드가 이미 있으면 `sqlite3.IntegrityError`, 한도가 올바르지 않으면 `ValueError`."""
        _check_limit(limit_usd)
        with self.open() as db:
            db.execute("INSERT INTO users(name, code_hash, limit_usd) VALUES(?, ?, ?)", (name, _hash(code), limit_usd))

    def ensure_user(self, name: str, code: str) -> None:
        """이름으로 찾아 코드만 바꾼다. 코드가 바뀌어도 사용액과 문서는 그대로다."""
        with self.open() as db:
            db.execute(
                "INSERT INTO users(name, code_hash, limit_usd) VALUES(?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET code_hash = excluded.code_hash",
                (name, _hash(code), DEFAULT_LIMIT_USD),
            )

    def set_limit(self, name: str, limit_usd: float) -> bool:
        _check_limit(limit_usd)
        with self.open() as db:
            return db.execute("UPDATE users SET limit_usd = ? WHERE name = ?", (limit_usd, name)).rowcount == 1

    def add_upload(self, upload_id: str, user_id: int) -> None:
        with self.open() as db:
            db.execute("INSERT INTO uploads VALUES(?, ?)", (upload_id, user_id))

    def owns_upload(self, upload_id: str, user_id: int) -> bool:
        with self.open() as db:
            return db.execute("SELECT 1 FROM uploads WHERE upload_id = ? AND user_id = ?", (upload_id, user_id)).fetchone() is not None

    def delete_upload(self, upload_id: str) -> None:
        with self.open() as db:
            db.execute("DELETE FROM uploads WHERE upload_id = ?", (upload_id,))

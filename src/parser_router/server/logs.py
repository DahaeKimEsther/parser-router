"""로그 설정. 표준 출력만 쓴다(파일 핸들러 없음). 시각은 서버 시간대와 상관없이 KST로 고정한다.

형식: `시각 - 수준 - 스레드 이름 - job=작업번호앞8자 - [파일 : 함수() : 줄] - 메시지`

로그에 쓰지 않는 것: 키, 접속 코드, 요청 본문, 문서 내용, 파일 이름, 작업·업로드 번호 전체.
- 번호와 키 모양 글은 아래 Filter가 가린다(마지막 방어선). 쓰는 쪽도 이 값들을 넘기지 않는다.
- 예외는 원인 글(파일 이름이 들어 있을 수 있다)과 traceback 없이 종류와 난 위치만 남긴다(`describe_error`).

수준은 환경 변수 `LOG_LEVEL`(DEBUG, INFO, WARNING, ERROR. 대소문자 무관)로 정한다. 비었거나 없으면 INFO, 모르는 값이면 INFO로 쓰고 경고 한 줄을 남긴다.
"""

import contextlib
import contextvars
import logging
import os
import re
import sys
import time
import traceback
from pathlib import Path

from parser_router.errors import RouterError

logger = logging.getLogger("parser_router.server")

FORMAT = "%(asctime)s - %(levelname)s - %(threadName)s - job=%(job)s - [%(filename)s : %(funcName)s() : %(lineno)d] - %(message)s"
KST_OFFSET_SECONDS = 9 * 3600
LOG_LEVEL_ENV = "LOG_LEVEL"
LEVELS = {"DEBUG": logging.DEBUG, "INFO": logging.INFO, "WARNING": logging.WARNING, "ERROR": logging.ERROR}

current_job = contextvars.ContextVar("current_job", default="-")

# 작업·업로드 번호는 앞 8자만 남긴다(`j_` 뒤 무작위 값 기준).
_ID = re.compile(r"\b([ju])_([0-9a-f]{8})[0-9a-f]{8,}")
# 키 모양: 접두사가 있는 값, Bearer 값, 그 밖의 긴 영숫자 덩어리
_KEY = re.compile(r"(?i)\b(?:sk|rk|key|llx|jev|xai)[-_][A-Za-z0-9_\-]{8,}|bearer\s+\S+|[A-Za-z0-9_\-]{32,}")


def configured_level() -> int:
    """환경 변수 `LOG_LEVEL`의 수준. 비었거나 없거나 모르는 값이면 INFO."""
    return LEVELS.get(os.environ.get(LOG_LEVEL_ENV, "").strip().upper(), logging.INFO)


def describe_error(error: BaseException) -> str:
    """`KeyError (sampling.py : _collect_page() : 231)`. 원인 글은 넣지 않는다. 우리 코드(parser_router)의 가장 안쪽 위치를 쓰고, 없으면 가장 안쪽 위치를 쓴다.

    RouterError를 다시 던진 것(`raise RouterError(...) from error`)이면 원인도 RouterError인 동안 따라가 처음 난 곳을 쓴다. 다른 종류의 원인은 따라가지 않는다.
    """
    while isinstance(error, RouterError) and isinstance(error.__cause__, RouterError):
        error = error.__cause__
    frames = traceback.extract_tb(error.__traceback__)
    ours = [frame for frame in frames if "parser_router" in Path(frame.filename).parts]
    where = (ours or frames)[-1] if frames else None
    kind = type(error).__name__
    return f"{kind} ({Path(where.filename).name} : {where.name}() : {where.lineno})" if where else kind


def mask(text: str) -> str:
    return _KEY.sub("***", _ID.sub(r"\1_\2…", text))


def job_tag(job_id: str) -> str:
    """로그에 붙이는 작업 번호 앞 8자(`j_` 뒤 무작위 값 기준)."""
    return job_id.removeprefix("j_")[:8]


@contextlib.contextmanager
def job_context(job_id: str):
    """이 블록 안의 모든 로그 줄에 작업 번호 앞 8자를 붙인다."""
    token = current_job.set(job_tag(job_id))
    try:
        yield
    finally:
        current_job.reset(token)


class JobFilter(logging.Filter):
    """현재 작업 번호(contextvars)를 모든 줄에 붙인다."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.job = current_job.get()
        return True


class MaskFilter(logging.Filter):
    """메시지에 번호 전체나 키 모양 글이 있으면 가린다."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask(record.getMessage())
        record.args = None
        return True


class KstFormatter(logging.Formatter):
    converter = staticmethod(lambda timestamp: time.gmtime(timestamp + KST_OFFSET_SECONDS))

    def formatException(self, exc_info) -> str:
        return mask(super().formatException(exc_info))


def make_handler() -> logging.Handler:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(KstFormatter(FORMAT))
    # 필터는 로거가 아니라 핸들러에 둔다. 그래야 uvicorn 등 다른 로거의 줄에도 적용된다.
    handler.addFilter(JobFilter())
    handler.addFilter(MaskFilter())
    return handler


def setup_logging(level: int | None = None) -> None:
    """루트 로거에 핸들러를 하나만 둔다. uvicorn 로거도 같은 핸들러로 모은다. 수준은 `LOG_LEVEL`을 따른다."""
    root = logging.getLogger()
    root.handlers[:] = [make_handler()]
    root.setLevel(configured_level() if level is None else level)
    raw = os.environ.get(LOG_LEVEL_ENV, "").strip()
    if level is None and raw and raw.upper() not in LEVELS:  # 값은 찍지 않는다
        logger.warning("%s 값을 알 수 없어 INFO로 씁니다(DEBUG, INFO, WARNING, ERROR 중 하나)", LOG_LEVEL_ENV)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        target = logging.getLogger(name)
        target.handlers.clear()
        target.propagate = True


# uvicorn.run(log_config=...)에 넘긴다. 수준은 setup_logging과 같은 `LOG_LEVEL`을 따른다(uvicorn이 뒤에 설정을 다시 적용한다). 자체 설정이 로거를 덮어쓰지 않게 우리 핸들러만 가리키게 한다.
def uvicorn_log_config() -> dict:
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "job": {"()": "parser_router.server.logs.JobFilter"},
            "mask": {"()": "parser_router.server.logs.MaskFilter"},
        },
        "formatters": {"kst": {"()": "parser_router.server.logs.KstFormatter", "fmt": FORMAT}},
        "handlers": {
            "stdout": {"class": "logging.StreamHandler", "stream": "ext://sys.stdout", "formatter": "kst", "filters": ["job", "mask"]},
        },
        "root": {"handlers": ["stdout"], "level": logging.getLevelName(configured_level())},
        "loggers": {
            "uvicorn": {"handlers": [], "propagate": True},
            "uvicorn.error": {"handlers": [], "propagate": True},
            "uvicorn.access": {"handlers": [], "propagate": True},
        },
    }

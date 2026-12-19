"""엔진 진행 콜백. `on_progress(event)`로 진행을 알리고 `should_stop()`으로 중단 요청을 확인한다.

이벤트는 dict이고 `type`과 값만 담는다(이름·모양은 서버 `FakeEngine`과 같다). 키, 파일 이름, 문서 글, 경로는 넣지 않는다.
콜백이 예외를 던져도 엔진은 멈추지 않는다. 예외는 삼키지 않고 로그로 남긴다.
"""

import logging
from collections.abc import Callable

logger = logging.getLogger(__name__)

OnProgress = Callable[[dict], None]
ShouldStop = Callable[[], bool]

STOP_REASON = "사용자가 중단했습니다"


class Stopped(Exception):
    """`should_stop()`이 True여서 쪽 하나를 끝낸 뒤 멈췄다. 이미 저장된 것은 남는다. 오류(`RouterError`)가 아니다."""


def emit(on_progress: OnProgress | None, event: dict) -> None:
    if on_progress is None:
        return
    try:
        on_progress(event)
    except Exception:
        logger.exception("on_progress 콜백이 예외를 던졌습니다(이벤트: %s)", event.get("type"))


def stop_requested(should_stop: ShouldStop | None) -> bool:
    """콜백이 예외를 던지면 로그를 남기고 멈추지 않는다(계속 진행)."""
    if should_stop is None:
        return False
    try:
        return bool(should_stop())
    except Exception:
        logger.exception("should_stop 콜백이 예외를 던졌습니다. 멈추지 않고 계속합니다")
        return False

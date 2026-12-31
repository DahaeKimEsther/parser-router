"""사용자에게 메시지만 보여 줄 오류."""

import traceback
from pathlib import Path


class RouterError(Exception):
    """CLI는 이 오류를 메시지만 출력하고 종료 코드 2로 끝낸다."""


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

"""파서 결정기. r-1-mini로 먼저 파싱하고, 결과에 표가 있으면 r-1로 다시 파싱한다."""

import re
from dataclasses import dataclass
from pathlib import Path

# HTML 표 태그, 또는 마크다운 표의 구분 줄(`|---|`, `--- | ---`). 파이프 없는 `---`는 가로줄이다.
_TABLE = re.compile(
    r"<table\b|^[ \t]*(?=[^\n]*\|)\|?(?:[ \t]*:?-+:?[ \t]*\|)*(?:[ \t]*:?-+:?)?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)


@dataclass(frozen=True)
class Decision:
    model: str
    reasons: tuple[str, ...] = ()


def decide(pdf: Path, page: int) -> Decision:
    """처음 파싱할 모델."""
    return Decision("r-1-mini")


def review(markdown: str) -> Decision | None:
    """첫 파싱 결과를 보고 다시 파싱할 모델을 돌려준다. 필요 없으면 None."""
    if _TABLE.search(markdown):
        return Decision("r-1", ("table",))
    return None


def route(markdown: str) -> Decision:
    """첫 파싱 결과로 최종 모델과 이유를 정한다."""
    decision = review(markdown)
    return decision if decision is not None else Decision("r-1-mini", ("no_table",))

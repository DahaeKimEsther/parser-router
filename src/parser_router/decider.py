"""파서 결정기. r-1-mini로 먼저 파싱하고, 그 결과의 구성에 따라 다시 파싱할 모델을 고른다.

차트가 있으면 LlamaParse, 아니고 복잡한 표가 있으면 r-1, 둘 다 아니면 mini 결과를 그대로 쓴다.
차트인지는 여기서 판정하지 않고 호출하는 쪽이 `has_chart`로 알려 준다(`jev.py`).
"""

import re
from dataclasses import dataclass
from pathlib import Path

# HTML 표 태그, 또는 마크다운 표의 구분 줄(`|---|`, `--- | ---`). 파이프 없는 `---`는 가로줄이다.
_TABLE = re.compile(
    r"<table\b|^[ \t]*(?=[^\n]*\|)\|?(?:[ \t]*:?-+:?[ \t]*\|)*(?:[ \t]*:?-+:?)?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)


# 복잡한 표: 두 칸 이상을 합친 칸(rowspan/colspan >= 2)이 있는 HTML 표. 마크다운 표는 칸을 합칠 수 없다.
_MERGED_CELL = re.compile(r"""<t[dh]\b[^>]*\b(?:row|col)span\s*=\s*["']?\s*(?:[2-9]|[1-9]\d)""", re.IGNORECASE)

CHART_MODEL = "llamaparse-agentic-plus"


@dataclass(frozen=True)
class Decision:
    model: str
    reasons: tuple[str, ...] = ()


def decide(pdf: Path, page: int) -> Decision:
    """처음 파싱할 모델."""
    return Decision("r-1-mini")


def review(markdown: str, has_chart: bool = False) -> Decision | None:
    """첫 파싱 결과를 보고 다시 파싱할 모델을 돌려준다. 필요 없으면 None."""
    complex_table = ("complex_table",) if _MERGED_CELL.search(markdown) else ()
    if has_chart:
        return Decision(CHART_MODEL, ("chart", *complex_table))
    if complex_table:
        return Decision("r-1", complex_table)
    return None


def route(markdown: str, has_chart: bool = False) -> Decision:
    """첫 파싱 결과로 최종 모델과 이유를 정한다."""
    decision = review(markdown, has_chart)
    if decision is not None:
        return decision
    return Decision("r-1-mini", ("simple_table" if _TABLE.search(markdown) else "no_table",))

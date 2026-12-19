"""실험 당시 src/parser_router/rule_search.py의 word_f1을 글자 그대로 복사해 고정한 것(src를 import하지 않는다).

복사한 기준 commit: f143078 (2026-12-19). 복사한 부분: `_TAG`, `_LINK_TARGET`, `_WORD`, `_words`, `word_f1`.
이후 src가 바뀌면 `git diff f143078 -- src/parser_router/rule_search.py`로 비교한다.
"""

import html
import re
from collections import Counter

_TAG = re.compile(r"<[^>]+>")
_LINK_TARGET = re.compile(r"\]\([^)]*\)")
_WORD = re.compile(r"[^\W_]+")


def _words(text: str) -> Counter:
    text = _LINK_TARGET.sub("]", _TAG.sub(" ", html.unescape(text)))
    return Counter(_WORD.findall(text.lower()))


def word_f1(reference: str, candidate: str) -> float:
    """두 글의 낱말 F1(0~1). 마크다운·HTML 표시를 걷어내고, 소문자 낱말·숫자 토큰의 다중집합으로 센다. 둘 다 비면 1.0.

    ParseBench `text_next`의 대용이다. `text_next`는 parse-bench 도구에만 있어 서버에서 가져다 쓸 수 없다.
    이 값이 정답 점수의 차이(r-1 점수 − mini 점수)와 맞는지는 아직 확인하지 않았다. 정답이 있는 데이터(layout 514쪽)의
    mini·r-1 결과로 상관을 재서 무료로 확인해야 한다. 읽는 순서와 표 구조는 보지 않는다.
    """
    expected, found = _words(reference), _words(candidate)
    if not expected and not found:
        return 1.0
    overlap = sum((expected & found).values())
    if overlap == 0:
        return 0.0
    precision, recall = overlap / sum(found.values()), overlap / sum(expected.values())
    return 2 * precision * recall / (precision + recall)

"""규칙 표. Jev가 돌려준 질문별 확률로 파서를 고른다(쪽 글을 정규식으로 훑지 않는다)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from parser_router.errors import RouterError
from parser_router.parsers import get_parser


@dataclass(frozen=True)
class Rule:
    question: str  # 질문 id
    threshold: float  # 예일 확률이 이 값 이상이면 걸린다
    parser: str  # 걸리면 보낼 파서 이름


def pick_parser(probabilities: Mapping[str, float], rules: Sequence[Rule], default_parser: str) -> str:
    """걸린 규칙 중 쪽당 비용이 가장 비싼 파서의 이름을 돌려준다. 걸린 규칙이 없으면 `default_parser`.

    비용이 같으면 목록에서 앞선 규칙의 파서를 고른다. 확률에 없는 질문 id나 모르는 파서 이름은 `RouterError`다.
    """
    get_parser(default_parser)
    for rule in rules:
        get_parser(rule.parser)
        if rule.question not in probabilities:
            raise RouterError(f"규칙의 질문 {rule.question}에 대한 확률이 없습니다. 있는 질문: {', '.join(probabilities)}")
    matched = [rule.parser for rule in rules if probabilities[rule.question] >= rule.threshold]
    return max(matched, key=lambda name: get_parser(name).cost_per_page, default=default_parser)

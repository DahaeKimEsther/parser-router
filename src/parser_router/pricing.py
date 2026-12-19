"""파서별 페이지 비용과 Jev 판정 비용(USD, 목록 가격)."""

from parser_router.parsers import get_parser

# 입력 토큰만 과금한다 (docs.typesafe.ai/models, 2026-12-11)
_JEV_USD_PER_INPUT_TOKEN = 0.042 / 1_000_000


def page_cost(model: str) -> float:
    """모델 한 쪽 파싱 비용(USD)을 돌려준다."""
    return get_parser(model).cost_per_page


def jev_cost(input_tokens: int) -> float:
    """Jev 판정 한 번의 비용(USD)을 돌려준다."""
    return input_tokens * _JEV_USD_PER_INPUT_TOKEN

"""파서별 페이지 비용과 Jev 판정 비용(USD, 목록 가격)."""

from parser_router.errors import RouterError

_COST_PER_PAGE = {
    "r-1-mini": 1 / 1000,
    "r-1": 10 / 1000,
    # 쪽당 25크레딧, 종량제 1,000크레딧에 $1.50 (LlamaParse 가격 문서, 2026-12-11)
    "llamaparse-agentic-plus": 25 * 1.50 / 1000,
}
# 입력 토큰만 과금한다 (docs.typesafe.ai/models, 2026-12-11)
_JEV_USD_PER_INPUT_TOKEN = 0.042 / 1_000_000


def page_cost(model: str) -> float:
    """모델 한 쪽 파싱 비용(USD)을 돌려준다."""
    try:
        return _COST_PER_PAGE[model]
    except KeyError as error:
        raise RouterError(f"알 수 없는 모델입니다: {model}") from error


def jev_cost(input_tokens: int) -> float:
    """Jev 판정 한 번의 비용(USD)을 돌려준다."""
    return input_tokens * _JEV_USD_PER_INPUT_TOKEN

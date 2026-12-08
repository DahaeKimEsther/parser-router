"""Reducto 모델별 페이지 비용."""

from parser_router.errors import RouterError

_COST_PER_PAGE = {"r-1-mini": 1 / 1000, "r-1": 10 / 1000}


def page_cost(model: str) -> float:
    """모델 한 쪽 파싱 비용(USD)을 돌려준다."""
    try:
        return _COST_PER_PAGE[model]
    except KeyError as error:
        raise RouterError(f"알 수 없는 모델입니다: {model}") from error

import pytest

from parser_router.errors import RouterError
from parser_router.pricing import page_cost


@pytest.mark.parametrize(("model", "cost"), [("r-1-mini", 0.001), ("r-1", 0.01), ("llamaparse-agentic-plus", 0.0375)])
def test_page_cost(model, cost):
    assert page_cost(model) == cost


def test_unknown_model_cost_is_router_error():
    with pytest.raises(RouterError, match="알 수 없는 모델"):
        page_cost("other")

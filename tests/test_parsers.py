import pytest

from parser_router.errors import RouterError
from parser_router.parsers import PARSERS, get_parser
from parser_router.pricing import page_cost


def test_three_parsers_are_registered_the_same_way():
    assert list(PARSERS) == ["r-1-mini", "r-1", "llamaparse-agentic-plus"]
    assert [(p.name, p.key_name, p.cost_per_page) for p in PARSERS.values()] == [
        ("r-1-mini", "REDUCTO_API_KEY", 0.001),
        ("r-1", "REDUCTO_API_KEY", 0.01),
        ("llamaparse-agentic-plus", "LLAMA_CLOUD_API_KEY", 0.0375),
    ]


def test_page_cost_reads_the_list():
    assert all(page_cost(name) == parser.cost_per_page for name, parser in PARSERS.items())


def test_unknown_parser_is_router_error():
    with pytest.raises(RouterError, match="알 수 없는 모델"):
        get_parser("other")

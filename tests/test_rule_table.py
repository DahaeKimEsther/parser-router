import pytest

from parser_router.errors import RouterError
from parser_router.rules import Rule, pick_parser

MERGED = Rule("has_merged_cells", 0.7, "r-1")
CHART = Rule("has_chart", 0.5, "llamaparse-agentic-plus")


@pytest.mark.parametrize(("probability", "expected"), [(0.7, "r-1"), (0.6999, "r-1-mini"), (0.9, "r-1"), (0.0, "r-1-mini")])
def test_threshold_boundary_sends_equal_value_but_not_just_below(probability, expected):
    assert pick_parser({"has_merged_cells": probability}, [MERGED], "r-1-mini") == expected


def test_most_expensive_matched_parser_wins_regardless_of_order():
    probabilities = {"has_merged_cells": 0.9, "has_chart": 0.6}
    assert pick_parser(probabilities, [MERGED, CHART], "r-1-mini") == "llamaparse-agentic-plus"
    assert pick_parser(probabilities, [CHART, MERGED], "r-1-mini") == "llamaparse-agentic-plus"


def test_only_matched_rules_count():
    assert pick_parser({"has_merged_cells": 0.9, "has_chart": 0.1}, [MERGED, CHART], "r-1-mini") == "r-1"


def test_nothing_matched_returns_default_parser():
    assert pick_parser({"has_merged_cells": 0.1, "has_chart": 0.1}, [MERGED, CHART], "r-1-mini") == "r-1-mini"


def test_no_rules_returns_default_parser():
    assert pick_parser({"has_chart": 1.0}, [], "r-1") == "r-1"


def test_equal_cost_keeps_the_earlier_rule():
    first, second = Rule("a", 0.5, "r-1"), Rule("b", 0.5, "r-1")
    assert pick_parser({"a": 1, "b": 1}, [first, second], "r-1-mini") == "r-1"


def test_question_without_probability_is_error_even_when_other_rules_match():
    with pytest.raises(RouterError, match="has_chart"):
        pick_parser({"has_merged_cells": 0.9}, [MERGED, CHART], "r-1-mini")


@pytest.mark.parametrize(
    ("rules", "default"),
    [([Rule("has_chart", 0.5, "other")], "r-1-mini"), ([MERGED], "other")],
)
def test_unknown_parser_name_is_error_even_when_unmatched(rules, default):
    with pytest.raises(RouterError, match="알 수 없는 모델"):
        pick_parser({"has_chart": 0.0, "has_merged_cells": 0.0}, rules, default)

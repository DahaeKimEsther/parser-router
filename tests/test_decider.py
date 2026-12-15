import pytest

from parser_router.decider import CHART_MODEL, Decision, decide, review, route


def test_every_page_goes_to_mini_for_now(tmp_path):
    decision = decide(tmp_path / "doc.pdf", 1)
    assert decision.model == "r-1-mini"
    assert decision.reasons == ()


@pytest.mark.parametrize(
    "markdown",
    [
        '<table><tr><td colspan="2">1</td></tr></table>',
        "<TABLE><tr><TH ROWSPAN=3>1</TH></tr></TABLE>",
        "<table><tr><td class='x' colspan='12'>1</td></tr></table>",
    ],
)
def test_merged_cell_asks_for_r1(markdown):
    assert review(markdown) == Decision("r-1", ("complex_table",))


@pytest.mark.parametrize(
    "markdown",
    [
        "<table><tr><td>1</td></tr></table>",
        '<table><tr><td colspan="1" rowspan="1">1</td></tr></table>',
        "| a | b |\n|---|---|\n| 1 | 2 |",
        "a | b\n:--- | ---:\n1 | 2",
    ],
)
def test_simple_table_keeps_mini_result(markdown):
    assert review(markdown) is None
    assert route(markdown) == Decision("r-1-mini", ("simple_table",))


@pytest.mark.parametrize("markdown", ["# 제목\n\n본문", "앞\n\n---\n\n뒤", "A | B 중 하나", "<b>table</b> of contents", "colspan=2 설명"])
def test_no_table_keeps_mini_result(markdown):
    assert review(markdown) is None
    assert route(markdown) == Decision("r-1-mini", ("no_table",))


def test_chart_goes_to_llamaparse_even_with_complex_table():
    assert route("본문", has_chart=True) == Decision(CHART_MODEL, ("chart",))
    assert route('<table><td colspan="2"></td></table>', has_chart=True) == Decision(CHART_MODEL, ("chart", "complex_table"))

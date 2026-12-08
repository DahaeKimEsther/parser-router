import pytest

from parser_router.decider import Decision, decide, review, route


def test_every_page_goes_to_mini_for_now(tmp_path):
    decision = decide(tmp_path / "doc.pdf", 1)
    assert decision.model == "r-1-mini"
    assert decision.reasons == ()


@pytest.mark.parametrize(
    "markdown",
    [
        "<table><tr><td>1</td></tr></table>",
        '앞글\n<TABLE class="x">\n</TABLE>',
        "| a | b |\n|---|---|\n| 1 | 2 |",
        "a | b\n:--- | ---:\n1 | 2",
        "| a |\n| --- |\n| 1 |",
    ],
)
def test_table_in_mini_result_asks_for_r1(markdown):
    assert review(markdown) == Decision("r-1", ("table",))


@pytest.mark.parametrize("markdown", ["# 제목\n\n본문", "앞\n\n---\n\n뒤", "A | B 중 하나", "<b>table</b> of contents"])
def test_no_table_keeps_mini_result(markdown):
    assert review(markdown) is None


def test_route_marks_mini_result_as_no_table():
    assert route("일반 본문") == Decision("r-1-mini", ("no_table",))


def test_route_preserves_table_reason():
    assert route("<table></table>") == Decision("r-1", ("table",))

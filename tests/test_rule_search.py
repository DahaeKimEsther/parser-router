import json
from unittest.mock import patch

import pytest

from parser_router.jev import Answers
from parser_router.questions import Question
from parser_router.reducto import ParsedPage
from parser_router.rule_search import (
    SampleData,
    box_difference,
    find_rule,
    load_samples,
    page_difference,
    sample_difference,
    table_score,
    word_f1,
)
from parser_router.rules import Rule, pick_parser
from parser_router.sampling import SamplePage, collect_samples

CHEAP, EXPENSIVE = "r-1-mini", "r-1"
SAME, OTHER = "a b c d", "w x y z"


def page(name, differs, **probabilities):
    return SampleData(name, OTHER if differs else SAME, SAME, probabilities, 0.0001)


def test_word_f1_values():
    assert word_f1("Hello, World 12", "hello world 12") == 1.0
    assert word_f1("a b", "c d") == 0.0
    assert word_f1("", "<br>") == 1.0
    assert word_f1("a b c d", "a b") == pytest.approx(2 / 3)
    assert word_f1("a a b", "a b b") == pytest.approx(2 / 3)
    table = "| a | b |\n|---|---|\n| 1 | 2 |"
    assert word_f1(table, "<table><tr><td>a</td><td>b</td></tr><tr><td>1</td><td>2</td></tr></table>") == 1.0
    assert word_f1("see [x](http://e.com/p)", "see x") == 1.0


def test_page_difference_uses_given_score_function():
    assert page_difference("a", "b") == 1.0
    assert page_difference("a", "b", score=lambda reference, candidate: 0.25) == 0.75


def test_table_difference_counts_when_words_are_same():
    table = "| 항목 | 상반기 | 하반기 |\n|---|---|---|\n| 매출 | 10 | 20 |"
    swapped = "| 항목 | 상반기 | 하반기 |\n|---|---|---|\n| 매출 | 20 | 10 |"
    assert word_f1(table, swapped) == 1.0
    assert table_score("글만", "글만") is None
    assert page_difference(table, table) == pytest.approx(0)
    assert page_difference(table, swapped) > 0.05


def test_sample_difference_uses_boxes_only_when_both_have_them():
    left = [{"label": "Text", "x": 0, "y": 0, "w": 0.5, "h": 1}]
    right = [{"label": "Text", "x": 0.5, "y": 0, "w": 0.5, "h": 1}]
    assert sample_difference(SampleData("p", SAME, SAME, {}, 0, cheap_boxes=right, expensive_boxes=left)) == 1.0
    assert sample_difference(SampleData("p", SAME, SAME, {}, 0, expensive_boxes=left)) == 0.0


def test_box_difference():
    def box(x, y, w, h):
        return {"label": "Text", "x": x, "y": y, "w": w, "h": h}

    half = box(0, 0, 0.5, 1)
    assert box_difference([], []) == 0.0
    assert box_difference([half], []) == 1.0
    assert box_difference([half], [half, half]) == pytest.approx(0)  # 겹친 상자는 한 번만 센다
    assert box_difference([half], [box(0, 0, 0.5, 0.5), box(0, 0.5, 0.5, 0.5)]) == pytest.approx(0)  # 나눈 개수는 무관
    assert box_difference([half], [box(0.25, 0, 0.5, 1)]) == pytest.approx(1 - 0.25 / 0.75)
    assert box_difference([half], [box(0.5, 0, 0.5, 1)]) == pytest.approx(1)


def known_answer_samples():
    # 쪽 0, 1만 싼 파서가 다르다. A는 정확히 그 쪽들에 높고(A2는 똑같이 높음), B는 쪽 2에도 높다.
    return [
        page("p0", True, A=0.9, A2=0.9, B=0.9),
        page("p1", True, A=0.9, A2=0.9, B=0.9),
        page("p2", False, A=0.1, A2=0.1, B=0.9),
        page("p3", False, A=0.1, A2=0.1, B=0.1),
    ]


def test_known_answer_with_tolerance_zero_picks_fewest_sent_then_fewest_questions_then_id():
    result = find_rule(known_answer_samples(), 0, CHEAP, EXPENSIVE)
    assert result.found and result.rules == [Rule("A", 0.3, EXPENSIVE)]
    assert (result.pages, result.sent, result.mean_difference) == (4, 2, 0.0)
    assert result.cost_with_rule == pytest.approx(4 * 0.001 + 4 * 0.0001 + 2 * 0.01)
    assert result.cost_expensive_only == pytest.approx(0.04) and result.cost_cheap_only == pytest.approx(0.004)
    assert result.savings == pytest.approx(1 - 0.0244 / 0.04)
    assert "다른 문서" in result.note
    probabilities = {"A": 0.9, "A2": 0.9, "B": 0.9}
    assert pick_parser(probabilities, result.rules, CHEAP) == EXPENSIVE


def test_huge_tolerance_sends_nothing_and_returns_empty_rules():
    result = find_rule(known_answer_samples(), 1.0, CHEAP, EXPENSIVE)
    assert result.found and result.rules == [] and result.sent == 0
    assert result.cost_with_rule == pytest.approx(0.004) and result.savings == pytest.approx(0.9)


def test_tolerance_between_zero_and_all_allows_some_misses():
    # 쪽 0, 1의 차이가 1.0이라 평균 차이 허용 0.5이면 둘 중 하나만 보내도 된다.
    samples = [page("p0", True, A=0.9), page("p1", True, A=0.1), page("p2", False, A=0.1), page("p3", False, A=0.1)]
    result = find_rule(samples, 0.25, CHEAP, EXPENSIVE)
    assert result.sent == 1 and result.mean_difference == pytest.approx(0.25)


def test_too_few_pages_is_refused_with_reason():
    result = find_rule([page("p0", True, A=0.9)], 0, CHEAP, EXPENSIVE)
    assert not result.found and result.rules == [] and "1쪽" in result.reason and "최소 2쪽" in result.reason
    assert result.sent is None and result.cost_with_rule is None


def test_no_rule_within_tolerance_reports_closest_difference():
    samples = [page("p0", True, A=0.1), page("p1", True, A=0.1), page("p2", False, A=0.1)]
    result = find_rule(samples, 0, CHEAP, EXPENSIVE)
    assert not result.found and result.rules == [] and "0.6667" in result.reason


def test_no_gain_when_rule_costs_more_than_expensive_parser_alone():
    samples = [SampleData(f"p{i}", OTHER, SAME, {"A": 0.9}, 0.02) for i in range(3)]
    result = find_rule(samples, 0, CHEAP, EXPENSIVE)
    assert not result.found and result.rules == [] and "이득이 없습니다" in result.reason
    assert result.sent == 3 and result.cost_with_rule == pytest.approx(3 * 0.001 + 3 * 0.02 + 3 * 0.01)


def test_savings_count_one_jev_call_per_page_not_search_calls():
    # 반복하며 Jev를 여러 번 불러 합계가 0.0009가 됐어도, 규칙을 새로 적용하는 쪽은 한 번(0.0001)만 낸다.
    samples = [SampleData(f"p{i}", OTHER if i < 2 else SAME, SAME, {"A": 0.9 if i < 2 else 0.1}, 0.0009, 0.0001) for i in range(4)]
    result = find_rule(samples, 0, CHEAP, EXPENSIVE)
    assert result.sent == 2 and result.cost_with_rule == pytest.approx(4 * 0.001 + 4 * 0.0001 + 2 * 0.01)


def test_same_input_gives_same_result():
    assert find_rule(known_answer_samples(), 0, CHEAP, EXPENSIVE) == find_rule(known_answer_samples(), 0, CHEAP, EXPENSIVE)


def test_load_samples_reads_saved_store_and_skips_changed_questions(tmp_path):
    pdfs = []
    for index in range(3):
        pdf = tmp_path / f"d{index}.pdf"
        pdf.write_bytes(b"%PDF-" + bytes([index]))
        pdfs.append(pdf)
    questions = (Question("q1", "i", "t", "f"), Question("q2", "i", "t", "f"))
    store = tmp_path / "store"

    def parse(name, page_pdf, key, *, on_job, job_id):
        return ParsedPage(f"{name} text")

    def ask(markdown, figures, asked, key):
        return Answers({q.id: 0.6 for q in asked}, 0.0002)

    with patch("parser_router.sampling.extract_page", lambda pdf, number: b"x"):
        collect_samples([SamplePage(p, 1) for p in pdfs], CHEAP, EXPENSIVE, questions, {"REDUCTO_API_KEY": "k"}, "j", store,
                        lambda e: True, parse=parse, ask=ask)
    loaded = load_samples(store, CHEAP, EXPENSIVE, questions)
    assert loaded.skipped == 0 and len(loaded.pages) == 3
    first = loaded.pages[0]
    assert (first.cheap_text, first.expensive_text) == ("r-1-mini text", "r-1 text")
    assert first.probabilities == {"q1": 0.6, "q2": 0.6} and first.jev_cost == pytest.approx(0.0002)

    # 질문을 더해 다시 물으면 합계만 늘고, 한 번 부른 비용은 처음 값으로 남는다.
    more = (*questions, Question("q3", "i", "t", "f"))
    with patch("parser_router.sampling.extract_page", lambda pdf, number: b"x"):
        collect_samples([SamplePage(p, 1) for p in pdfs], CHEAP, EXPENSIVE, more, {"REDUCTO_API_KEY": "k"}, "j", store,
                        lambda e: True, parse=parse, ask=ask)
    again = load_samples(store, CHEAP, EXPENSIVE, more).pages[0]
    assert (again.jev_cost, again.jev_call_cost) == (pytest.approx(0.0004), pytest.approx(0.0002))

    # 질문이 바뀐 쪽은 건너뛰고 건너뛴 수를 알린다. 한 쪽의 글이 없어도 건너뛴다.
    changed = (Question("q1", "다른 질문", "t", "f"), questions[1])
    assert load_samples(store, CHEAP, EXPENSIVE, changed).skipped == 3
    next(store.glob(f"*.{EXPENSIVE}.md")).unlink()
    partial = load_samples(store, CHEAP, EXPENSIVE, questions)
    assert (len(partial.pages), partial.skipped) == (2, 1)
    assert json.loads(next(store.glob("*.json")).read_text(encoding="utf-8"))["jev"]["answers"]["q1"]["probability"] == 0.6


def test_old_store_without_boxes_still_loads(tmp_path):
    pdf = tmp_path / "d.pdf"
    pdf.write_bytes(b"%PDF-1")
    questions = (Question("q1", "i", "t", "f"),)
    store = tmp_path / "store"
    with patch("parser_router.sampling.extract_page", lambda pdf, number: b"x"):
        collect_samples([SamplePage(pdf, 1)], CHEAP, EXPENSIVE, questions, {"REDUCTO_API_KEY": "k"}, "j", store, lambda e: True,
                        parse=lambda name, page_pdf, key, *, on_job, job_id: ParsedPage(f"{name} text"),
                        ask=lambda markdown, figures, asked, key: Answers({q.id: 0.6 for q in asked}, 0.0002))
    record_path = next(store.glob("*.json"))
    record = json.loads(record_path.read_text(encoding="utf-8"))
    for parse in record["parses"].values():
        parse.pop("boxes")  # 이 기능 전에 저장한 쪽에는 boxes가 없다
    record_path.write_text(json.dumps(record), encoding="utf-8")
    loaded = load_samples(store, CHEAP, EXPENSIVE, questions)
    assert (len(loaded.pages), loaded.skipped) == (1, 0)


def test_못_찾으면_가장_가까웠던_규칙을_함께_돌려준다():
    samples = [
        SampleData("a", "x", "w w w w", {"q": 0.9}, 0.0001),
        SampleData("b", "x", "w w w w", {"q": 0.1}, 0.0001),
    ]
    result = find_rule(samples, 0.1, "r-1-mini", "r-1")
    assert not result.found and result.rules == []
    near = result.closest
    assert not near.found and [r.question for r in near.rules] == ["q"]
    assert near.sent == 1 and near.mean_difference == 0.5 and near.cost_with_rule == 0.002 + 0.0002 + 0.01


def test_찾으면_가장_가까웠던_규칙은_없다():
    samples = [SampleData(name, "w", "w", {"q": 0.1}, 0.0001) for name in ("a", "b")]
    assert find_rule(samples, 0.1, "r-1-mini", "r-1").closest is None

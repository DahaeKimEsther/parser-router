import logging
from unittest.mock import patch

import pytest
from test_question_loop import NEW, World
from test_sampling import JEV_KEY, KEYS, QUESTIONS, Fakes

from parser_router.progress import STOP_REASON, Stopped
from parser_router.question_loop import Generated
from parser_router.sampling import SamplePage, collect_samples


@pytest.fixture(autouse=True)
def fake_extract_page():
    # 시험용 PDF 데이터 없이도 돈다: 쪽 PDF를 잘라내는 함수만 바꾼다
    with patch("parser_router.sampling.extract_page", lambda pdf, number: b"page"):
        yield


def pages_of(tmp_path, count):
    pdfs = []
    for index in range(count):
        pdf = tmp_path / f"d{index}.pdf"
        pdf.write_bytes(b"%PDF-" + bytes([index]))
        pdfs.append(SamplePage(pdf, 1))
    return pdfs


def collect(tmp_path, count, fakes, **kwargs):
    return collect_samples(pages_of(tmp_path, count), "r-1-mini", "r-1", QUESTIONS, KEYS, JEV_KEY, tmp_path / "store",
                           lambda e: True, parse=fakes.parse, ask=fakes.ask, **kwargs)


def types(events):
    return [event["type"] for event in events]


# ---- collect_samples ----

@pytest.mark.usefixtures("sequential")
def test_collect_emits_page_events_in_order_with_page_cost(tmp_path):
    events = []
    collect(tmp_path, 2, Fakes(), on_progress=events.append)
    assert types(events) == ["page_start", "page_done", "page_start", "page_done"]
    assert events[0] == {"type": "page_start", "page": 1, "pages": 2}
    assert events[3]["page"] == 2 and events[3]["pages"] == 2 and events[3]["cost_usd"] > 0
    assert set(events[1]) == {"type", "page", "pages", "cost_usd", "parser_usd", "jev_usd"}  # 파일 이름·글·키가 없다
    done = events[1]
    assert set(done["parser_usd"]) == {"r-1-mini", "r-1"} and done["jev_usd"] > 0
    assert done["cost_usd"] == pytest.approx(sum(done["parser_usd"].values()) + done["jev_usd"])


@pytest.mark.usefixtures("sequential")
def test_skipped_stored_pages_still_report_progress_with_zero_cost(tmp_path):
    fakes = Fakes()
    collect(tmp_path, 2, fakes)
    events = []
    collect(tmp_path, 2, fakes, on_progress=events.append)
    assert types(events) == ["page_start", "page_done", "page_start", "page_done"]
    dones = [e for e in events if e["type"] == "page_done"]
    assert [e["cost_usd"] for e in dones] == [0, 0]
    assert all(e["parser_usd"] == {} and e["jev_usd"] == 0 for e in dones)


@pytest.mark.usefixtures("sequential")
def test_should_stop_is_asked_only_between_pages_after_saving(tmp_path):
    fakes, asked = Fakes(), []

    def should_stop():
        asked.append(len(fakes.parse_calls))  # 물을 때까지 파싱한 횟수
        return False

    collect(tmp_path, 3, fakes, should_stop=should_stop)
    assert asked == [2, 4]  # 쪽 1, 2 뒤에만. 마지막 쪽 뒤에는 묻지 않는다. 쪽 하나가 파싱 2번


@pytest.mark.usefixtures("sequential")
def test_stop_keeps_saved_pages_emits_stopped_and_resume_continues(tmp_path):
    fakes, events = Fakes(), []
    with pytest.raises(Stopped):
        collect(tmp_path, 3, fakes, on_progress=events.append, should_stop=lambda: True)
    assert types(events) == ["page_start", "page_done", "stopped"]
    assert events[-1] == {"type": "stopped", "stop_reason": STOP_REASON}
    assert len(fakes.parse_calls) == 2 and len(list((tmp_path / "store").glob("*.json"))) == 1  # 쪽 1만 저장
    resumed = collect(tmp_path, 3, fakes)
    assert len(resumed) == 3 and len(fakes.parse_calls) == 6  # 쪽 2, 3만 새로 파싱
    assert [r.cost_usd == 0 for r in resumed] == [True, False, False]


def test_callback_exceptions_do_not_kill_collect_and_are_logged(tmp_path, caplog):
    def boom(*args):
        raise RuntimeError("콜백 고장")

    fakes = Fakes()
    with caplog.at_level(logging.ERROR, logger="parser_router.progress"):
        results = collect(tmp_path, 2, fakes, on_progress=boom, should_stop=boom)
    assert len(results) == 2  # should_stop이 던지면 멈추지 않는다
    assert "on_progress 콜백이 예외" in caplog.text and "should_stop 콜백이 예외" in caplog.text
    assert "secret" not in caplog.text


# ---- search_rule ----

def test_search_rule_event_order_over_two_iterations(tmp_path):
    world, events = World(tmp_path, catching={"q_new"}, generated=[Generated([NEW], 0.002)]), []
    result = world.run(on_progress=events.append)
    assert result.found and not result.stopped
    order = types(events)
    assert order[0] == "iteration_start" and events[0] == {"type": "iteration_start", "iteration": 1, "max_iterations": 3, "questions": 1}
    first_done = order.index("iteration_done")
    assert order[first_done:first_done + 3] == ["iteration_done", "questions_generating", "questions_added"]
    assert events[first_done + 2] == {"type": "questions_added", "iteration": 1, "count": 1, "cost_usd": 0.002}
    assert events[first_done + 3]["type"] == "iteration_start" and events[first_done + 3]["questions"] == 2
    assert order[-1] == "iteration_done" and events[-1]["iteration"] == 2 and events[-1]["savings"] == result.savings
    assert order.count("page_done") == 8 and "stopped" not in order


@pytest.mark.usefixtures("sequential")
def test_search_rule_stop_between_pages_returns_stopped_result_and_resumes(tmp_path):
    world = World(tmp_path, catching={"q_base"})
    result = world.run(should_stop=lambda: True)
    assert result.stopped and result.stop_reason == STOP_REASON and result.rule is None and result.iterations == 0
    assert len(list(world.store.glob("*.json"))) == 1 and world.generate_calls == []
    resumed = world.run()
    assert resumed.found and not resumed.stopped and len(list(world.store.glob("*.json"))) == 4


def test_search_rule_asks_stop_at_iteration_end_before_paid_question_generation(tmp_path):
    world, events = World(tmp_path), []
    answers = iter([False, False, False, True])  # 반복 1의 쪽 사이 3번은 계속, 반복 끝에서 중단
    result = world.run(should_stop=lambda: next(answers), on_progress=events.append)
    assert result.stopped and result.iterations == 1 and result.rule is not None  # 첫 반복 결과는 남는다
    assert world.generate_calls == []
    assert types(events)[-2:] == ["iteration_done", "stopped"] and "questions_generating" not in types(events)


def test_search_rule_callback_exceptions_do_not_kill_engine(tmp_path, caplog):
    def boom(*args):
        raise RuntimeError("콜백 고장")

    world = World(tmp_path, catching={"q_base"})
    with caplog.at_level(logging.ERROR, logger="parser_router.progress"):
        result = world.run(on_progress=boom, should_stop=boom)
    assert result.found and not result.stopped and "콜백이 예외" in caplog.text

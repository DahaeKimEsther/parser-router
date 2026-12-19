"""Jev와 LlamaParse 연동. 가짜 응답만 쓰고 실제 API는 부르지 않는다."""

import io
import json
import urllib.error
from dataclasses import replace

import pytest

from parser_router import llamaparse
from parser_router.errors import RouterError
from parser_router.jev import ask, judge_chart
from parser_router.questions import BY_ID, HAS_CHART, QUESTIONS
from parser_router.reducto import Box


def opener_of(requests, *bodies):
    replies = iter(bodies)

    def opener(request, timeout):
        requests.append(request)
        return io.BytesIO(json.dumps(next(replies)).encode())

    return opener


@pytest.mark.parametrize(("probability", "has_chart"), [(0.9, True), (0.5, True), (0.49, False)])
def test_jev_sends_text_only_and_reads_probability(probability, has_chart):
    requests = []
    reply = {"model": "jev-1.14.0", "answers": {"has_chart": {"type": "noul", "noul": probability}}, "usage": {"input_tokens": 1000, "output_tokens": 5}}
    result = judge_chart("본문", ("막대 그래프",), "key", opener=opener_of(requests, reply))

    assert (result.has_chart, result.probability) == (has_chart, probability)
    assert result.cost_usd == pytest.approx(0.000042)
    (request,) = requests
    assert request.full_url == "https://api.typesafe.ai/v1/systemone"
    assert request.get_header("Authorization") == "Bearer key"
    payload = json.loads(request.data)
    assert set(payload) == {"model", "state", "questions"}  # 이미지(assets)는 보내지 않는다
    assert payload["questions"]["has_chart"]["type"] == "noul"
    assert payload["state"] == {"figure_descriptions": "막대 그래프", "page_text": "본문"}


def test_jev_unknown_response_is_router_error():
    with pytest.raises(RouterError, match="응답 형식"):
        judge_chart("본문", ("그림",), "key", opener=opener_of([], {"answers": {}}))


def test_jev_http_error_is_router_error():
    def opener(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "no", {}, io.BytesIO(b"bad key"))

    with pytest.raises(RouterError, match="HTTP 401"):
        judge_chart("본문", ("그림",), "key", opener=opener)


def test_llamaparse_uploads_then_polls_until_completed():
    requests, waits = [], []
    opener = opener_of(
        requests,
        {"id": "job-1", "status": "PENDING"},
        {"job": {"status": "RUNNING"}},
        {"job": {"status": "COMPLETED"}, "markdown": {"pages": [{"markdown": "# 차트"}]}},
    )
    assert llamaparse.parse_page(b"%PDF-x", "key", opener=opener, sleep=waits.append) == "# 차트"
    assert requests[0].full_url.endswith("/api/v2/parse/upload")
    assert b'"tier": "agentic_plus"' in requests[0].data and b"%PDF-x" in requests[0].data
    assert requests[1].full_url.endswith("/api/v2/parse/job-1?expand=markdown,items")
    assert waits == [llamaparse.POLL_SECONDS]


def test_llamaparse_failed_job_is_router_error():
    opener = opener_of([], {"id": "job-1"}, {"job": {"status": "FAILED", "error_message": "깨진 파일"}})
    with pytest.raises(RouterError, match="깨진 파일"):
        llamaparse.parse_page(b"%PDF-x", "key", opener=opener)


@pytest.mark.parametrize(
    "poll_reply",
    [{"unexpected": 1}, {"job": {"status": "COMPLETED"}}, urllib.error.URLError("offline")],
)
def test_llamaparse_reports_job_id_when_polling_goes_wrong(poll_reply):
    replies = iter([{"id": "job-1"}, poll_reply])
    jobs = []

    def opener(request, timeout):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return io.BytesIO(json.dumps(reply).encode())

    with pytest.raises(RouterError, match="job-1"):
        llamaparse.parse_page(b"%PDF-x", "key", opener=opener, on_job=jobs.append)
    assert jobs == ["job-1"]


def test_llamaparse_with_job_id_only_polls():
    requests = []
    opener = opener_of(requests, {"job": {"status": "COMPLETED"}, "markdown": {"pages": [{"markdown": "# 차트"}]}})
    assert llamaparse.parse_page(b"", "key", opener=opener, job_id="job-1") == "# 차트"
    (request,) = requests
    assert request.full_url.endswith("/api/v2/parse/job-1?expand=markdown,items")


def test_llamaparse_requests_items_and_hands_over_response():
    requests, responses = [], []
    reply = {"job": {"status": "COMPLETED"}, "markdown": {"pages": [{"markdown": "# 차트"}]}, "items": {"pages": []}}
    llamaparse.parse_page(b"", "key", opener=opener_of(requests, reply), job_id="job-1", on_result=responses.append)
    assert requests[0].full_url.endswith("?expand=markdown,items")
    assert responses == [reply]


def test_judge_chart_sends_the_same_request_body_as_before():
    requests = []
    reply = {"answers": {"has_chart": {"noul": 0.9}}, "usage": {"input_tokens": 1000}}
    judge_chart("본문", ("그림 1", "그림 2"), "key", opener=opener_of(requests, reply))
    expected = {
        "model": "jev-1.14.0",
        "state": {"figure_descriptions": "그림 1\n그림 2", "page_text": "본문"},
        "questions": {
            "has_chart": {
                "type": "noul",
                "instructions": "Is at least one figure on this page a chart or graph that plots data values?",
                "criteria": {
                    "true": "A bar, line, pie, scatter or similar chart that presents numeric data",
                    "false": "Only photos, logos, icons, illustrations, maps or diagrams without plotted data",
                },
            }
        },
    }
    assert requests[0].data == json.dumps(expected).encode()


def test_ask_sends_several_questions_in_one_request():
    requests = []
    reply = {
        "answers": {"has_table": {"noul": 0.8}, "has_merged_cells": {"noul": 0.1}, "has_chart": {"noul": 0.6}},
        "usage": {"input_tokens": 2000},
    }
    questions = [BY_ID[name] for name in ("has_table", "has_merged_cells", "has_chart")]
    answers = ask("본문", (), questions, "key", opener=opener_of(requests, reply))

    assert answers.probabilities == {"has_table": 0.8, "has_merged_cells": 0.1, "has_chart": 0.6}
    assert answers.cost_usd == pytest.approx(0.000084)
    (request,) = requests
    payload = json.loads(request.data)
    assert list(payload["questions"]) == ["has_table", "has_merged_cells", "has_chart"]
    assert payload["questions"]["has_table"] == BY_ID["has_table"].payload()
    assert payload["state"] == {"figure_descriptions": "", "page_text": "본문"}


def test_ask_missing_answer_is_router_error():
    reply = {"answers": {"has_table": {"noul": 0.8}}, "usage": {"input_tokens": 1}}
    with pytest.raises(RouterError, match="응답 형식"):
        ask("본문", (), [BY_ID["has_table"], BY_ID["has_chart"]], "key", opener=opener_of([], reply))


def test_ask_without_key_is_router_error():
    with pytest.raises(RouterError, match="JEV_API_KEY"):
        ask("본문", (), QUESTIONS, "")


def test_default_questions_are_the_chosen_ones_with_unique_ids():
    assert [question.id for question in QUESTIONS] == [
        "has_table", "has_merged_cells", "multi_row_header", "blank_cells_in_table", "nested_table",
        "table_flattened_to_lines", "designed_layout", "handwritten_text", "has_chart",
    ]
    assert QUESTIONS[-1] is HAS_CHART and len(BY_ID) == len(QUESTIONS)


def test_question_digest_changes_with_content():
    question = BY_ID["has_table"]
    assert question.digest() == question.digest() and len(question.digest()) == 8
    assert replace(question, instructions=question.instructions + " ").digest() != question.digest()
    assert replace(question, true="x").digest() != question.digest()
    assert len({q.digest() for q in QUESTIONS}) == len(QUESTIONS)


def llama_items(width, height, items):
    return {"items": {"pages": [{"page_number": 1, "page_width": width, "page_height": height, "items": items}]}}


def test_llamaparse_boxes_are_converted_from_points_to_ratios():
    response = llama_items(200.0, 100.0, [
        {"type": "text", "bbox": [{"x": 20.0, "y": 10.0, "w": 100.0, "h": 50.0, "label": "paragraph_title", "confidence": 0.9}]},
        {"type": "table", "bbox": [{"x": 0.0, "y": 0.0, "w": 200.0, "h": 100.0}]},  # 라벨이 없으면 항목 type
        {"type": "list", "md": "-", "bbox": [{"x": 0, "y": 0, "w": 1, "h": 1}], "items": [
            {"type": "text", "bbox": [{"x": 100.0, "y": 50.0, "w": 20.0, "h": 10.0, "label": "text"}]}]},  # 묶음은 안의 항목
    ])
    assert llamaparse.boxes_of(response) == (
        Box("paragraph_title", 0.1, 0.1, 0.5, 0.5, 0.9),
        Box("table", 0.0, 0.0, 1.0, 1.0, None),
        Box("text", 0.5, 0.5, 0.1, 0.1, None),
    )


@pytest.mark.parametrize(
    "response",
    [{}, {"items": None}, {"items": {"pages": []}}, llama_items(None, 100.0, [{"type": "text", "bbox": [{"x": 1, "y": 1, "w": 1, "h": 1}]}]),
     llama_items(0, 100.0, [{"type": "text", "bbox": [{"x": 1, "y": 1, "w": 1, "h": 1}]}]), {"items": "깨짐"}],
)
def test_llamaparse_response_without_usable_boxes_gives_empty_tuple(response):
    assert llamaparse.boxes_of(response) == ()

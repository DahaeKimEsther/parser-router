"""Jev와 LlamaParse 연동. 가짜 응답만 쓰고 실제 API는 부르지 않는다."""

import io
import json
import urllib.error

import pytest

from parser_router import llamaparse
from parser_router.errors import RouterError
from parser_router.jev import judge_chart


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

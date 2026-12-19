"""Reducto 호출은 가짜 전송 함수로 시험한다. 실제 API는 부르지 않는다."""

import io
import json
import urllib.error

import pytest

from parser_router import reducto
from parser_router.errors import RouterError

PDF = b"%PDF-1.7 one page"  # 전송만 시험하므로 내용은 해석하지 않는다


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return io.BytesIO(json.dumps(response).encode())


def full(*contents):
    return {"result": {"type": "full", "chunks": [{"content": c} for c in contents]}}


def test_upload_then_parse_one_page():
    transport = FakeTransport({"file_id": "reducto://abc.pdf"}, full("# 제목", "본문"))
    markdown = reducto.parse_page(PDF, "r-1-mini", "key", opener=transport).markdown

    assert markdown == "# 제목\n\n본문"
    upload, parse = transport.requests
    assert upload.full_url == "https://platform.reducto.ai/upload"
    assert b'name="file"' in upload.data
    assert PDF in upload.data
    assert upload.get_header("Authorization") == "Bearer key"
    assert parse.full_url == "https://platform.reducto.ai/parse"
    assert json.loads(parse.data) == {
        "input": "reducto://abc.pdf",
        "settings": {"model": "r-1-mini"},
    }


def test_figure_blocks_are_returned_with_markdown():
    blocks = [{"type": "Text", "content": "본문"}, {"type": "Figure", "content": "막대 그래프"}]
    response = {"result": {"type": "full", "chunks": [{"content": "본문\n막대 그래프", "blocks": blocks}]}}
    parsed = reducto.parse_page(PDF, "r-1-mini", "key", opener=FakeTransport({"file_id": "a"}, response))
    assert parsed.figures == ("막대 그래프",)


def test_bare_file_id_gets_prefix():
    transport = FakeTransport({"file_id": "abc.pdf"}, full("x"))
    reducto.parse_page(PDF, "r-1", "key", opener=transport)
    assert json.loads(transport.requests[1].data)["input"] == "reducto://abc.pdf"


@pytest.mark.parametrize("payload", [[{"content": "큰 결과"}], {"chunks": [{"content": "큰 결과"}]}])
def test_url_result_is_fetched_without_auth(payload):
    transport = FakeTransport(
        {"file_id": "reducto://a"}, {"result": {"type": "url", "url": "https://example.com/r.json"}}, payload
    )
    assert reducto.parse_page(PDF, "r-1", "key", opener=transport).markdown == "큰 결과"
    assert transport.requests[2].get_header("Authorization") is None


@pytest.mark.parametrize(
    "response",
    [full(), full("  "), {"unexpected": 1}],
)
def test_empty_or_unknown_result_fails(response):
    transport = FakeTransport({"file_id": "reducto://a"}, response)
    with pytest.raises(RouterError):
        reducto.parse_page(PDF, "r-1", "key", opener=transport)


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"bad key")),
        urllib.error.URLError("offline"),
        TimeoutError("slow"),
    ],
)
def test_network_errors_become_router_error(error):
    with pytest.raises(RouterError, match="Reducto"):
        reducto.parse_page(PDF, "r-1", "key", opener=FakeTransport(error))


def block(kind, left, top, width, height, parse_confidence=1.0):
    return {
        "type": kind, "content": kind, "bbox": {"left": left, "top": top, "width": width, "height": height, "page": 1, "original_page": 1},
        "granular_confidence": {"parse_confidence": parse_confidence},
    }


def test_blocks_become_ratio_boxes_with_original_label():
    blocks = [block("Section Header", 0.1, 0.2, 0.5, 0.05), block("Table", 0.1, 0.3, 0.8, 0.4, None)]
    transport = FakeTransport({"file_id": "reducto://abc.pdf"}, {"result": {"type": "full", "chunks": [{"content": "본문", "blocks": blocks}]}})
    boxes = reducto.parse_page(PDF, "r-1", "key", opener=transport).boxes
    assert boxes == (reducto.Box("Section Header", 0.1, 0.2, 0.5, 0.05, 1.0), reducto.Box("Table", 0.1, 0.3, 0.8, 0.4, None))


def test_response_without_bbox_gives_empty_boxes_and_bad_blocks_are_skipped():
    plain = FakeTransport({"file_id": "reducto://abc.pdf"}, full("본문"))
    assert reducto.parse_page(PDF, "r-1", "key", opener=plain).boxes == ()
    blocks = [{"type": "Text", "content": "x"}, {"type": "Text", "bbox": {"left": "abc"}}, block("Text", 0, 0, 1, 1)]
    mixed = FakeTransport({"file_id": "reducto://abc.pdf"}, {"result": {"type": "full", "chunks": [{"content": "본문", "blocks": blocks}]}})
    assert [b.label for b in reducto.parse_page(PDF, "r-1", "key", opener=mixed).boxes] == ["Text"]

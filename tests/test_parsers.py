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


def _fake_llama(calls):
    def parse_page(page_pdf, key, on_job, job_id, on_result):
        calls.append(("llama", key, job_id))
        on_result({"items": {"pages": [{"page_width": 200.0, "page_height": 100.0, "items": [
            {"type": "text", "bbox": [{"x": 20.0, "y": 10.0, "w": 100.0, "h": 50.0, "label": "text"}]}]}]}})
        return "b"

    return parse_page


def test_every_parser_is_called_as_parse_page_pdf_key(monkeypatch):
    from parser_router import llamaparse, reducto
    from parser_router.reducto import ParsedPage

    calls = []
    monkeypatch.setattr(reducto, "parse_page", lambda page_pdf, model, key: calls.append(("reducto", model, key)) or ParsedPage("a", ("그림",)))
    monkeypatch.setattr(llamaparse, "parse_page", _fake_llama(calls))
    jobs = []
    for name in PARSERS:
        PARSERS[name].parse(b"pdf", "k", on_job=jobs.append, job_id="job-9")
    assert calls == [("reducto", "r-1-mini", "k"), ("reducto", "r-1", "k"), ("llama", "k", "job-9")]
    assert PARSERS["llamaparse-agentic-plus"].parse(b"pdf", "k").markdown == "b"
    llama_boxes = PARSERS["llamaparse-agentic-plus"].parse(b"pdf", "k").boxes
    assert [(b.label, b.x, b.y, b.w, b.h) for b in llama_boxes] == [("text", 0.1, 0.1, 0.5, 0.5)]

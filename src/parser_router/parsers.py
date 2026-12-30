"""파서 목록. 파서의 이름, 키 이름(환경 변수), 쪽당 비용(USD, 목록 가격), 호출 함수를 한곳에 둔다.

모든 파서는 `parse(page_pdf, key, *, on_job, job_id) -> ParsedPage` 모양이다.
`on_job(작업 ID)`와 `job_id`는 작업을 만들고 기다리는 파서(LlamaParse)만 쓰고, 나머지는 무시한다.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass

from parser_router import llamaparse, reducto
from parser_router.errors import RouterError
from parser_router.reducto import ParsedPage


def _no_job(job_id: str) -> None:
    pass


def _reducto(model: str) -> Callable[..., ParsedPage]:
    def parse(page_pdf: bytes, key: str, *, on_job: Callable[[str], None] = _no_job, job_id: str | None = None) -> ParsedPage:
        return reducto.parse_page(page_pdf, model, key)

    return parse


def _llamaparse(page_pdf: bytes, key: str, *, on_job: Callable[[str], None] = _no_job, job_id: str | None = None) -> ParsedPage:
    responses: list[dict] = []
    markdown = llamaparse.parse_page(page_pdf, key, on_job=on_job, job_id=job_id, on_result=responses.append)
    return ParsedPage(markdown, boxes=llamaparse.boxes_of(responses[0]) if responses else ())


@dataclass(frozen=True)
class Parser:
    name: str
    key_name: str
    cost_per_page: float
    parse: Callable[..., ParsedPage]
    slots: threading.Semaphore | None = None  # 서버 전체의 동시 호출 수 제한. None이면 제한 없음


PARSERS = {
    parser.name: parser
    for parser in (
        Parser("r-1-mini", "REDUCTO_API_KEY", 1 / 1000, _reducto("r-1-mini")),
        Parser("r-1", "REDUCTO_API_KEY", 10 / 1000, _reducto("r-1")),
        # 쪽당 25크레딧, 종량제 1,000크레딧에 $1.50 (LlamaParse 가격 문서, 2026-12-11)
        Parser("llamaparse-agentic-plus", "LLAMA_CLOUD_API_KEY", 25 * 1.50 / 1000, _llamaparse,
               threading.Semaphore(5)),  # 종량제의 동시 작업 한도(developers.llamaindex.ai, 2026-12-30)
    )
}


def get_parser(name: str) -> Parser:
    try:
        return PARSERS[name]
    except KeyError as error:
        raise RouterError(f"알 수 없는 모델입니다: {name}. 가능한 이름: {', '.join(PARSERS)}") from error

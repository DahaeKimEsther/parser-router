"""파서 목록. 파서의 이름, 키 이름(환경 변수), 쪽당 비용(USD, 목록 가격)을 한곳에 둔다."""

from dataclasses import dataclass

from parser_router.errors import RouterError


@dataclass(frozen=True)
class Parser:
    name: str
    key_name: str
    cost_per_page: float


PARSERS = {
    parser.name: parser
    for parser in (
        Parser("r-1-mini", "REDUCTO_API_KEY", 1 / 1000),
        Parser("r-1", "REDUCTO_API_KEY", 10 / 1000),
        # 쪽당 25크레딧, 종량제 1,000크레딧에 $1.50 (LlamaParse 가격 문서, 2026-12-11)
        Parser("llamaparse-agentic-plus", "LLAMA_CLOUD_API_KEY", 25 * 1.50 / 1000),
    )
}


def get_parser(name: str) -> Parser:
    try:
        return PARSERS[name]
    except KeyError as error:
        raise RouterError(f"알 수 없는 모델입니다: {name}") from error

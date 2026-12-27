"""엔진 입구. 서버는 `SearchEngine`만 알고, 진짜 엔진(`RealEngine`)과 모의 실행기(`mock_runner.MockRunner`)가 같은 모양을 쓴다.

이벤트 이름과 값은 `parser_router.progress`와 같다. 모의 실행기는 별도 파일에 있고 기본 서버는 쓰지 않는다.
`RealEngine`은 `question_loop.search_rule`을 그대로 부른다(엔진 모듈은 건드리지 않는다).
"""

import json
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol

from parser_router import question_loop
from parser_router.questions import QUESTIONS
from parser_router.sampling import Estimate, SamplePage, estimate_cost

OnProgress = Callable[[dict], None]  # 이벤트 하나(`type`과 값들). 번호 `n`은 서버가 붙인다
ShouldStop = Callable[[], bool]  # 쪽 하나를 끝낼 때마다 확인한다


@dataclass(frozen=True)
class PageRef:
    file: str  # 올릴 때의 파일 이름
    page: int  # 1부터


@dataclass(frozen=True)
class SearchSpec:
    """작업 설정. 키는 없다(저장소에 두어도 안전하다)."""

    pages: tuple[PageRef, ...]
    cheap: str
    expensive: str
    tolerance: float
    max_iterations: int
    max_jev_usd: float | None


@dataclass(frozen=True)
class SearchRequest:
    spec: SearchSpec
    samples: tuple[SamplePage, ...]  # spec.pages와 같은 순서, 서버에 저장된 PDF 경로
    store_dir: Path  # 작업마다 따로. 이어하기는 같은 폴더를 다시 쓴다


@dataclass(frozen=True, repr=False)
class Secrets:
    """사용자 키. 요청 처리와 작업 실행 동안 메모리에만 있다. 글로 찍혀도 값이 나오지 않게 repr을 막는다."""

    keys: Mapping[str, str] = field(default_factory=dict)
    jev_key: str = ""
    anthropic_key: str = ""

    def __repr__(self) -> str:
        return "Secrets(***)"

    def values(self) -> list[str]:
        return [value for value in (*self.keys.values(), self.jev_key, self.anthropic_key) if value]


class SearchStopped(Exception):
    """엔진이 `should_stop`에 따라 쪽 하나를 끝내고 멈췄다. 저장된 것은 남는다."""


class SearchEngine(Protocol):
    kind: str  # "real" 또는 "mock". 화면의 모의 결과 표시가 이 값을 따른다

    def estimate(self, samples: Sequence[SamplePage], cheap: str, expensive: str) -> Estimate: ...

    def search(self, request: SearchRequest, secrets: Secrets, on_progress: OnProgress, should_stop: ShouldStop) -> dict:
        """`result.json` 모양의 dict를 돌려준다. 중단하면 `SearchStopped`, 입력·외부 오류는 `RouterError`를 낸다."""
        ...


class RealEngine:
    """진짜 엔진. 키는 `search`의 인자로만 받아 엔진 함수에 넘기고 어디에도 저장하지 않는다. 유료 API를 부른다.

    `collect`와 `generate`는 시험에서 가짜 `parse`/`ask`/질문 만들기를 끼우는 자리다(`question_loop.search_rule`의 같은 이름 인자).
    비용 확인(`confirm`)은 서버가 작업을 받을 때 이미 거쳤으므로(`accepted_estimate_usd`) 여기서는 항상 통과시킨다.
    """

    kind = "real"

    def __init__(self, collect: Callable[..., list] | None = None, generate: Callable | None = None):
        self._overrides = {name: fn for name, fn in (("collect", collect), ("generate", generate)) if fn is not None}

    def estimate(self, samples: Sequence[SamplePage], cheap: str, expensive: str) -> Estimate:
        return estimate_cost(samples, cheap, expensive)

    def search(self, request: SearchRequest, secrets: Secrets, on_progress: OnProgress, should_stop: ShouldStop) -> dict:
        spec = request.spec
        result = question_loop.search_rule(
            request.samples, spec.cheap, spec.expensive, spec.tolerance, secrets.keys, secrets.jev_key, request.store_dir,
            QUESTIONS, secrets.anthropic_key, lambda estimate: True, spec.max_iterations, spec.max_jev_usd,
            on_progress=on_progress, should_stop=should_stop, **self._overrides,
        )
        if result.stopped:  # 중단된 중간 결과는 끝난 결과로 두지 않는다. `stopped` 이벤트는 엔진이 이미 냈다
            raise SearchStopped
        return _result_dict(result, secrets)


def _result_dict(result: question_loop.SearchResult, secrets: Secrets) -> dict:
    """`save_result`와 같은 모양의 dict. 저장 폴더에 `result.json`을 두면 `load_samples`가 샘플로 읽으므로 임시 폴더에 쓰고 읽는다.

    외부 오류 글이 섞일 수 있는 글(`stop_reason`, `rule.reason`)은 디스크에 쓰기 전에 키 값을 가린 사본으로 저장한다.
    """

    def mask(text: str) -> str:
        for value in secrets.values():
            text = text.replace(value, "***")
        return text

    rule = replace(result.rule, reason=mask(result.rule.reason)) if result.rule else None
    safe = replace(result, stop_reason=mask(result.stop_reason), rule=rule)
    with tempfile.TemporaryDirectory() as folder:
        return json.loads(question_loop.save_result(safe, Path(folder)).read_text(encoding="utf-8"))

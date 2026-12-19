"""엔진 입구. 서버는 `SearchEngine`만 알고, 진짜 엔진(`RealEngine`)과 가짜 엔진(`FakeEngine`)이 같은 모양을 쓴다.

이벤트 이름과 값은 `parser_router.progress`와 같다. `FakeEngine`은 시험과 화면 개발용이고 유료 API를 부르지 않는다.
`RealEngine`은 `question_loop.search_rule`을 그대로 부른다(엔진 모듈은 건드리지 않는다).
"""

import base64
import hashlib
import json
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol

from parser_router import question_loop
from parser_router.errors import RouterError
from parser_router.parsers import get_parser
from parser_router.questions import QUESTIONS, Question
from parser_router.rule_search import SAMPLE_NOTE, page_difference
from parser_router.sampling import Estimate, SamplePage, estimate_cost
from parser_router.server.config import FAKE_PAGE_DELAY_SECONDS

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
    def estimate(self, samples: Sequence[SamplePage], cheap: str, expensive: str) -> Estimate: ...

    def search(self, request: SearchRequest, secrets: Secrets, on_progress: OnProgress, should_stop: ShouldStop) -> dict:
        """`result.json` 모양의 dict를 돌려준다. 중단하면 `SearchStopped`, 입력·외부 오류는 `RouterError`를 낸다."""
        ...


class RealEngine:
    """진짜 엔진. 키는 `search`의 인자로만 받아 엔진 함수에 넘기고 어디에도 저장하지 않는다. 유료 API를 부른다.

    `collect`와 `generate`는 시험에서 가짜 `parse`/`ask`/질문 만들기를 끼우는 자리다(`question_loop.search_rule`의 같은 이름 인자).
    비용 확인(`confirm`)은 서버가 작업을 받을 때 이미 거쳤으므로(`accepted_estimate_usd`) 여기서는 항상 통과시킨다.
    """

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


# 1x1 투명 PNG
_PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
_FAKE_JEV_USD = 0.0003
_ADDED = Question("has_footnote", "Does this page have a footnote?", "A footnote is present.", "No footnote.")


class FakeEngine:
    """미리 정한 결과를 돌려주는 가짜 엔진. 유료 API를 부르지 않는다.

    쪽마다 `page_delay`초 쉬면서 이벤트를 내고 `should_stop`을 확인한다. 반복 1에서 쪽을 저장하고, 반복 2에서 질문 하나를 더해 규칙을 찾은 것으로 끝난다.
    이미 저장된 쪽은 쉬지 않고 비용 0으로 건너뛴다(이어하기). 시험용 조절값:
    `estimate_scale`(추정을 부풀려 422를 낸다), `fail_at_page`(그 쪽에서 `RouterError`), `found`(규칙을 못 찾은 결과), `sleep`(쉬는 함수 교체).
    """

    def __init__(
        self,
        page_delay: float = FAKE_PAGE_DELAY_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
        estimate_scale: float = 1.0,
        fail_at_page: int | None = None,
        fail_message: str = "가짜 엔진 오류",
        found: bool = True,
    ):
        self.page_delay, self.sleep, self.estimate_scale = page_delay, sleep, estimate_scale
        self.fail_at_page, self.fail_message, self.found = fail_at_page, fail_message, found

    def estimate(self, samples: Sequence[SamplePage], cheap: str, expensive: str) -> Estimate:
        real = estimate_cost(samples, cheap, expensive)
        scale = self.estimate_scale
        return Estimate(real.pages, real.cheap_usd * scale, real.expensive_usd * scale, real.jev_usd_approx * scale)

    def search(self, request: SearchRequest, secrets: Secrets, on_progress: OnProgress, should_stop: ShouldStop) -> dict:
        spec = request.spec
        iterations = min(2, spec.max_iterations)
        questions: list[Question] = list(QUESTIONS)
        request.store_dir.mkdir(parents=True, exist_ok=True)
        bases = {sample: self._base(request.store_dir, sample) for sample in request.samples}
        for iteration in range(1, iterations + 1):
            on_progress({"type": "iteration_start", "iteration": iteration, "max_iterations": spec.max_iterations, "questions": len(questions)})
            for number, sample in enumerate(request.samples, start=1):
                self._do_page(number, len(request.samples), sample, bases[sample], spec, questions, on_progress, should_stop)
            if iteration < iterations:
                on_progress({"type": "iteration_done", "iteration": iteration, "savings": None})
                on_progress({"type": "questions_generating", "iteration": iteration})
                questions.append(_ADDED)
                on_progress({"type": "questions_added", "iteration": iteration, "count": 1})
        result = self._result(request, bases, questions, iterations)
        on_progress({"type": "iteration_done", "iteration": iterations, "savings": result["savings"]})
        return result

    @staticmethod
    def _base(store_dir: Path, sample: SamplePage) -> Path:
        digest = hashlib.sha256(sample.pdf.read_bytes()).hexdigest()[:8]
        return store_dir / f"{sample.pdf.stem}-{digest}-p{sample.page}"

    def _do_page(self, number, total, sample, base, spec, questions, on_progress, should_stop) -> None:
        on_progress({"type": "page_start", "page": number, "pages": total})
        record_path = base.with_suffix(".json")
        stored = record_path.is_file() and all(
            json.loads(record_path.read_text(encoding="utf-8")).get("jev", {}).get("answers", {}).get(q.id, {}).get("digest") == q.digest()
            for q in questions
        )
        cost = 0.0
        if not stored:
            if self.fail_at_page == number:
                raise RouterError(self.fail_message)
            self.sleep(self.page_delay)
            self._write_page(base, number, spec, questions)
            cost = get_parser(spec.cheap).cost_per_page + get_parser(spec.expensive).cost_per_page + _FAKE_JEV_USD
        on_progress({"type": "page_done", "page": number, "pages": total, "cost_usd": round(cost, 6)})
        if should_stop():
            on_progress({"type": "stopped", "stop_reason": "사용자가 중단했습니다"})
            raise SearchStopped

    @staticmethod
    def _page_texts(number: int) -> tuple[str, str]:
        expensive = f"# 쪽 {number}\n\nalpha beta gamma delta epsilon zeta\n\n| a | b |\n|---|---|\n| 1 | 2 |"
        cheap = expensive if number % 3 == 1 else expensive.replace("delta epsilon zeta", "delta")
        return cheap, expensive

    def _write_page(self, base: Path, number: int, spec: SearchSpec, questions: Sequence[Question]) -> None:
        cheap_text, expensive_text = self._page_texts(number)
        boxes = [] if number % 4 == 0 else [{"label": "Text", "x": 0.1, "y": 0.1, "w": 0.8, "h": 0.1, "confidence": 0.9}]
        old = json.loads(base.with_suffix(".json").read_text(encoding="utf-8")) if base.with_suffix(".json").is_file() else {}
        answers = old.get("jev", {}).get("answers", {})
        for question in questions:
            probability = (0.9 if number % 2 == 1 else 0.1) if question.id == "has_table" else 0.2
            answers[question.id] = {"probability": probability, "digest": question.digest()}
        record = {
            "parses": {
                spec.cheap: {"seconds": 0.0, "cost_usd": get_parser(spec.cheap).cost_per_page, "boxes": boxes},
                spec.expensive: {"seconds": 0.0, "cost_usd": get_parser(spec.expensive).cost_per_page, "boxes": [dict(box, label="Paragraph") for box in boxes]},
            },
            "figures": [],
            "jev": {"seconds": 0.0, "cost_usd": _FAKE_JEV_USD, "answers": answers},
        }
        base.with_suffix(".json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        base.with_name(f"{base.name}.{spec.cheap}.md").write_text(cheap_text, encoding="utf-8")
        base.with_name(f"{base.name}.{spec.expensive}.md").write_text(expensive_text, encoding="utf-8")
        base.with_suffix(".png").write_bytes(_PNG)

    def _result(self, request: SearchRequest, bases: dict, questions: Sequence[Question], iterations: int) -> dict:
        spec = request.spec
        n = len(request.samples)
        cheap_price, expensive_price = get_parser(spec.cheap).cost_per_page, get_parser(spec.expensive).cost_per_page
        added = [q for q in questions if q not in QUESTIONS]
        base_result = {
            "iterations": iterations, "questions_added": len(added),
            "added_questions": [{"id": q.id, "instructions": q.instructions, "true": q.true, "false": q.false} for q in added],
            "jev_usd": round(n * _FAKE_JEV_USD, 6), "question_gen_usd": 0.0,
            "tolerance": spec.tolerance, "cheap": spec.cheap, "expensive": spec.expensive, "note": SAMPLE_NOTE,
            "pages": n, "cost_cheap_only": n * cheap_price, "cost_expensive_only": n * expensive_price,
        }
        if not self.found:
            return {
                **base_result, "found": False, "rules": [], "reason": "허용 오차 안의 규칙을 찾지 못했습니다(가짜 엔진).",
                "sent": None, "mean_difference": None, "cost_with_rule": None, "savings": None, "stop_reason": "최대 반복 횟수에 닿았습니다",
            }
        sent_numbers = [number for number in range(1, n + 1) if number % 2 == 1]  # has_table 확률이 높은 쪽
        differences = [0.0 if number in sent_numbers else page_difference(*reversed(self._page_texts(number))) for number in range(1, n + 1)]
        cost_with_rule = n * cheap_price + n * _FAKE_JEV_USD + len(sent_numbers) * expensive_price
        return {
            **base_result, "found": True, "reason": "",
            "rules": [{"question": "has_table", "threshold": 0.5, "parser": spec.expensive}],
            "sent": len(sent_numbers), "mean_difference": sum(differences) / n,
            "cost_with_rule": cost_with_rule, "savings": 1 - cost_with_rule / (n * expensive_price), "stop_reason": "찾았습니다",
        }

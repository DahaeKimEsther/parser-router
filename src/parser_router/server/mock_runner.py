"""모의 실행기(`MockRunner`). 화면 개발과 시험용으로, 진짜 서버와 따로 별도 진입점(`mock_server.py`)에서만 쓴다.

유료 API를 부르지 않고 API 키도 읽지 않는다. 비용 차감과 한도 검사는 `kind == "real"`일 때만 하므로 모의 서버에서는 없다.
이벤트 이름과 값은 `parser_router.progress`와 같다.
"""

import json
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from parser_router.errors import RouterError
from parser_router.parsers import get_parser
from parser_router.questions import QUESTIONS, Question
from parser_router.rule_search import SAMPLE_NOTE, page_difference
from parser_router.sampling import Estimate, SamplePage, estimate_cost
from parser_router.server.config import MOCK_PAGE_DELAY_SECONDS
from parser_router.server.engine import (
    OnProgress,
    SearchRequest,
    SearchSpec,
    SearchStopped,
    Secrets,
    ShouldStop,
)
from parser_router.server.page_images import base_path

_MOCK_JEV_USD = 0.0003
_ADDED = Question("has_footnote", "Does this page have a footnote?", "A footnote is present.", "No footnote.")


class MockRunner:
    """미리 정한 결과를 돌려주는 모의 실행기. 유료 API를 부르지 않고 API 키도 쓰지 않는다. 진짜 서버에는 연결되지 않는다(모의 서버 전용).

    쪽마다 `page_delay`초 쉬면서 이벤트를 내고 `should_stop`을 확인한다. 반복 1에서 쪽을 저장하고, 반복 2에서 질문 하나를 더해 규칙을 찾은 것으로 끝난다.
    이미 저장된 쪽은 쉬지 않고 비용 0으로 건너뛴다(이어하기). 시험용 조절값:
    `estimate_scale`(추정을 부풀려 422를 낸다), `fail_at_page`(그 쪽에서 `RouterError`), `found`(규칙을 못 찾은 결과), `sleep`(쉬는 함수 교체).
    """

    kind = "mock"

    def __init__(
        self,
        page_delay: float = MOCK_PAGE_DELAY_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
        estimate_scale: float = 1.0,
        fail_at_page: int | None = None,
        fail_message: str = "모의 실행기 오류",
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
        return base_path(store_dir, sample)

    def _do_page(self, number, total, sample, base, spec, questions, on_progress, should_stop) -> None:
        on_progress({"type": "page_start", "page": number, "pages": total})
        record_path = base.with_suffix(".json")
        stored = record_path.is_file() and all(
            json.loads(record_path.read_text(encoding="utf-8")).get("jev", {}).get("answers", {}).get(q.id, {}).get("digest") == q.digest()
            for q in questions
        )
        parser_usd: dict[str, float] = {}
        jev_usd = 0.0
        if not stored:
            if self.fail_at_page == number:
                raise RouterError(self.fail_message)
            self.sleep(self.page_delay)
            self._write_page(base, number, spec, questions)
            parser_usd = {name: get_parser(name).cost_per_page for name in (spec.cheap, spec.expensive)}
            jev_usd = _MOCK_JEV_USD
        on_progress({
            "type": "page_done", "page": number, "pages": total, "cost_usd": round(sum(parser_usd.values()) + jev_usd, 6),
            "parser_usd": {name: round(value, 6) for name, value in parser_usd.items()}, "jev_usd": round(jev_usd, 6),
        })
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
            "jev": {"seconds": 0.0, "cost_usd": _MOCK_JEV_USD, "answers": answers},
        }
        base.with_suffix(".json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        base.with_name(f"{base.name}.{spec.cheap}.md").write_text(cheap_text, encoding="utf-8")
        base.with_name(f"{base.name}.{spec.expensive}.md").write_text(expensive_text, encoding="utf-8")

    def _result(self, request: SearchRequest, bases: dict, questions: Sequence[Question], iterations: int) -> dict:
        spec = request.spec
        n = len(request.samples)
        cheap_price, expensive_price = get_parser(spec.cheap).cost_per_page, get_parser(spec.expensive).cost_per_page
        added = [q for q in questions if q not in QUESTIONS]
        base_result = {
            "iterations": iterations, "questions_added": len(added),
            "added_questions": [{"id": q.id, "instructions": q.instructions, "true": q.true, "false": q.false} for q in added],
            "jev_usd": round(n * _MOCK_JEV_USD, 6), "question_gen_usd": 0.0,
            "tolerance": spec.tolerance, "cheap": spec.cheap, "expensive": spec.expensive, "note": SAMPLE_NOTE,
            "pages": n, "cost_cheap_only": n * cheap_price, "cost_expensive_only": n * expensive_price,
        }
        if not self.found:
            return {
                **base_result, "found": False, "rules": [], "reason": "허용 오차 안의 규칙을 찾지 못했습니다(모의 서버).",
                "sent": None, "mean_difference": None, "cost_with_rule": None, "savings": None, "stop_reason": "최대 반복 횟수에 닿았습니다",
            }
        sent_numbers = [number for number in range(1, n + 1) if number % 2 == 1]  # has_table 확률이 높은 쪽
        differences = [0.0 if number in sent_numbers else page_difference(*reversed(self._page_texts(number))) for number in range(1, n + 1)]
        cost_with_rule = n * cheap_price + n * _MOCK_JEV_USD + len(sent_numbers) * expensive_price
        return {
            **base_result, "found": True, "reason": "",
            "rules": [{"question": "has_table", "threshold": 0.5, "parser": spec.expensive}],
            "sent": len(sent_numbers), "mean_difference": sum(differences) / n,
            "cost_with_rule": cost_with_rule, "savings": 1 - cost_with_rule / (n * expensive_price), "stop_reason": "찾았습니다",
        }

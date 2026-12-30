"""질문 만들기와 반복(8단계). 규칙을 못 찾으면 놓친 쪽을 모델에 보여 새 Jev 질문을 받아 다시 찾는다.

서버가 부르는 엔진이다(입구는 따로 만든다). 키는 인자로만 받고 로그·오류 메시지·저장본에 쓰지 않는다.

반복 한 번: `sampling.collect_samples`(새 질문만 Jev에 다시 묻는다) → `rule_search.load_samples` → `rule_search.find_rule`.
놓친 쪽이 없고 규칙을 찾았으면 끝이다. 아니면 놓친 쪽으로 질문을 만들어 질문 목록에 더하고 다시 한다.
놓친 쪽 = 싼 파서가 비싼 파서와 허용 오차보다 크게 달랐는데 규칙이 비싼 파서로 보내지 않은 쪽(규칙이 없으면 허용 오차를 넘는 쪽 전부).

멈추는 경우: 찾음 / 최대 반복 횟수 / Jev 비용 한도 / 새 질문이 안 나옴 / 질문 만들기 오류 / 비용 확인 거절 / 쪽 수 부족 /
놓친 쪽이 없는데 규칙이 없음(이득 없음). 멈추면 지금까지 가장 좋은 결과(찾은 것 중 절감률이 큰 것, 없으면 첫 결과)를 돌려준다.

Jev 비용 한도(`max_jev_usd`)는 반복마다 얼마로 할지 아직 정하지 않았다. 기본은 한도 없음(None)이다.
한도는 반복이 끝난 뒤 그때까지 쓴 Jev 비용 합계로 확인하므로, 반복 한 번만큼은 넘을 수 있다.

결과 파일 `<store_dir>/result.json`(`save_result`, 키는 없다):
- `found`, `rules`(`{question, threshold, parser}` 목록. 비어 있으면 아무 쪽도 안 보냄), `reason`(못 찾은 이유, 찾았으면 빈 글)
- `pages`(샘플 쪽 수), `sent`(비싼 파서로 보낸 쪽 수), `mean_difference`(쪽 평균 차이)
- `cost_cheap_only`, `cost_expensive_only`, `cost_with_rule`, `savings`(비싼 파서만 대비 절감률)
- `iterations`(반복 횟수), `questions_added`(이번 실행에서 더한 질문 수), `added_questions`(그 결과가 쓰는 질문 전문: id, instructions, true, false)
- `stop_reason`, `jev_usd`(Jev 비용 합계), `question_gen_usd`(질문 만들기 비용 합계), `tolerance`, `cheap`, `expensive`, `note`(샘플에서 잰 값이라는 표시)
"""

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from parser_router import sampling
from parser_router.errors import RouterError
from parser_router.progress import (
    STOP_REASON,
    OnProgress,
    ShouldStop,
    Stopped,
    emit,
    stop_requested,
)
from parser_router.questions import Question
from parser_router.rule_search import (
    SAMPLE_NOTE,
    RuleSearchResult,
    find_rule,
    load_samples,
    sample_difference,
)
from parser_router.rules import pick_parser
from parser_router.sampling import Estimate, SamplePage

URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-haiku-5-5"
TIMEOUT_SECONDS = 120
MAX_OUTPUT_TOKENS = 4000
# 공식 가격(2026-12-19, platform.claude.com/docs/en/models/haiku-5-5/overview): 프롬프트 100K 토큰 이하 입력 $0.10/MTok, 출력 $0.50/MTok.
# 그 이상은 입력 $0.50, 출력 $2.50. 보내는 글에 한도를 두므로 보통 앞의 가격이다.
LONG_PROMPT_TOKENS = 100_000
# 쪽당 글 한도(싼 파서 글, 비싼 파서 글 각각)와 한 번에 보여 줄 놓친 쪽 수(차이가 큰 순서).
MAX_PAGE_CHARS = 3000
MAX_MISSED_PAGES = 8
MAX_NEW_QUESTIONS = 3
# 반복 횟수의 위쪽 한도(최대 3번).
MAX_ITERATIONS = 3
_ID = re.compile(r"[a-z][a-z0-9_]*")

SYSTEM = (
    "You design yes/no questions that a document-page classifier will answer from the page text alone "
    "(no images). Reply with a single JSON object and nothing else."
)


@dataclass(frozen=True)
class MissedPage:
    id: str
    cheap_text: str
    expensive_text: str
    difference: float  # rule_search.sample_difference(기준: 비싼 파서)


@dataclass(frozen=True)
class Generated:
    questions: list[Question]
    cost_usd: float


def claude_cost(input_tokens: int, output_tokens: int) -> float:
    long = input_tokens > LONG_PROMPT_TOKENS
    return input_tokens * (0.50 if long else 0.10) / 1_000_000 + output_tokens * (2.50 if long else 0.50) / 1_000_000


def _prompt(missed: Sequence[MissedPage], existing: Sequence[Question]) -> str:
    pages = sorted(missed, key=lambda page: -page.difference)[:MAX_MISSED_PAGES]
    intro = (
        "A cheap page parser and an expensive page parser read the same pages. On the pages below the cheap parser's output "
        "differed a lot from the expensive parser's, but the current questions did not flag them. "
        f"Write 1 to {MAX_NEW_QUESTIONS} NEW yes/no questions that would be answered 'yes' on pages like these "
        "and 'no' on ordinary pages where the two parsers agree. Each question must be answerable from the page text."
    )
    reply_format = (
        'Reply with JSON only: {"questions": [{"id": "snake_case_id", "instructions": "<yes/no question>", '
        '"true": "<what makes the answer yes>", "false": "<what makes the answer no>"}]}. '
        "The id must be new snake_case. Write everything in English."
    )
    lines = [
        intro,
        "",
        "Current questions (do not repeat them):",
        *(f"- {question.id}: {question.instructions}" for question in existing),
        "",
        reply_format,
    ]
    for number, page in enumerate(pages, 1):
        lines += [
            "",
            f"=== Page {number} (difference {page.difference:.2f}) ===",
            "--- cheap parser output ---",
            page.cheap_text[:MAX_PAGE_CHARS],
            "--- expensive parser output ---",
            page.expensive_text[:MAX_PAGE_CHARS],
        ]
    return "\n".join(lines)


def _parse_questions(text: str, existing: Sequence[Question]) -> list[Question]:
    text = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    try:
        body = json.loads(fenced.group(1) if fenced else text)
        items = body["questions"]
        if not isinstance(items, list):
            raise TypeError("questions가 목록이 아닙니다")
        found, taken = [], {question.id for question in existing}
        for item in items[:MAX_NEW_QUESTIONS]:
            fields = [item[name] for name in ("id", "instructions", "true", "false")]
            if not all(isinstance(value, str) and value.strip() for value in fields):
                raise TypeError("질문의 id, instructions, true, false는 비어 있지 않은 글이어야 합니다")
            if not _ID.fullmatch(fields[0]):
                raise ValueError(f"id가 snake_case가 아닙니다: {fields[0]}")
            if fields[0] in taken:
                raise ValueError(f"이미 있는 질문 id입니다: {fields[0]}")
            taken.add(fields[0])
            found.append(Question(*fields))
    except (ValueError, KeyError, TypeError) as error:
        raise RouterError(f"질문 만들기 응답 형식이 틀립니다: {error!r}") from error
    return found


def generate_questions(
    missed: Sequence[MissedPage],
    existing: Sequence[Question],
    api_key: str,
    opener: Callable = urllib.request.urlopen,
) -> Generated:
    """놓친 쪽의 글(이미지 없이)을 모델에 보내 새 예/아니오 질문을 받는다."""
    if not api_key:
        raise RouterError("ANTHROPIC_API_KEY가 없습니다.")
    payload = {
        "model": MODEL,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "output_config": {"effort": "low"},
        "system": SYSTEM,
        "messages": [{"role": "user", "content": _prompt(missed, existing)}],
    }
    request = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode(),
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"},
    )
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response:
            body = json.loads(response.read())
        stop_reason = body["stop_reason"]
        # 적응형 사고가 켜져 있어 thinking 블록이 섞일 수 있다. text 블록만 읽는다.
        text = "".join(block["text"] for block in body["content"] if block["type"] == "text")
        cost = claude_cost(body["usage"]["input_tokens"], body["usage"]["output_tokens"])
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise RouterError(f"질문 만들기 요청 실패(HTTP {error.code}): {detail}") from error
    except (OSError, ValueError) as error:
        raise RouterError(f"질문 만들기 요청 실패: {error}") from error
    except (KeyError, TypeError) as error:
        raise RouterError(f"질문 만들기 응답 형식을 알 수 없습니다: {error!r}") from error
    if stop_reason in ("refusal", "max_tokens"):
        raise RouterError(f"질문 만들기가 끝까지 답하지 못했습니다(stop_reason={stop_reason}).")
    return Generated(_parse_questions(text, existing), cost)


@dataclass(frozen=True)
class SearchResult:
    rule: RuleSearchResult | None  # 확인을 거절해 한 번도 못 찾아봤으면 None
    iterations: int
    questions_added: int  # 이번 실행에서 더한 질문 수
    added_questions: list[Question]  # `rule`이 쓸 수 있는 질문 전문(기본 질문 제외)
    stop_reason: str
    jev_usd: float
    question_gen_usd: float
    tolerance: float
    cheap: str
    expensive: str
    note: str = SAMPLE_NOTE
    stopped: bool = False  # True면 `should_stop`으로 멈춘 중간 결과다(`stop_reason`에 이유). 끝난 결과로 저장·보여 주지 않는다

    @property
    def found(self) -> bool:
        return bool(self.rule and self.rule.found)

    @property
    def savings(self) -> float | None:
        return self.rule.savings if self.rule else None


def save_result(result: SearchResult, store_dir: Path) -> Path:
    rule = result.rule
    data = {
        "found": result.found,
        "rules": [{"question": r.question, "threshold": r.threshold, "parser": r.parser} for r in rule.rules] if rule else [],
        "reason": rule.reason if rule else "",
        "pages": rule.pages if rule else 0,
        "sent": rule.sent if rule else None,
        "mean_difference": rule.mean_difference if rule else None,
        "cost_cheap_only": rule.cost_cheap_only if rule else None,
        "cost_expensive_only": rule.cost_expensive_only if rule else None,
        "cost_with_rule": rule.cost_with_rule if rule else None,
        "savings": result.savings,
        "iterations": result.iterations,
        "questions_added": result.questions_added,
        "added_questions": [
            {"id": q.id, "instructions": q.instructions, "true": q.true, "false": q.false} for q in result.added_questions
        ],
        "stop_reason": result.stop_reason,
        "jev_usd": result.jev_usd,
        "question_gen_usd": result.question_gen_usd,
        "tolerance": result.tolerance,
        "cheap": result.cheap,
        "expensive": result.expensive,
        "note": result.note,
        "closest": _closest_data(rule),
    }
    store_dir.mkdir(parents=True, exist_ok=True)
    path = store_dir / "result.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _quality(rule: RuleSearchResult) -> tuple[bool, float, float]:
    # 못 찾은 반복끼리는 가장 가까웠던 후보의 평균 차이가 작은 쪽을 남긴다
    near = -rule.closest.mean_difference if rule.closest else float("-inf")
    return rule.found, rule.savings if rule.savings is not None else float("-inf"), near


def _closest_data(rule: RuleSearchResult | None) -> dict | None:
    if not rule or not rule.closest:
        return None
    near = rule.closest
    return {
        "rules": [{"question": r.question, "threshold": r.threshold, "parser": r.parser} for r in near.rules],
        "sent": near.sent, "mean_difference": near.mean_difference,
        "cost_with_rule": near.cost_with_rule, "savings": near.savings,
    }


def search_rule(
    pages: Sequence[SamplePage],
    cheap: str,
    expensive: str,
    tolerance: float,
    keys: Mapping[str, str],
    jev_key: str,
    store_dir: Path,
    base_questions: Sequence[Question],
    anthropic_key: str,
    confirm: Callable[[Estimate], bool],
    max_iterations: int = MAX_ITERATIONS,
    max_jev_usd: float | None = None,
    min_pages: int = 2,
    collect: Callable[..., list] = sampling.collect_samples,
    generate: Callable[[Sequence[MissedPage], Sequence[Question], str], Generated] = generate_questions,
    on_progress: OnProgress | None = None,
    should_stop: ShouldStop | None = None,
) -> SearchResult:
    """샘플에서 허용 오차 안의 규칙을 찾는다. 못 찾으면 질문을 더해 다시 한다(최대 `max_iterations`번, 1~3).

    `on_progress`는 `progress` 모듈의 이벤트를 낸다(반복: `iteration_start`·`iteration_done`, 질문: `questions_generating`·`questions_added`).
    `should_stop()`은 쪽 사이(`collect`)와 반복이 하나 끝난 뒤(질문 만들기 전)에만 묻는다. True면 `stopped=True`인 결과를 돌려준다.
    그때까지의 저장본은 남고, 같은 `store_dir`로 다시 실행하면 이어서 한다. 이 함수는 결과를 저장하지 않는다(`save_result`는 부른 쪽이 정한다).
    """
    if not 1 <= max_iterations <= MAX_ITERATIONS:
        raise RouterError(f"반복 횟수는 1~{MAX_ITERATIONS} 사이여야 합니다: {max_iterations}")
    base = list(base_questions)
    questions = list(base)
    best: tuple[RuleSearchResult, list[Question]] | None = None
    iterations, jev_usd, gen_usd = 0, 0.0, 0.0

    def finish(reason: str, stopped: bool = False) -> SearchResult:
        rule, used = best if best else (None, [])
        return SearchResult(
            rule, iterations, len(questions) - len(base), [q for q in used if q not in base], reason,
            jev_usd, gen_usd, tolerance, cheap, expensive, stopped=stopped,
        )

    declined = []

    def ask_confirm(estimate: Estimate) -> bool:
        allowed = confirm(estimate)
        if not allowed:
            declined.append(True)
        return allowed

    while iterations < max_iterations:
        emit(on_progress, {"type": "iteration_start", "iteration": iterations + 1, "max_iterations": max_iterations, "questions": len(questions)})
        try:
            collect(pages, cheap, expensive, questions, keys, jev_key, store_dir, ask_confirm, on_progress=on_progress, should_stop=should_stop)
        except Stopped:  # `stopped` 이벤트는 collect가 이미 냈다
            return finish(STOP_REASON, stopped=True)
        if declined:
            return finish("비용 확인에서 멈췄습니다")
        iterations += 1
        loaded = load_samples(store_dir, cheap, expensive, questions)
        jev_usd = sum(page.jev_cost for page in loaded.pages)
        rule = find_rule(loaded.pages, tolerance, cheap, expensive, min_pages)
        if best is None or _quality(rule) > _quality(best[0]):
            best = (rule, list(questions))
        emit(on_progress, {"type": "iteration_done", "iteration": iterations, "savings": rule.savings})
        if len(loaded.pages) < min_pages:
            return finish(rule.reason)

        missed = [
            MissedPage(page.id, page.cheap_text, page.expensive_text, difference)
            for page in loaded.pages
            if (difference := sample_difference(page)) > tolerance
            and pick_parser(page.probabilities, rule.rules, cheap) != expensive
        ]
        if not missed:
            return finish("찾았습니다" if rule.found else f"더 만들 질문이 없습니다: {rule.reason}")
        if max_jev_usd is not None and jev_usd > max_jev_usd:
            return finish(f"Jev 비용 한도를 넘었습니다(${jev_usd:.4f} > ${max_jev_usd:.4f})")
        if iterations >= max_iterations:
            break
        if stop_requested(should_stop):
            emit(on_progress, {"type": "stopped", "stop_reason": STOP_REASON})
            return finish(STOP_REASON, stopped=True)
        emit(on_progress, {"type": "questions_generating", "iteration": iterations})
        try:
            generated = generate(missed, questions, anthropic_key)
        except RouterError as error:
            return finish(f"질문 만들기 오류: {error}")
        gen_usd += generated.cost_usd
        questions += generated.questions
        emit(on_progress, {
            "type": "questions_added", "iteration": iterations, "count": len(generated.questions), "cost_usd": generated.cost_usd,
        })
        if not generated.questions:
            return finish("새 질문이 나오지 않았습니다")
    return finish(f"최대 반복 횟수({max_iterations}번)에 닿았습니다")

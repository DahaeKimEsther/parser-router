"""샘플 모으기. 쪽마다 싼 파서와 비싼 파서로 파싱하고 Jev 질문 확률을 받아 저장한다.

서버가 부르는 엔진이다(입구는 따로 만든다). 키는 인자로만 받고 파일·오류 메시지에 쓰지 않는다.

저장 폴더의 쪽마다 파일 셋:
- `<pdf 이름>-<sha256 앞 8자>-p<쪽>.<싼 파서>.md`, `….<비싼 파서>.md`: 파서가 돌려준 글
- `<pdf 이름>-<sha256 앞 8자>-p<쪽>.json`: 파서별 시간·비용, 그림 설명, Jev 답(질문별 확률과 질문 digest)·비용(합계 `cost_usd`, 처음 한 번 부른 `call_usd`)·시간
- `….<파서>.job.json`: 작업을 만들고 기다리는 파서(LlamaParse)의 아직 결과를 못 받은 작업 ID
"""

import hashlib
import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from parser_router import jev
from parser_router.errors import RouterError
from parser_router.jev import MAX_TEXT_CHARS
from parser_router.pages import extract_page
from parser_router.parsers import get_parser
from parser_router.pricing import jev_cost
from parser_router.progress import (
    STOP_REASON,
    OnProgress,
    ShouldStop,
    Stopped,
    emit,
    stop_requested,
)
from parser_router.questions import QUESTIONS, Question
from parser_router.reducto import ParsedPage

# Jev 비용 어림값의 가정. 실험(`collect_jev.py`)의 거친 값이며, 실제 값은 첫 실행의 usage로 확인한다.
CHARS_PER_TOKEN = 3
TOKENS_PER_QUESTION = 150


@dataclass(frozen=True)
class SamplePage:
    pdf: Path
    page: int  # 1부터


@dataclass(frozen=True)
class Estimate:
    pages: int
    cheap_usd: float  # 정확: 쪽 수 × 싼 파서 쪽당 비용
    expensive_usd: float  # 정확: 쪽 수 × 비싼 파서 쪽당 비용
    jev_usd_approx: float  # 대략값(아래 estimate_cost 가정)

    @property
    def parsers_usd(self) -> float:
        return self.cheap_usd + self.expensive_usd


@dataclass(frozen=True)
class PageResult:
    sample: SamplePage
    path: Path  # 쪽의 `.json`. 같은 이름의 `.md`는 그 옆에 있다
    cost_usd: float  # 이번에 쓴 비용. 이미 저장된 것은 0


def estimate_cost(pages: Sequence[SamplePage], cheap: str, expensive: str, questions: Sequence[Question] = QUESTIONS) -> Estimate:
    """모든 쪽을 새로 보낸다고 보고 비용을 어림한다(저장본이 있어 건너뛸 쪽은 빼지 않는다).

    파서 비용은 목록 가격으로 정확히 곱한다. Jev는 대략값이며 가정은 이렇다.
    - 쪽마다 요청 한 번(질문 전부)이고, 보내는 글은 한도(`MAX_TEXT_CHARS`)까지 찬다고 본다. 그래서 대체로 실제보다 크다.
    - 글자 3개를 토큰 1개로 센다(영문·숫자 표 글의 거친 가정).
    - 질문마다 150토큰이 더 든다.
    """
    tokens = MAX_TEXT_CHARS // CHARS_PER_TOKEN + TOKENS_PER_QUESTION * len(questions)
    return Estimate(
        len(pages),
        len(pages) * get_parser(cheap).cost_per_page,
        len(pages) * get_parser(expensive).cost_per_page,
        len(pages) * jev_cost(tokens),
    )


def _call_parse(name: str, page_pdf: bytes, key: str, *, on_job: Callable[[str], None], job_id: str | None) -> ParsedPage:
    return get_parser(name).parse(page_pdf, key, on_job=on_job, job_id=job_id)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def collect_samples(
    pages: Sequence[SamplePage],
    cheap: str,
    expensive: str,
    questions: Sequence[Question],
    keys: Mapping[str, str],
    jev_key: str,
    store_dir: Path,
    confirm: Callable[[Estimate], bool],
    parse: Callable[..., ParsedPage] | None = None,
    ask: Callable[..., jev.Answers] | None = None,
    on_progress: OnProgress | None = None,
    should_stop: ShouldStop | None = None,
) -> list[PageResult]:
    """쪽마다 두 파서와 Jev를 돌려 `store_dir`에 저장한다. 저장된 것은 다시 부르지 않는다.

    `keys`는 파서의 키 이름(예: `REDUCTO_API_KEY`) → 키 값이다. 호출 전에 `confirm(추정)`을 부르고 False면 아무것도 부르지 않는다.
    쪽 하나가 실패하면 오류를 내고 멈춘다. 그때까지 저장한 것은 남고, 다시 실행하면 이어서 한다.
    LlamaParse 작업은 만들자마자 ID를 저장하고, 다시 실행하면 새로 만들지 않고 그 작업을 조회한다.
    `on_progress(event)`에는 `page_start`(page, pages), `page_done`(page, pages, cost_usd=그 쪽에 이번에 쓴 합계, parser_usd=이번에 실제로 부른 파서별 비용, jev_usd=이번에 쓴 Jev 비용. 저장된 쪽은 0·{}·0), 중단하면 `stopped`가 간다.
    `should_stop()`은 쪽 하나를 저장한 직후, 다음 쪽이 남아 있을 때만 묻는다. True면 `Stopped`를 내고 멈춘다(저장된 것은 남고, 다시 실행하면 이어서 한다).
    `parse(파서 이름, page_pdf, key, on_job=, job_id=)`와 `ask(글, 그림 설명, 질문, key)`는 테스트용으로 바꿔 끼운다.
    """
    if cheap == expensive:
        raise RouterError(f"저렴한 파서와 비싼 파서가 같습니다: {cheap}")
    key_names = {get_parser(name).key_name for name in (cheap, expensive)}
    missing = sorted(name for name in key_names if not keys.get(name))
    if not jev_key:
        missing.append("JEV_API_KEY")
    if missing:
        raise RouterError(f"{', '.join(missing)}가 없습니다.")
    if not confirm(estimate_cost(pages, cheap, expensive, questions)):
        return []

    parse = parse or _call_parse
    ask = ask or jev.ask
    store_dir.mkdir(parents=True, exist_ok=True)
    digests: dict[Path, str] = {}
    results = []
    for number, sample in enumerate(pages, start=1):
        emit(on_progress, {"type": "page_start", "page": number, "pages": len(pages)})
        digest = digests.setdefault(sample.pdf, hashlib.sha256(sample.pdf.read_bytes()).hexdigest()[:8])
        base = store_dir / f"{sample.pdf.stem}-{digest}-p{sample.page}"
        try:
            parser_usd, jev_usd = _collect_page(sample, base, cheap, expensive, questions, keys, jev_key, parse, ask)
        except RouterError as error:
            raise RouterError(f"{sample.pdf.name} {sample.page}쪽: {error}") from error
        cost = sum(parser_usd.values()) + jev_usd
        results.append(PageResult(sample, base.with_suffix(".json"), cost))
        emit(on_progress, {
            "type": "page_done", "page": number, "pages": len(pages), "cost_usd": round(cost, 6),
            "parser_usd": {name: round(value, 6) for name, value in parser_usd.items()}, "jev_usd": round(jev_usd, 6),
        })
        if number < len(pages) and stop_requested(should_stop):
            emit(on_progress, {"type": "stopped", "stop_reason": STOP_REASON})
            raise Stopped(STOP_REASON)
    return results


def _collect_page(sample, base, cheap, expensive, questions, keys, jev_key, parse, ask) -> tuple[dict[str, float], float]:
    """이번에 쓴 (파서 이름 → 비용, Jev 비용)을 돌려준다."""
    record_path = base.with_suffix(".json")
    record = _read_json(record_path)
    record.setdefault("parses", {})
    parser_usd: dict[str, float] = {}
    jev_usd = 0.0
    page_pdf = None
    for name in (cheap, expensive):
        md_path = base.with_name(f"{base.name}.{name}.md")
        if md_path.is_file():
            continue
        page_pdf = page_pdf or extract_page(sample.pdf, sample.page)
        job_path = base.with_name(f"{base.name}.{name}.job.json")
        parser = get_parser(name)

        def save_job(job_id: str, job_path=job_path) -> None:
            # 작업이 만들어지면 과금될 수 있으므로 결과를 기다리기 전에 남긴다.
            _write_json(job_path, {"job_id": job_id})

        started = time.perf_counter()
        parsed = parse(name, page_pdf, keys[parser.key_name], on_job=save_job, job_id=_read_json(job_path).get("job_id"))
        record["parses"][name] = {
            "seconds": round(time.perf_counter() - started, 4),
            "cost_usd": parser.cost_per_page,
            "boxes": [asdict(box) for box in parsed.boxes],
        }
        if name == cheap:
            record["figures"] = list(parsed.figures)
        # 기록을 먼저 쓰고 글을 나중에 쓴다. 글이 있으면 저장된 것으로 본다.
        _write_json(record_path, record)
        md_path.write_text(parsed.markdown, encoding="utf-8")
        job_path.unlink(missing_ok=True)
        parser_usd[name] = parser.cost_per_page

    jev_record = record.setdefault("jev", {"seconds": 0.0, "cost_usd": 0.0, "answers": {}})
    todo = [q for q in questions if jev_record["answers"].get(q.id, {}).get("digest") != q.digest()]
    if todo:
        markdown = base.with_name(f"{base.name}.{cheap}.md").read_text(encoding="utf-8")
        started = time.perf_counter()
        answers = ask(markdown, record.get("figures", []), todo, jev_key)
        jev_record["seconds"] = round(jev_record["seconds"] + time.perf_counter() - started, 4)
        jev_record["cost_usd"] += answers.cost_usd
        jev_record.setdefault("call_usd", answers.cost_usd)  # 규칙을 새로 적용할 때 드는 값(요청 한 번)
        for question in todo:
            jev_record["answers"][question.id] = {"probability": answers.probabilities[question.id], "digest": question.digest()}
        jev_usd = answers.cost_usd
    _write_json(record_path, record)
    return parser_usd, jev_usd

"""샘플 모으기. 쪽마다 싼 파서와 비싼 파서로 파싱하고 Jev 질문 확률을 받아 저장한다.

서버가 부르는 엔진이다(입구는 따로 만든다). 키는 인자로만 받고 파일·오류 메시지에 쓰지 않는다.

저장 폴더의 쪽마다 파일 셋:
- `<pdf 이름>-<sha256 앞 8자>-p<쪽>.<싼 파서>.md`, `….<비싼 파서>.md`: 파서가 돌려준 글
- `<pdf 이름>-<sha256 앞 8자>-p<쪽>.json`: 파서별 시간·비용, 그림 설명, Jev 답(질문별 확률과 질문 digest)·비용(합계 `cost_usd`, 처음 한 번 부른 `call_usd`)·시간
- `….<파서>.job.json`: 작업을 만들고 기다리는 파서(LlamaParse)의 아직 결과를 못 받은 작업 ID
"""

import contextvars
import hashlib
import json
import logging
import os
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from pathlib import Path

from parser_router import jev
from parser_router.errors import RouterError, describe_error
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

logger = logging.getLogger(__name__)
logging.getLogger("parser_router").addHandler(logging.NullHandler())  # 서버가 아닌 곳(CLI)에서는 로그 줄이 stderr로 새지 않게 한다

PAGE_THREADS = 32  # 서버 전체가 함께 쓰는 쪽 스레드 수
MAX_PAGES_PER_FILE = 8  # 한 작업이 파일 하나에서 동시에 맡기는 쪽 수
MAX_PAGES_PER_JOB = 8  # 한 작업이 동시에 맡기는 쪽 수. 파일을 많이 올린 작업이 스레드를 독차지하지 않게 한다
STOP_CHECK_SECONDS = 1.0  # 맡긴 쪽이 스레드를 기다리는 동안 중단 요청을 확인하는 간격
_PAGE_POOL = ThreadPoolExecutor(max_workers=PAGE_THREADS, thread_name_prefix="page")
# 쪽마다 비싼 파서를 따로 부르는 스레드. 쪽 스레드와 같은 풀을 쓰면 서로 기다리다 멈출 수 있다
_PARSER_POOL = ThreadPoolExecutor(max_workers=PAGE_THREADS, thread_name_prefix="parser")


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
    # 다른 스레드가 비용을 세며 읽을 수 있어, 다 쓴 뒤에 이름을 바꾼다
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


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
    여러 쪽을 서버 공용 스레드에서 동시에 처리한다(파일당 `MAX_PAGES_PER_FILE`, 작업당 `MAX_PAGES_PER_JOB`). 결과는 입력 순서다.
    쪽 하나가 실패하면 새 쪽을 맡기지 않고, 처리 중인 쪽을 저장한 뒤 오류를 낸다. 저장한 것은 남고, 다시 실행하면 이어서 한다.
    LlamaParse 작업은 만들자마자 ID를 저장하고, 다시 실행하면 새로 만들지 않고 그 작업을 조회한다.
    `on_progress(event)`에는 `page_start`(page, pages), `page_done`(page, pages, cost_usd=그 쪽에 이번에 쓴 합계, parser_usd=이번에 실제로 부른 파서별 비용, jev_usd=이번에 쓴 Jev 비용. 저장된 쪽은 0·{}·0), 중단하면 `stopped`가 간다.
    `should_stop()`은 첫 쪽 뒤로 쪽을 맡기기 직전마다, 그리고 맡긴 쪽이 스레드를 기다리는 동안 묻는다. True면 시작하지 않은 쪽은 버리고 처리 중인 쪽을 저장한 뒤 `Stopped`를 낸다. 콜백은 모두 부른 스레드에서 부른다.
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
    waiting = list(enumerate(pages, start=1))
    running: dict[Future, tuple[int, SamplePage, Path]] = {}
    results: dict[int, PageResult] = {}
    failure: tuple[SamplePage, Exception] | None = None
    stopped = submitted = False
    checked_at = time.monotonic()

    def check_stop() -> bool:
        nonlocal stopped, checked_at
        checked_at = time.monotonic()
        stopped = stopped or stop_requested(should_stop)
        return stopped

    while waiting or running:
        index = 0
        while not stopped and failure is None and index < len(waiting) and len(running) < MAX_PAGES_PER_JOB:
            number, sample = waiting[index]
            if sum(other.pdf == sample.pdf for _, other, _ in running.values()) >= MAX_PAGES_PER_FILE:
                index += 1
                continue
            if submitted and check_stop():
                break
            waiting.pop(index)
            emit(on_progress, {"type": "page_start", "page": number, "pages": len(pages)})
            digest = digests.setdefault(sample.pdf, hashlib.sha256(sample.pdf.read_bytes()).hexdigest()[:8])
            base = store_dir / f"{sample.pdf.stem}-{digest}-p{sample.page}"
            # copy_context: 쪽 스레드의 로그에도 작업 번호가 붙게 한다
            future = _PAGE_POOL.submit(
                contextvars.copy_context().run, _collect_page, sample, base, cheap, expensive, questions, keys, jev_key, parse, ask
            )
            running[future] = (number, sample, base)
            submitted = True

        if stopped or failure:
            for future in list(running):
                if future.cancel():  # 아직 스레드를 못 받은 쪽만 취소된다
                    number, sample, _ = running.pop(future)
                    waiting.append((number, sample))
        if not running:
            break

        done, _ = wait(running, timeout=STOP_CHECK_SECONDS, return_when=FIRST_COMPLETED)
        for future in sorted(done, key=lambda item: running[item][0]):
            number, sample, base = running.pop(future)
            try:
                parser_usd, jev_usd = future.result()
            except Exception as error:  # noqa: BLE001 - 다른 쪽을 저장한 뒤 아래에서 다시 낸다
                # 동시에 여러 쪽이 실패해도 각각 남긴다(아래에서 다시 내는 것은 첫 실패 하나). 원인 글은 남기지 않는다
                logger.error("쪽 실패: %s %d쪽, %s", sample.pdf.stem, sample.page, describe_error(error))
                failure = failure or (sample, error)
                continue
            cost = sum(parser_usd.values()) + jev_usd
            results[number] = PageResult(sample, base.with_suffix(".json"), cost)
            emit(on_progress, {
                "type": "page_done", "page": number, "pages": len(pages), "cost_usd": round(cost, 6),
                "parser_usd": {name: round(value, 6) for name, value in parser_usd.items()}, "jev_usd": round(jev_usd, 6),
            })
        queued = any(not future.running() and not future.done() for future in running)
        if queued and not stopped and time.monotonic() - checked_at >= STOP_CHECK_SECONDS:
            check_stop()

    if failure:
        sample, error = failure
        if isinstance(error, RouterError):
            raise RouterError(f"{sample.pdf.name} {sample.page}쪽: {error}") from error
        raise error
    if stopped and waiting:
        emit(on_progress, {"type": "stopped", "stop_reason": STOP_REASON})
        raise Stopped(STOP_REASON)
    return [results[number] for number in sorted(results)]


def _collect_page(sample, base, cheap, expensive, questions, keys, jev_key, parse, ask) -> tuple[dict[str, float], float]:
    """이번에 쓴 (파서 이름 → 비용, Jev 비용)을 돌려준다."""
    record_path = base.with_suffix(".json")
    record = _read_json(record_path)
    record.setdefault("parses", {})
    parser_usd: dict[str, float] = {}
    lock = threading.Lock()  # 두 파서 스레드가 같은 기록을 고치고 쓴다
    todo_parsers = [name for name in (cheap, expensive) if not base.with_name(f"{base.name}.{name}.md").is_file()]
    page_pdf = extract_page(sample.pdf, sample.page) if todo_parsers else None

    def run_parser(name: str) -> None:
        md_path = base.with_name(f"{base.name}.{name}.md")
        job_path = base.with_name(f"{base.name}.{name}.job.json")
        parser = get_parser(name)

        def save_job(job_id: str) -> None:
            # 작업이 만들어지면 과금될 수 있으므로 결과를 기다리기 전에 남긴다.
            _write_json(job_path, {"job_id": job_id})

        with parser.slots or nullcontext():  # 동시 호출 수가 정해진 파서는 자리를 얻은 뒤 부른다
            started = time.perf_counter()  # 자리를 기다린 시간은 파서 시간에 넣지 않는다
            parsed = parse(name, page_pdf, keys[parser.key_name], on_job=save_job, job_id=_read_json(job_path).get("job_id"))
            seconds = time.perf_counter() - started
        with lock:
            record["parses"][name] = {
                "seconds": round(seconds, 4),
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

    def ask_jev() -> float:
        answered = (record.get("jev") or {}).get("answers", {})
        todo = [q for q in questions if answered.get(q.id, {}).get("digest") != q.digest()]
        answers, seconds = None, 0.0
        if todo:
            markdown = base.with_name(f"{base.name}.{cheap}.md").read_text(encoding="utf-8")
            started = time.perf_counter()
            answers = ask(markdown, record.get("figures", []), todo, jev_key)
            seconds = time.perf_counter() - started
        with lock:
            jev_record = record.setdefault("jev", {"seconds": 0.0, "cost_usd": 0.0, "answers": {}})
            if answers:
                jev_record["seconds"] = round(jev_record["seconds"] + seconds, 4)
                jev_record["cost_usd"] += answers.cost_usd
                jev_record.setdefault("call_usd", answers.cost_usd)  # 규칙을 새로 적용할 때 드는 값(요청 한 번)
                for question in todo:
                    jev_record["answers"][question.id] = {"probability": answers.probabilities[question.id], "digest": question.digest()}
            _write_json(record_path, record)
        return answers.cost_usd if answers else 0.0

    # 비싼 파서는 따로 부른다. Jev는 싼 파서의 글을 읽으므로 싼 파서 뒤에 부른다.
    other = None
    if expensive in todo_parsers:
        other = _PARSER_POOL.submit(contextvars.copy_context().run, run_parser, expensive)
    try:
        if cheap in todo_parsers:
            run_parser(cheap)
        jev_usd = ask_jev()
    finally:
        if other:
            wait([other])  # 실패해도 이미 부른 비싼 파서의 결과는 받아 저장한다
    if other:
        other.result()
    return parser_usd, jev_usd

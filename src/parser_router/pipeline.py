"""페이지 → 결정기 → 파서 → (그림이 있으면 차트 판정) → (필요하면 다시 파싱) → .md 파일."""

import hashlib
import json
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path

from parser_router import llamaparse
from parser_router.decider import CHART_MODEL, Decision, decide, route
from parser_router.errors import RouterError
from parser_router.jev import ChartJudgement, judge_chart
from parser_router.pages import extract_page
from parser_router.parsers import get_parser
from parser_router.pricing import page_cost
from parser_router.reducto import ParsedPage, parse_page


def _check_input(pdf: Path) -> None:
    """PDF가 아닌 파일(예: .env)은 읽어 보내기 전에 거른다."""
    if not pdf.is_file():
        raise RouterError(f"파일이 없습니다: {pdf}")
    with pdf.open("rb") as file:
        if file.read(5) != b"%PDF-":
            raise RouterError(f"PDF 파일이 아닙니다: {pdf}")


def _check_output(out_dir: Path) -> None:
    """돈을 낸 결과를 잃지 않도록, 업로드 전에 실제로 쓸 수 있는지 확인한다."""
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=out_dir):
            pass
    except OSError as error:
        raise RouterError(f"출력 폴더에 쓸 수 없습니다: {out_dir} ({error})") from error


def _save_record(md_path: Path, record: dict) -> None:
    md_path.with_suffix(".json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def _save(md_path: Path, markdown: str, record: dict) -> None:
    md_path.write_text(markdown, encoding="utf-8")
    _save_record(md_path, record)


def _unfinished_job(md_path: Path) -> dict | None:
    """앞 실행이 만들고 결과를 못 받은 작업. 다시 만들면 두 번 과금된다."""
    path = md_path.with_suffix(".json")
    return json.loads(path.read_text(encoding="utf-8")).get("unfinished_job") if path.is_file() else None


def _first_parse(
    pdf: Path,
    page: int,
    page_pdf: bytes,
    api_key: str,
    decider: Callable[[Path, int], Decision],
    parser: Callable[[bytes, str, str], ParsedPage],
    unfinished: dict | None,
) -> tuple[Decision, ParsedPage, dict]:
    """결정기가 고른 모델로 첫 파싱을 하고, 기록의 첫 모양을 만든다."""
    started = time.perf_counter()
    decision = decider(pdf, page)
    decided = time.perf_counter()
    first = parser(page_pdf, decision.model, api_key)
    first_parse_seconds = round(time.perf_counter() - decided, 4)
    record = {
        "page": page,
        "model": decision.model,
        "reasons": list(decision.reasons),
        "decide_seconds": round(decided - started, 4),
        "parse_seconds": first_parse_seconds,
        "runs": {decision.model: {"seconds": first_parse_seconds, "cost_usd": page_cost(decision.model)}},
        "cost_usd": page_cost(decision.model),
    }
    if unfinished:
        record["unfinished_job"] = unfinished
    return decision, first, record


def _judge_chart(
    record: dict,
    markdown: str,
    figures: Sequence[str],
    judge: Callable[..., ChartJudgement],
    jev_key: str,
) -> bool:
    """그림 중에 차트가 있는지 Jev에 묻고, 결과를 기록에 적은 뒤 차트인지 돌려준다."""
    judge_started = time.perf_counter()
    try:
        judgement = judge(markdown, figures, jev_key)
    except RouterError as error:
        # 판정에 실패하면 차트가 아닌 것으로 보고 표 규칙을 적용한다. 판정 비용은 더하지 않는다.
        record["judge"] = {"seconds": round(time.perf_counter() - judge_started, 4), "error": str(error)}
        # 오류 본문에 줄바꿈이 있어도 경고는 한 줄로 낸다.
        print(f"경고: Jev 판정에 실패해 차트 확인 없이 처리합니다: {' '.join(str(error).split())}", file=sys.stderr)
        return False
    record["judge"] = {
        "seconds": round(time.perf_counter() - judge_started, 4),
        "cost_usd": judgement.cost_usd,
        "chart_probability": judgement.probability,
    }
    record["cost_usd"] = round(record["cost_usd"] + judgement.cost_usd, 9)
    return judgement.has_chart


def _reparse(
    md_path: Path,
    page_pdf: bytes,
    markdown: str,
    record: dict,
    decision: Decision,
    final_decision: Decision,
    unfinished: dict | None,
    *,
    api_key: str,
    llama_key: str,
    parser: Callable[[bytes, str, str], ParsedPage],
    chart_parser: Callable[..., str],
) -> None:
    """첫 결과를 `.r-1-mini.md`로 남기고, 최종 모델로 다시 파싱해 결과와 기록을 덮어쓴다."""
    mini_path = md_path.with_name(f"{md_path.stem}.r-1-mini.md")
    mini_path.write_text(markdown, encoding="utf-8")
    reparse_started = time.perf_counter()

    def record_job(job_id: str) -> None:
        # 작업이 만들어지면 과금될 수 있으므로 결과를 기다리기 전에 남긴다. 합계 cost_usd에는 성공한 뒤에 더한다.
        record["unfinished_job"] = {"model": CHART_MODEL, "job_id": job_id, "cost_usd": page_cost(CHART_MODEL)}
        _save(md_path, markdown, record)

    try:
        if final_decision.model == CHART_MODEL:
            job_id = unfinished["job_id"] if unfinished else None
            markdown = chart_parser(page_pdf, llama_key, on_job=record_job, job_id=job_id)
        else:
            markdown = parser(page_pdf, final_decision.model, api_key).markdown
    except RouterError as error:
        message = f"{final_decision.model} 재파싱 실패. {decision.model} 결과는 저장했습니다: {md_path}\n{error}"
        if final_decision.model == CHART_MODEL and "unfinished_job" in record:
            message += (
                f"\n다시 실행하면 작업 {record['unfinished_job']['job_id']}을 조회합니다. "
                f"새로 만들려면(다시 과금) {md_path.with_suffix('.json')}의 unfinished_job을 지우세요."
            )
        raise RouterError(message) from error
    reparse_seconds = round(time.perf_counter() - reparse_started, 4)
    # r-1로 간 경우에는 아직 받지 못한 LlamaParse 작업 ID를 남겨 둔다.
    if final_decision.model == CHART_MODEL:
        record.pop("unfinished_job", None)
    record["model"] = final_decision.model
    record["parse_seconds"] = round(record["parse_seconds"] + reparse_seconds, 4)
    record["runs"][final_decision.model] = {"seconds": reparse_seconds, "cost_usd": page_cost(final_decision.model)}
    record["cost_usd"] = round(record["cost_usd"] + page_cost(final_decision.model), 9)
    _save(md_path, markdown, record)


def run(
    pdf: Path,
    page: int,
    out_dir: Path,
    api_key: str,
    decider: Callable[[Path, int], Decision] = decide,
    parser: Callable[[bytes, str, str], ParsedPage] = parse_page,
    *,
    jev_key: str = "",
    llama_key: str = "",
    judge: Callable[..., ChartJudgement] = judge_chart,
    chart_parser: Callable[..., str] = llamaparse.parse_page,
) -> Path:
    """`<out_dir>/<이름>-<해시>-p<페이지>.md`와 같은 이름의 `.json` 기록을 쓰고 `.md` 경로를 돌려준다."""
    _check_input(pdf)
    _check_output(out_dir)
    page_pdf = extract_page(pdf, page)
    # 이름이 같아도 내용이 다르면 결과가 겹치지 않게 입력 해시를 붙인다.
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()[:8]
    md_path = out_dir / f"{pdf.stem}-{digest}-p{page}.md"
    unfinished = _unfinished_job(md_path)

    decision, first, record = _first_parse(pdf, page, page_pdf, api_key, decider, parser, unfinished)
    markdown = first.markdown
    # 다시 파싱하다 실패해도 이미 과금된 첫 결과는 남도록 먼저 저장한다.
    _save(md_path, markdown, record)

    has_chart = _judge_chart(record, markdown, first.figures, judge, jev_key) if first.figures else False

    final_decision = route(markdown, has_chart)
    # 재파싱이 실패해도 왜 재시도했는지는 기록에 남긴다.
    record["reasons"] = list(final_decision.reasons)
    _save(md_path, markdown, record)
    if final_decision.model != decision.model:
        _reparse(
            md_path, page_pdf, markdown, record, decision, final_decision, unfinished,
            api_key=api_key, llama_key=llama_key, parser=parser, chart_parser=chart_parser,
        )
    return md_path


def run_parser(pdf: Path, page: int, out_dir: Path, parser_name: str, key: str, parse: Callable[..., ParsedPage] | None = None) -> Path:
    """`--parser`용. 한 파서로만 파싱해 `<out_dir>/<파서 이름>/`에 `.md`와 `.json` 기록을 쓴다. Jev 판정과 재파싱은 하지 않는다.

    작업을 만들고 기다리는 파서는 작업 ID를 먼저 기록한다. 실패한 뒤 다시 실행하면 새로 만들지 않고 그 작업을 조회한다.
    """
    selected = get_parser(parser_name)
    parse = parse or selected.parse
    _check_input(pdf)
    out_dir = out_dir / selected.name
    _check_output(out_dir)
    page_pdf = extract_page(pdf, page)
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()[:8]
    md_path = out_dir / f"{pdf.stem}-{digest}-p{page}.md"
    unfinished = _unfinished_job(md_path)

    record = {"page": page, "model": selected.name, "reasons": [], "decide_seconds": 0.0, "parse_seconds": 0.0, "runs": {}, "cost_usd": 0.0}
    if unfinished:
        record["unfinished_job"] = unfinished

    def record_job(job_id: str) -> None:
        # 작업이 만들어지면 과금될 수 있으므로 결과를 기다리기 전에 남긴다. 합계 cost_usd에는 성공한 뒤에 더한다.
        record["unfinished_job"] = {"model": selected.name, "job_id": job_id, "cost_usd": selected.cost_per_page}
        _save_record(md_path, record)

    started = time.perf_counter()
    try:
        parsed = parse(page_pdf, key, on_job=record_job, job_id=unfinished["job_id"] if unfinished else None)
    except RouterError as error:
        message = f"{selected.name} 파싱 실패: {error}"
        if "unfinished_job" in record:
            message += (
                f"\n다시 실행하면 작업 {record['unfinished_job']['job_id']}을 조회합니다. "
                f"새로 만들려면(다시 과금) {md_path.with_suffix('.json')}의 unfinished_job을 지우세요."
            )
        raise RouterError(message) from error
    seconds = round(time.perf_counter() - started, 4)
    record.pop("unfinished_job", None)
    record["parse_seconds"] = seconds
    record["runs"] = {selected.name: {"seconds": seconds, "cost_usd": selected.cost_per_page, "boxes": [asdict(box) for box in parsed.boxes]}}
    record["cost_usd"] = selected.cost_per_page
    _save(md_path, parsed.markdown, record)
    return md_path

"""페이지 → 결정기 → 파서 → (필요하면 다시 파싱) → .md 파일."""

import hashlib
import json
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from parser_router.decider import Decision, decide, route
from parser_router.errors import RouterError
from parser_router.pages import extract_page
from parser_router.pricing import page_cost
from parser_router.reducto import parse_page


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


def _save(md_path: Path, markdown: str, record: dict) -> None:
    md_path.write_text(markdown, encoding="utf-8")
    md_path.with_suffix(".json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def run(
    pdf: Path,
    page: int,
    out_dir: Path,
    api_key: str,
    decider: Callable[[Path, int], Decision] = decide,
    parser: Callable[[bytes, str, str], str] = parse_page,
) -> Path:
    """`<out_dir>/<이름>-<해시>-p<페이지>.md`와 같은 이름의 `.json` 기록을 쓰고 `.md` 경로를 돌려준다."""
    _check_input(pdf)
    _check_output(out_dir)
    page_pdf = extract_page(pdf, page)
    # 이름이 같아도 내용이 다르면 결과가 겹치지 않게 입력 해시를 붙인다.
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()[:8]
    md_path = out_dir / f"{pdf.stem}-{digest}-p{page}.md"

    started = time.perf_counter()
    decision = decider(pdf, page)
    decided = time.perf_counter()
    markdown = parser(page_pdf, decision.model, api_key)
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
    # 다시 파싱하다 실패해도 이미 과금된 첫 결과는 남도록 먼저 저장한다.
    _save(md_path, markdown, record)

    final_decision = route(markdown)
    if final_decision.model == decision.model:
        record["reasons"] = list(final_decision.reasons)
        _save(md_path, markdown, record)
        return md_path
    try:
        mini_path = md_path.with_name(f"{md_path.stem}.r-1-mini.md")
        mini_path.write_text(markdown, encoding="utf-8")
        # 재파싱이 실패해도 표를 감지해 재시도했다는 이유는 기록에 남긴다.
        record["reasons"] = list(final_decision.reasons)
        _save(md_path, markdown, record)
        reparse_started = time.perf_counter()
        markdown = parser(page_pdf, final_decision.model, api_key)
    except RouterError as error:
        raise RouterError(f"{final_decision.model} 재파싱 실패. {decision.model} 결과는 저장했습니다: {md_path}\n{error}") from error
    reparse_seconds = round(time.perf_counter() - reparse_started, 4)
    record["model"] = final_decision.model
    record["reasons"] = list(final_decision.reasons)
    record["parse_seconds"] = round(record["parse_seconds"] + reparse_seconds, 4)
    record["runs"][final_decision.model] = {"seconds": reparse_seconds, "cost_usd": page_cost(final_decision.model)}
    record["cost_usd"] = round(sum(run["cost_usd"] for run in record["runs"].values()), 6)
    _save(md_path, markdown, record)
    return md_path

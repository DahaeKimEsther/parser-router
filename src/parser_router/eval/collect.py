"""공개 결과 또는 명시적 API 호출로 결과 저장소를 채운다.

- `from_public`: ParseBench-2 공개 결과를 가져온다. 무료.
- `from_parse_bench`: parse-bench의 Reducto 파이프라인(`reducto_r1`, `reducto_r1_mini`)으로 직접 파싱한다. 유료.
  공개 결과와 설정·형식이 같고 원본 응답이 남아 layout 채점이 된다.
- `from_api`: 우리 `reducto.py`로 직접 파싱한다. 유료. 원본 응답이 없어 layout 채점은 안 된다.
- `collect_charts`: 저장된 r-1-mini 결과에 그림이 있는 쪽을 Jev로 판정하고, 차트면 LlamaParse로 파싱한다. 유료.
"""

import json
import os
import subprocess
import tempfile
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from parser_router import llamaparse
from parser_router.decider import CHART_MODEL
from parser_router.errors import RouterError
from parser_router.eval.store import (
    job_path,
    load,
    load_job,
    load_judgement,
    save,
    save_job,
    save_judgement,
)
from parser_router.jev import MAX_TEXT_CHARS, judge_chart
from parser_router.pages import extract_page
from parser_router.pricing import jev_cost, page_cost
from parser_router.reducto import parse_page


def read_samples(samples: Path, data_dir: Path) -> list[Path]:
    docs = [line.strip() for line in samples.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [data_dir / f"{doc}.pdf" for doc in docs]


def from_public(jsonl: Path, model: str, data_dir: Path, samples: Path, cache_dir: Path, force: bool = False) -> int:
    allowed = {path.stem for path in read_samples(samples, data_dir)}
    records: dict[str, dict] = {}
    with jsonl.open(encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            raw = json.loads(line)
            example_id = raw.get("request", {}).get("example_id", "")
            doc = example_id.removeprefix("layout/")
            if doc in allowed:
                records.setdefault(doc, raw)
    count = 0
    for doc, raw in records.items():
        source = data_dir / f"{doc}.pdf"
        if load(cache_dir, model, source) is not None and not force:
            continue
        count += save_result(cache_dir, model, source, raw, "public", force)
    return count


def save_result(cache_dir: Path, model: str, source: Path, raw: dict[str, Any], origin: str, force: bool = False) -> bool:
    """parse-bench `result.json` 형식(공개 결과 한 줄과 같음) 하나를 저장본으로 쓴다."""
    markdown = raw.get("output", {}).get("markdown", "")
    if not isinstance(markdown, str):
        raise RouterError(f"결과에 마크다운이 없습니다: {source.stem}")
    milliseconds = raw.get("latency_in_ms")
    cost = raw.get("raw_output", {}).get("cost_usd", page_cost(model))
    # LlamaParse 공개 결과의 비용은 그 실행의 크레딧 수라, 우리 가격표(`pricing.py`)로 통일한다.
    if model == CHART_MODEL or not isinstance(cost, (int, float)):
        cost = page_cost(model)
    return save(cache_dir, model, source, 1, markdown, float(milliseconds or 0) / 1000, float(cost), origin, raw, force)


PIPELINES = {"r-1": "reducto_r1", "r-1-mini": "reducto_r1_mini"}


def from_parse_bench(
    model: str,
    data_dir: Path,
    samples: Path,
    cache_dir: Path,
    api_key: str,
    limit: int | None = None,
    command: str = "parse-bench",
    runner=subprocess.run,
) -> int:
    """저장본에 없는 쪽만 parse-bench로 파싱해 저장한다(유료). 저장한 쪽 수를 돌려준다."""
    if model not in PIPELINES:
        raise RouterError(f"parse-bench 파이프라인이 없는 모델입니다: {model}")
    if not api_key:
        raise RouterError("REDUCTO_API_KEY가 없습니다.")
    missing = [path for path in read_samples(samples, data_dir) if load(cache_dir, model, path) is None]
    if limit is not None:
        missing = missing[:limit]
    if not missing:
        return 0
    with tempfile.TemporaryDirectory(prefix="parser-router-collect-") as temporary:
        root = Path(temporary)
        inputs = root / "in/layout"
        outputs = root / "out"
        inputs.mkdir(parents=True)
        for source in missing:
            test_json = source.with_suffix(".test.json")
            if not source.is_file() or not test_json.is_file():
                raise RouterError(f"PDF나 정답 파일이 없습니다: {source}")
            (inputs / source.name).symlink_to(source.resolve())
            (inputs / test_json.name).symlink_to(test_json.resolve())
        env = os.environ.copy()
        env["REDUCTO_API_KEY"] = api_key
        env["PYTHONUTF8"] = "1"
        run_error = None
        try:
            runner(
                [command, "inference", "run", PIPELINES[model], "--input_dir", str(root / "in"), "--output_dir", str(outputs), "--no_rich=True"],
                check=True,
                env=env,
            )
        except (subprocess.CalledProcessError, FileNotFoundError, OSError) as error:
            run_error = error
        # 실행이 중간에 실패해도 이미 생긴 결과는 먼저 저장한다. 그래야 다시 실행할 때 다시 보내(재과금) 지 않는다.
        saved, failed = 0, []
        for source in missing:
            found = sorted(outputs.glob(f"**/{source.stem}.result.json"))
            if not found:
                failed.append(source.stem)
                continue
            saved += save_result(cache_dir, model, source, json.loads(found[0].read_text(encoding="utf-8")), "api")
    if run_error is not None:
        raise RouterError(f"parse-bench 추론 실행 실패 ({command}): {run_error}. 이미 나온 {saved}쪽은 저장했고 {len(failed)}쪽은 결과가 없습니다.") from run_error
    if failed:
        raise RouterError(f"{len(missing)}쪽 중 {len(failed)}쪽의 결과가 없습니다(저장한 쪽 {saved}개는 남김): {', '.join(failed[:5])}")
    return saved


def from_api(
    model: str,
    data_dir: Path,
    samples: Path,
    cache_dir: Path,
    limit: int | None = None,
    api_key: str | None = None,
    parser=parse_page,
) -> int:
    key = api_key or os.environ.get("REDUCTO_API_KEY", "")
    if not key:
        raise RouterError("REDUCTO_API_KEY가 없습니다.")
    missing = [path for path in read_samples(samples, data_dir) if load(cache_dir, model, path) is None]
    if limit is not None:
        missing = missing[:limit]
    for source in missing:
        started = time.perf_counter()
        markdown = parser(extract_page(source, 1), model, key).markdown
        save(cache_dir, model, source, 1, markdown, time.perf_counter() - started, page_cost(model), "api")
    return len(missing)


def _figures(record: dict[str, Any]) -> list[str]:
    """parse-bench 형식 저장본에 남은 Reducto 원본 응답에서 그림 블록의 설명을 꺼낸다."""
    result = ((record.get("raw") or {}).get("raw_output") or {}).get("result") or {}
    return [
        block.get("content") or ""
        for chunk in result.get("chunks") or []
        for block in chunk.get("blocks") or []
        if block.get("type") == "Figure"
    ]


def _jev_estimate(markdown: str, figures: list[str]) -> float:
    """보내는 글자 수로 어림한 Jev 비용(4글자를 1토큰으로 본다)."""
    half = MAX_TEXT_CHARS // 2
    return jev_cost((min(len(markdown), half) + min(len("\n".join(figures)), half)) // 4 + 100)


# 원래 라벨 -> 화면에 보일 종류. parse-bench `layout_label_mapping.py`를 옮겼다. 채점기는 원래 라벨을 스스로 바꾼다.
LLAMA_LABELS = {
    "doc_title": "Title", "title": "Title", "paragraph_title": "Section-header", "section-header": "Section-header",
    "heading": "Section-header", "text": "Text", "number": "Text", "abstract": "Text", "content": "Text",
    "reference": "Text", "aside_text": "Text", "reference_content": "Text", "formula_number": "Text",
    "header": "Page-header", "page-header": "Page-header", "footer": "Page-footer", "page-footer": "Page-footer",
    "footnote": "Footnote", "image": "Picture", "picture": "Picture", "chart": "Picture", "seal": "Picture",
    "figure_title": "Caption", "caption": "Caption", "table": "Table", "formula": "Formula", "algorithm": "Code",
    "code": "Code", "list-item": "List-item", "document-index": "Document Index", "form": "Form",
    "key-value-region": "Key-Value Region", "checkbox-selected": "Checkbox-Selected",
    "checkbox-unselected": "Checkbox-Unselected",
}


def _layout_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """API `items`를 parse-bench의 레이아웃 항목으로 바꾼다. 묶음(목록, 머리글)은 안의 항목을 꺼낸다."""
    result = []
    for item in items:
        if item.get("items"):
            result += _layout_items(item["items"])
            continue
        for box in item.get("bbox") or []:
            # 공식 응답 예시의 bbox에는 x, y, w, h만 있다. 라벨이 없으면 항목의 type을 쓴다.
            kind = item.get("type")
            label = box.get("label") or {"link": "text", "list": "text"}.get(kind, kind)
            if not label:
                continue
            # 채점기가 bbox의 label을 읽으므로 채워 넣는다.
            box = {**box, "label": label}
            result.append({
                "type": LLAMA_LABELS.get(label, label),
                "value": item.get("value") or "",
                "md": item.get("md") or "",
                "bbox": box,
                "layout_segments": [box],
            })
    return result


def layout_result(response: dict[str, Any], source: Path, started: datetime, seconds: float) -> dict[str, Any]:
    """LlamaParse 응답을 parse-bench `result.json` 형식으로 바꾼다.

    상자를 하나도 못 만들면 `output` 없이 원본 응답만 남긴다(돈 낸 응답은 버리지 않는다).
    """
    pages = []
    for page in (response.get("items") or {}).get("pages") or []:
        items = _layout_items(page.get("items") or [])
        if items:
            markdown = "\n\n".join(item["md"] for item in items if item["md"])
            pages.append({"page_number": page["page_number"], "width": page["page_width"], "height": page["page_height"], "md": markdown, "items": items})
    if not pages:
        return {"raw_output": response}
    example_id, pipeline = f"layout/{source.stem}", "llamaparse_agentic_plus"
    markdown = "\n\n".join(page["markdown"] for page in response["markdown"]["pages"])
    return {
        "request": {"example_id": example_id, "source_file_path": str(source), "product_type": "parse"},
        "pipeline_name": pipeline,
        "product_type": "parse",
        "raw_output": response,
        "output": {
            "task_type": "parse",
            "example_id": example_id,
            "pipeline_name": pipeline,
            "markdown": markdown,
            "pages": [{"page_index": 0, "markdown": markdown}],
            "layout_pages": pages,
        },
        "started_at": started.isoformat(),
        "completed_at": datetime.now().isoformat(),
        "latency_in_ms": int(seconds * 1000),
    }


def collect_charts(
    data_dir: Path,
    samples: Path,
    cache_dir: Path,
    jev_key: str,
    llama_key: str,
    confirm: Callable[[str], bool],
    limit: int | None = None,
    judge=judge_chart,
    chart_parser=llamaparse.parse_page,
) -> tuple[int, int]:
    """저장본에 없는 차트 판정과 LlamaParse 결과를 채운다. (새로 판정한 쪽 수, 새로 파싱한 쪽 수)를 돌려준다.

    유료 호출 전마다 쪽수와 예상 비용을 `confirm`에 넘기고, 거절하면 멈춘다.
    `limit`은 그림이 있는 쪽 중 앞에서부터 처리할 쪽 수다.
    LlamaParse 작업 ID는 만들자마자 저장한다. 결과를 못 받은 작업이 있으면 새로 만들지 않고 그 작업을 다시 조회한다.
    """
    pages = []
    for source in read_samples(samples, data_dir):
        record = load(cache_dir, "r-1-mini", source)
        if record is not None and (figures := _figures(record)):
            pages.append((source, record["md"], figures))
    pages = pages[:limit]

    def needs_parse(source: Path) -> bool:
        judgement = load_judgement(cache_dir, source)
        return bool(judgement and judgement["has_chart"]) and load(cache_dir, CHART_MODEL, source) is None

    unjudged = [page for page in pages if load_judgement(cache_dir, page[0]) is None]
    price = page_cost(CHART_MODEL)
    if unjudged:
        estimate = sum(_jev_estimate(markdown, figures) for _, markdown, figures in unjudged)
        known = sum(needs_parse(source) for source, _, _ in pages)
        if not confirm(
            f"그림이 있는 {len(pages)}쪽 중 {len(unjudged)}쪽을 Jev로 판정합니다(예상 ${estimate:.4f}). "
            f"이어서 차트인 쪽만 LlamaParse로 파싱합니다(최대 {known + len(unjudged)}쪽, ${(known + len(unjudged)) * price:.2f}). "
            "파싱 전에 한 번 더 묻습니다.\n(Jev 비용은 보내는 글자 수로 어림한 추정치입니다.)"
        ):
            return 0, 0
        for source, markdown, figures in unjudged:
            result = judge(markdown, figures, jev_key)
            save_judgement(cache_dir, source, result.has_chart, result.probability, result.cost_usd)

    targets = [source for source, _, _ in pages if needs_parse(source)]
    if not targets:
        return len(unjudged), 0
    pending = sum(load_job(cache_dir, CHART_MODEL, source) is not None for source in targets)
    message = f"차트로 판정된 {len(targets)}쪽을 LlamaParse로 파싱합니다(예상 ${(len(targets) - pending) * price:.2f})."
    if pending:
        message += f" 그중 {pending}쪽은 이미 만든 작업을 다시 조회하며 새 작업을 만들지 않습니다."
    if not confirm(message):
        return len(unjudged), 0
    for source in targets:
        started_at, started = datetime.now(), time.perf_counter()
        job_id = load_job(cache_dir, CHART_MODEL, source)
        responses: list[dict[str, Any]] = []
        try:
            markdown = chart_parser(
                extract_page(source, 1),
                llama_key,
                on_job=lambda new_id, source=source: save_job(cache_dir, CHART_MODEL, source, new_id),
                job_id=job_id,
                on_result=responses.append,
            )
        except RouterError as error:
            path = job_path(cache_dir, CHART_MODEL, source)
            if not path.is_file():
                raise
            raise RouterError(
                f"{error}\n작업 ID를 저장했습니다: {path}\n다시 실행하면 이 작업을 조회합니다. "
                "작업이 실패로 끝나 새로 만들려면(다시 과금) 이 파일을 지우세요."
            ) from error
        seconds = time.perf_counter() - started
        raw = layout_result(responses[0], source, started_at, seconds) if responses else None
        save(cache_dir, CHART_MODEL, source, 1, markdown, seconds, price, "api", raw)
        job_path(cache_dir, CHART_MODEL, source).unlink(missing_ok=True)
    return len(unjudged), len(targets)

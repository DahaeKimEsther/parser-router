"""공개 결과 또는 명시적 API 호출로 결과 저장소를 채운다.

직접 호출 결과에는 parse-bench 응답 원본이 없으므로 layout 점수를 채점할 수 없다.
"""

import json
import os
import time
from pathlib import Path

from parser_router.errors import RouterError
from parser_router.eval.store import load, save
from parser_router.pages import extract_page
from parser_router.pricing import page_cost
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
        markdown = raw.get("output", {}).get("markdown", "")
        if not isinstance(markdown, str):
            raise RouterError(f"공개 결과에 마크다운이 없습니다: {doc}")
        milliseconds = raw.get("latency_in_ms")
        cost = raw.get("raw_output", {}).get("cost_usd", page_cost(model))
        if not isinstance(cost, (int, float)):
            cost = page_cost(model)
        count += save(cache_dir, model, source, 1, markdown, float(milliseconds or 0) / 1000, float(cost), "public", raw, force)
    return count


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
        markdown = parser(extract_page(source, 1), model, key)
        save(cache_dir, model, source, 1, markdown, time.perf_counter() - started, page_cost(model), "api")
    return len(missing)

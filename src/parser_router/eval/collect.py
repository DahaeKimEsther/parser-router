"""공개 결과 또는 명시적 API 호출로 결과 저장소를 채운다.

- `from_public`: ParseBench-2 공개 결과를 가져온다. 무료.
- `from_parse_bench`: parse-bench의 Reducto 파이프라인(`reducto_r1`, `reducto_r1_mini`)으로 직접 파싱한다. 유료.
  공개 결과와 설정·형식이 같고 원본 응답이 남아 layout 채점이 된다.
- `from_api`: 우리 `reducto.py`로 직접 파싱한다. 유료. 원본 응답이 없어 layout 채점은 안 된다.
"""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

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
        count += save_result(cache_dir, model, source, raw, "public", force)
    return count


def save_result(cache_dir: Path, model: str, source: Path, raw: dict[str, Any], origin: str, force: bool = False) -> bool:
    """parse-bench `result.json` 형식(공개 결과 한 줄과 같음) 하나를 저장본으로 쓴다."""
    markdown = raw.get("output", {}).get("markdown", "")
    if not isinstance(markdown, str):
        raise RouterError(f"결과에 마크다운이 없습니다: {source.stem}")
    milliseconds = raw.get("latency_in_ms")
    cost = raw.get("raw_output", {}).get("cost_usd", page_cost(model))
    if not isinstance(cost, (int, float)):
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
        markdown = parser(extract_page(source, 1), model, key)
        save(cache_dir, model, source, 1, markdown, time.perf_counter() - started, page_cost(model), "api")
    return len(missing)

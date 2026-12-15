"""저장된 공개 원본 결과를 parse-bench로 채점한다."""

import csv
import json
import os
import subprocess
import tempfile
from pathlib import Path

from parser_router.errors import RouterError
from parser_router.eval.collect import read_samples
from parser_router.eval.datasets import run_id
from parser_router.eval.store import load


def read_scores(csv_path: Path) -> dict[str, float]:
    scores = {}
    with csv_path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            example_id = row.get("example_id", "")
            score = row.get("layout_grounding_pass_rate", "")
            if example_id.startswith("layout/") and score:
                scores[example_id.removeprefix("layout/")] = float(score)
    return scores


def score_path(cache_dir: Path, samples: Path, model: str) -> Path:
    """점수 파일은 실행(페이지 목록)마다 따로 둔다: `scores/<run_id>/<model>.json`."""
    return cache_dir / "scores" / run_id(samples) / f"{model}.json"


def score_model(
    model: str,
    data_dir: Path,
    samples: Path,
    cache_dir: Path,
    command: str = "parse-bench",
    runner=subprocess.run,
) -> dict[str, float]:
    target = score_path(cache_dir, samples, model)
    score_dir = target.parent
    score_dir.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    paths = read_samples(samples, data_dir)
    with tempfile.TemporaryDirectory(prefix="parser-router-score-") as temporary:
        root = Path(temporary)
        out = root / "out/layout"
        gt = root / "gt/layout"
        report = root / "rep"
        out.mkdir(parents=True)
        gt.mkdir(parents=True)
        for source in paths:
            result = load(cache_dir, model, source)
            if result is None or result["raw"] is None or "output" not in result["raw"]:
                continue
            (out / f"{source.stem}.result.json").write_text(json.dumps(result["raw"], ensure_ascii=False) + "\n", encoding="utf-8")
            test_json = source.with_suffix(".test.json")
            if not test_json.is_file():
                raise RouterError(f"정답 파일이 없습니다: {test_json}")
            (gt / test_json.name).symlink_to(test_json.resolve())
            (gt / source.name).symlink_to(source.resolve())
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        try:
            runner(
                [command, "evaluation", "run", str(root / "out"), "--test_cases_dir", str(root / "gt"), "--report_dir", str(report), "--export_html=False", "--next=True", "--next_only=True"],
                check=True,
                env=env,
            )
        except (subprocess.CalledProcessError, FileNotFoundError, OSError) as error:
            raise RouterError(f"parse-bench 채점 실행 실패 ({command}): {error}") from error
        csv_path = report / "_evaluation_results.csv"
        if not csv_path.is_file():
            raise RouterError(f"parse-bench 결과 CSV가 없습니다: {csv_path}")
        scored = read_scores(csv_path)
    if not scored:
        raise RouterError(
            f"parse-bench가 {model}의 점수를 하나도 내지 않았습니다. 점수 파일을 쓰지 않습니다. "
            "채점할 원본 응답이 있는지, LlamaParse라면 parse-bench에 llama-cloud 패키지가 있는지 확인하세요."
        )
    temporary_path = score_dir / f".{model}.json.tmp"
    try:
        temporary_path.write_text(json.dumps(scored, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary_path.replace(target)
    finally:
        temporary_path.unlink(missing_ok=True)
    return scored

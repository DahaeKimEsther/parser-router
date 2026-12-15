"""화면 계약(docs/output-format.md)에 맞는 평가 JSON을 생성한다.

실행 하나의 결과는 `<eval_dir>/runs/<run_id>/`에 쓰고, `<eval_dir>/runs.json`의 목록을 갱신한다.
"""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from parser_router.decider import CHART_MODEL
from parser_router.eval.collect import read_samples
from parser_router.eval.datasets import PARSEBENCH, Dataset, run_id
from parser_router.eval.score import score_path
from parser_router.eval.store import load, load_judgement
from parser_router.eval.strategies import aggregate, page_strategies


def _ground_truth(test_path: Path) -> list[dict[str, Any]]:
    data = json.loads(test_path.read_text(encoding="utf-8"))
    result = []
    for rule in data.get("test_rules", []):
        attributes = rule.get("attributes", {})
        bbox = rule.get("bbox")
        if rule.get("granularity") in ("line", "word") or attributes.get("grade") == "none" or bbox is None:
            continue
        result.append({"class": rule.get("canonical_class"), "bbox": bbox})
    return result


def _title(test: dict[str, Any]) -> str | None:
    """화면에 보일 이름. 정답의 metadata에 원본 문서명이 있으면 `<문서명> · 원본 <쪽>쪽`, 없으면 None."""
    metadata = test.get("metadata")
    name = metadata.get("original_filename") if isinstance(metadata, dict) else None
    if not isinstance(name, str) or not name:
        return None
    page_no = metadata.get("page_no")
    return f"{name} · 원본 {page_no}쪽" if isinstance(page_no, int) else name


def _boxes(raw: dict[str, Any] | None, model: str) -> list[dict[str, Any]]:
    """저장본 raw의 레이아웃 상자(읽는 순서 그대로). 상자가 없는 형식이면 빈 목록."""
    layout_pages = ((raw or {}).get("output") or {}).get("layout_pages") or [{}]
    if model == CHART_MODEL:
        # LlamaParse 좌표는 page point라 쪽 크기로 나눈다. 종류는 `type`에 있다(`bbox.label`은 원래 라벨).
        page = layout_pages[0]
        return [
            {
                "label": item["type"],
                "bbox": [box["x"] / page["width"], box["y"] / page["height"], box["w"] / page["width"], box["h"] / page["height"]],
                "text": item.get("value") or item.get("md") or "",
            }
            for item in page.get("items") or []
            for box in item.get("layout_segments") or [item["bbox"]]
        ]
    return [
        {"label": item["bbox"]["label"], "bbox": [item["bbox"][key] for key in ("x", "y", "w", "h")], "text": item["value"]}
        for item in layout_pages[0].get("items") or []
    ]


def run_dir(eval_dir: Path, samples: Path) -> Path:
    return eval_dir / "runs" / run_id(samples)


def build_report(
    data_dir: Path,
    samples: Path,
    cache_dir: Path,
    out_dir: Path,
    dataset: Dataset = PARSEBENCH,
    oracle_tolerance: float = 0,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """`out_dir`는 실행 폴더다. 파일 안의 경로는 이 폴더 기준 상대 경로로 쓴다."""
    score_maps = {}
    models = ("r-1-mini", "r-1", CHART_MODEL)
    for model in models:
        path = score_path(cache_dir, samples, model)
        score_maps[model] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    pages = []
    for source in read_samples(samples, data_dir):
        doc = source.stem
        test_path = source.with_suffix(".test.json")
        test = json.loads(test_path.read_text(encoding="utf-8"))
        results = {}
        for model in models:
            record = load(cache_dir, model, source)
            if record is not None:
                results[model] = {
                    "md": record["md"],
                    "seconds": record["seconds"],
                    "cost_usd": record["cost_usd"],
                    "score": score_maps[model].get(doc),
                    "origin": record["origin"],
                }
                if boxes := _boxes(record["raw"], model):
                    results[model]["boxes"] = boxes
        judgement = load_judgement(cache_dir, source)
        judge = {key: judgement[key] for key in ("has_chart", "chart_probability", "cost_usd")} if judgement else None
        decisions = page_strategies(results, oracle_tolerance, judge)
        routed_choice = decisions["routed"]
        oracle_choice = decisions["oracle"]
        image_path = out_dir / "pages" / f"{doc}-p1.png"
        pages.append({
            "id": f"{doc}-p1",
            "doc": doc,
            "page": 1,
            "title": _title(test),
            "source": os.path.relpath(source, out_dir),
            "image": f"pages/{doc}-p1.png" if image_path.is_file() else None,
            "tags": test.get("tags", []),
            "results": results,
            "routed": {
                "model": routed_choice["model"],
                "reasons": routed_choice["reasons"],
                "cost_usd": routed_choice["cost_usd"],
                "score": routed_choice["score"],
            },
            "oracle": {"model": oracle_choice["model"], "cost_usd": oracle_choice["cost_usd"], "score": oracle_choice["score"]},
            "gt": _ground_truth(test_path),
        })
        if judge:
            pages[-1]["judge"] = judge
    pages.sort(key=lambda page: page["id"])
    metrics = aggregate(pages, oracle_tolerance)
    summary = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "metric": "layout_grounding_pass_rate",
        "dataset": f"{dataset.label} (PDF {len(pages)}쪽)",
        "run_id": run_id(samples),
        "dataset_id": dataset.id,
        "dataset_source": dict(dataset.source),
        "pages_list": {"path": samples.as_posix(), "sha256": hashlib.sha256(samples.read_bytes()).hexdigest()},
        "gt_note": dataset.gt_note,
        "pages": len(pages),
        "scored_pages": sum(all(page["results"].get(model, {}).get("score") is not None for model in ("r-1-mini", "r-1")) for page in pages),
        "oracle_tolerance": oracle_tolerance,
        "strategies": [{"name": name, **metrics[name]} for name in ("r-1-only", "mini-only", "routed", "oracle")],
    }
    return summary, pages


def write_report(
    data_dir: Path,
    samples: Path,
    cache_dir: Path,
    eval_dir: Path,
    dataset: Dataset = PARSEBENCH,
    oracle_tolerance: float = 0,
) -> tuple[Path, Path]:
    out_dir = run_dir(eval_dir, samples)
    summary, pages = build_report(data_dir, samples, cache_dir, out_dir, dataset, oracle_tolerance)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_path, pages_path = out_dir / "summary.json", out_dir / "pages.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    pages_path.write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")
    update_runs_index(eval_dir, summary, dataset)
    return summary_path, pages_path


def update_runs_index(eval_dir: Path, summary: dict[str, Any], dataset: Dataset) -> Path:
    """`runs.json`에서 이 실행의 항목을 더하거나 바꾼다. 순서는 id 순."""
    index_path = eval_dir / "runs.json"
    runs = json.loads(index_path.read_text(encoding="utf-8")).get("runs", []) if index_path.is_file() else []
    identifier = summary["run_id"]
    label = f"{dataset.label} {summary['pages']}쪽"
    if identifier != f"{dataset.id}-{summary['pages']}":
        label += f" ({identifier})"
    entry = {
        "id": identifier,
        "label": label,
        "dataset_id": dataset.id,
        "pages": summary["pages"],
        "scored_pages": summary["scored_pages"],
        "path": f"runs/{identifier}",
        "generated_at": summary["generated_at"],
    }
    runs = sorted([run for run in runs if run.get("id") != identifier] + [entry], key=lambda run: run["id"])
    index = {"generated_at": datetime.now().astimezone().isoformat(), "runs": runs}
    eval_dir.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return index_path

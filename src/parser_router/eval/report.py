"""화면 계약에 맞는 평가 JSON을 생성한다."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from parser_router.eval.collect import read_samples
from parser_router.eval.store import load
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


def build_report(
    data_dir: Path,
    samples: Path,
    cache_dir: Path,
    out_dir: Path,
    scores_dir: Path | None = None,
    oracle_tolerance: float = 0,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    score_root = scores_dir or cache_dir / "scores"
    score_maps = {}
    for model in ("r-1-mini", "r-1"):
        path = score_root / f"{model}.json"
        score_maps[model] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    pages = []
    for source in read_samples(samples, data_dir):
        doc = source.stem
        test_path = source.with_suffix(".test.json")
        test = json.loads(test_path.read_text(encoding="utf-8"))
        results = {}
        for model in ("r-1-mini", "r-1"):
            record = load(cache_dir, model, source)
            if record is not None:
                results[model] = {
                    "md": record["md"],
                    "seconds": record["seconds"],
                    "cost_usd": record["cost_usd"],
                    "score": score_maps[model].get(doc),
                    "origin": record["origin"],
                }
        decisions = page_strategies(results, oracle_tolerance)
        routed_choice = decisions["routed"]
        oracle_choice = decisions["oracle"]
        image_path = out_dir / "pages" / f"{doc}-p1.png"
        pages.append({
            "id": f"{doc}-p1",
            "doc": doc,
            "page": 1,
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
    pages.sort(key=lambda page: page["id"])
    metrics = aggregate(pages, oracle_tolerance)
    summary = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "metric": "layout_grounding_pass_rate",
        "dataset": "ParseBench-2 layout (PDF 514쪽)",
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
    out_dir: Path,
    scores_dir: Path | None = None,
    oracle_tolerance: float = 0,
) -> tuple[Path, Path]:
    summary, pages = build_report(data_dir, samples, cache_dir, out_dir, scores_dir, oracle_tolerance)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_path, pages_path = out_dir / "summary.json", out_dir / "pages.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    pages_path.write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary_path, pages_path

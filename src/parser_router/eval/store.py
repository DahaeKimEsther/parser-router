"""평가 결과 저장소."""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any


def result_paths(cache_dir: Path, model: str, source: Path, page: int = 1) -> dict[str, Path]:
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    stem = f"{digest}-p{page}"
    folder = cache_dir / model
    return {suffix: folder / f"{stem}.{suffix}" for suffix in ("md", "json", "raw.json")}


def load(cache_dir: Path, model: str, source: Path, page: int = 1) -> dict[str, Any] | None:
    paths = result_paths(cache_dir, model, source, page)
    if not paths["md"].is_file() or not paths["json"].is_file():
        return None
    record = json.loads(paths["json"].read_text(encoding="utf-8"))
    record["md"] = paths["md"].read_text(encoding="utf-8")
    record["raw"] = json.loads(paths["raw.json"].read_text(encoding="utf-8")) if paths["raw.json"].is_file() else None
    return record


def save(
    cache_dir: Path,
    model: str,
    source: Path,
    page: int,
    markdown: str,
    seconds: float,
    cost_usd: float,
    origin: str,
    raw: dict[str, Any] | None = None,
    force: bool = False,
) -> bool:
    paths = result_paths(cache_dir, model, source, page)
    if paths["json"].exists() and not force:
        return False
    paths["md"].parent.mkdir(parents=True, exist_ok=True)
    doc = source.stem
    record = {
        "doc": doc,
        "page": page,
        "model": model,
        "seconds": seconds,
        "cost_usd": cost_usd,
        "origin": origin,
        "saved_at": datetime.now().astimezone().isoformat(),
    }
    # `load`는 md와 json이 있으면 저장된 것으로 본다. 원본 응답(과금)을 먼저 쓰고 json을 마지막에 써야, 중간에 실패해도 다시 조회한다.
    if raw is not None:
        paths["raw.json"].write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    elif paths["raw.json"].exists():
        paths["raw.json"].unlink()
    paths["md"].write_text(markdown, encoding="utf-8")
    paths["json"].write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def _judgement_path(cache_dir: Path, source: Path) -> Path:
    return result_paths(cache_dir, "jev", source)["json"]


def load_judgement(cache_dir: Path, source: Path) -> dict[str, Any] | None:
    """저장해 둔 Jev 차트 판정. 없으면 None."""
    path = _judgement_path(cache_dir, source)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def save_judgement(cache_dir: Path, source: Path, has_chart: bool, probability: float, cost_usd: float) -> None:
    path = _judgement_path(cache_dir, source)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "doc": source.stem,
        "has_chart": has_chart,
        "chart_probability": probability,
        "cost_usd": cost_usd,
        "saved_at": datetime.now().astimezone().isoformat(),
    }
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def job_path(cache_dir: Path, model: str, source: Path) -> Path:
    """만들었지만 아직 결과를 받지 못한 작업의 ID를 두는 파일."""
    return result_paths(cache_dir, model, source)["json"].with_suffix(".job.json")


def load_job(cache_dir: Path, model: str, source: Path) -> str | None:
    path = job_path(cache_dir, model, source)
    return json.loads(path.read_text(encoding="utf-8"))["job_id"] if path.is_file() else None


def save_job(cache_dir: Path, model: str, source: Path, job_id: str) -> None:
    path = job_path(cache_dir, model, source)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"doc": source.stem, "job_id": job_id}, ensure_ascii=False), encoding="utf-8")

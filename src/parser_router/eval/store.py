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
    paths["md"].write_text(markdown, encoding="utf-8")
    paths["json"].write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    if raw is not None:
        paths["raw.json"].write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    elif paths["raw.json"].exists():
        paths["raw.json"].unlink()
    return True

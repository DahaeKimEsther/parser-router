"""쪽 목록과 상세. 엔진이 저장 폴더에 쓴 샘플 저장본을 `rule_search.load_samples`로 읽어 쪽마다 차이와 규칙 적용 여부를 계산한다."""

import json
import re
from pathlib import Path

from parser_router.questions import QUESTIONS, Question
from parser_router.rule_search import SampleData, load_samples, page_difference
from parser_router.rules import Rule, pick_parser
from parser_router.server.store import JobView
from parser_router.server.uploads import StoredFile

# 저장 파일 이름은 `f<파일 순번>-<해시 8자>-p<쪽>`이다(uploads.py가 PDF를 f0.pdf처럼 저장하기 때문).
PAGE_ID = re.compile(r"^f(\d+)-[0-9a-f]{8}-p(\d+)$")


def _questions(view: JobView) -> list[Question]:
    added = (view.result or {}).get("added_questions", [])
    return [*QUESTIONS, *(Question(q["id"], q["instructions"], q["true"], q["false"]) for q in added)]


def _rules(view: JobView) -> list[Rule]:
    return [Rule(r["question"], r["threshold"], r["parser"]) for r in (view.result or {}).get("rules", [])]


def _boxes(store_dir: Path, page_id: str, parser: str) -> list[dict]:
    record = json.loads((store_dir / f"{page_id}.json").read_text(encoding="utf-8"))
    return record.get("parses", {}).get(parser, {}).get("boxes", [])  # 이 기능 전에 저장한 쪽에는 키가 없다


def _summary(view: JobView, sample: SampleData, files: list[StoredFile], rules: list[Rule]) -> dict | None:
    match = PAGE_ID.match(sample.id)
    if not match or int(match[1]) >= len(files):
        return None
    spec = view.spec
    difference = page_difference(sample.expensive_text, sample.cheap_text)
    sent = bool(rules) and pick_parser(sample.probabilities, rules, spec.cheap) == spec.expensive
    return {
        "page_id": sample.id,
        "file": files[int(match[1])].name,
        "page": int(match[2]),
        "difference": round(difference, 6),
        "probabilities": sample.probabilities,
        "sent": sent,
        "missed": difference > spec.tolerance and not sent,
        "has_boxes": any(_boxes(view.store_dir, sample.id, name) for name in (spec.cheap, spec.expensive)),
    }


def _load(view: JobView) -> list[SampleData]:
    if not view.store_dir.is_dir():
        return []
    return load_samples(view.store_dir, view.spec.cheap, view.spec.expensive, _questions(view)).pages


def list_pages(view: JobView, files: list[StoredFile]) -> list[dict]:
    rules = _rules(view)
    pages = [item for sample in _load(view) if (item := _summary(view, sample, files, rules))]
    return sorted(pages, key=lambda item: (item["file"], item["page"]))


def page_detail(view: JobView, files: list[StoredFile], page_id: str) -> dict | None:
    spec = view.spec
    for sample in _load(view):
        if sample.id != page_id:
            continue
        summary = _summary(view, sample, files, _rules(view))
        if summary is None:
            return None
        return {
            "page_id": page_id,
            "difference": summary["difference"],
            "probabilities": sample.probabilities,
            "cheap": {"parser": spec.cheap, "markdown": sample.cheap_text, "boxes": _boxes(view.store_dir, page_id, spec.cheap)},
            "expensive": {"parser": spec.expensive, "markdown": sample.expensive_text, "boxes": _boxes(view.store_dir, page_id, spec.expensive)},
        }
    return None


def image_path(view: JobView, page_id: str) -> Path | None:
    """`page_id` 형식을 먼저 확인해 경로 조작을 막는다."""
    if not PAGE_ID.match(page_id):
        return None
    for suffix in (".png", ".jpg"):
        path = view.store_dir / f"{page_id}{suffix}"
        if path.is_file():
            return path
    return None

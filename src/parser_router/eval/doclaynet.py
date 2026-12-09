"""DocLayNet v1.2 test를 parse-bench layout 정답 형식으로 바꾼다.

원본: Hugging Face `docling-project/DocLayNet-v1.2`의 test parquet. 한 행이 한 쪽이며
원본 PDF(`pdf`), 영역 상자(`bboxes`, 1025px COCO 좌표 [x, y, w, h]), 클래스(`category_id`),
영역별 PDF 글자 조각(`pdf_cells`), 메타데이터(`page_hash` 등)를 담는다.

좌표: COCO 좌표를 coco_width·coco_height로 나눠 0~1로 만든다. 이 0~1 좌표는 DocLayNet이 기록한
페이지 크기(original_width·original_height) 기준이고, 채점기는 화면에 보이는 페이지(pdfium `get_size()`,
CropBox·회전 반영) 기준으로 해석한다. `prepare`는 쪽마다 두 크기가 같은지 검사해 어긋난 쪽을 manifest에 남긴다.

정답 규칙은 ParseBench-2가 DocLayNet 47쪽에 쓴 표기(`basic` 온톨로지)를 따른다.
영역 글자는 글자 조각을 공백으로 이어 붙인 것이고, 단어·줄 규칙은 만들지 않는다.
"""

import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from parser_router.errors import RouterError
from parser_router.eval.datasets import DOCLAYNET_REVISION

REPO_ID = "docling-project/DocLayNet-v1.2"
PREFIX = "doclaynet__"
COLUMNS = ["metadata", "bboxes", "category_id", "pdf_cells", "pdf"]
CLASSES: dict[int, tuple[str, dict[str, str]]] = {
    1: ("Text", {"text_role": "caption"}),
    2: ("Text", {"text_role": "footnote"}),
    3: ("Text", {"text_role": "formula"}),
    4: ("Text", {"text_role": "list-item"}),
    5: ("Page-footer", {}),
    6: ("Page-header", {}),
    7: ("Picture", {"grade": "box"}),
    8: ("Section", {"title_level": "section-header"}),
    9: ("Table", {}),
    10: ("Text", {}),
    11: ("Section", {"title_level": "document"}),
}
SOURCE_LABELS = {
    1: "Caption", 2: "Footnote", 3: "Formula", 4: "List-item", 5: "Page-footer", 6: "Page-header",
    7: "Picture", 8: "Section-header", 9: "Table", 10: "Text", 11: "Title",
}


def doc_name(page_hash: str) -> str:
    return f"{PREFIX}{page_hash}"


def region_text(cells: list[dict[str, Any]] | None) -> str:
    return " ".join(str(cell.get("text") or "").strip() for cell in cells or [] if str(cell.get("text") or "").strip())


def row_to_test_case(row: dict[str, Any]) -> dict[str, Any]:
    """parquet 한 행을 parse-bench `test.json` 내용으로 바꾼다."""
    meta = row["metadata"]
    width, height = float(meta["coco_width"]), float(meta["coco_height"])
    if not len(row["bboxes"]) == len(row["category_id"]) == len(row["pdf_cells"]):
        raise RouterError(f"상자·클래스·글자 조각 개수가 다릅니다: {meta['page_hash']}")
    rules = []
    for index, (box, category, cells) in enumerate(zip(row["bboxes"], row["category_id"], row["pdf_cells"], strict=True)):
        if category not in CLASSES:
            raise RouterError(f"모르는 DocLayNet 클래스 {category}: {meta['page_hash']}")
        canonical, attributes = CLASSES[category]
        text = "" if canonical == "Picture" else region_text(cells)
        x, y, w, h = box
        rules.append({
            "type": "layout",
            "page": 1,
            "bbox": [x / width, y / height, w / width, h / height],
            "canonical_class": canonical,
            "attributes": dict(attributes),
            "content": {"type": "text", "text": text} if text else None,
            "ro_index": index,
            "id": hashlib.sha256(f"{meta['page_hash']}-{index}".encode()).hexdigest()[:16],
            "source_label": SOURCE_LABELS[category],
        })
    return {
        "metadata": {key: meta.get(key) for key in ("doc_category", "original_filename", "page_hash", "page_no", "collection", "original_width", "original_height")},
        "ontology": "basic",
        "page_index": 0,
        "source_dataset": f"{REPO_ID}@{DOCLAYNET_REVISION}",
        "tags": [meta["doc_category"]] if meta.get("doc_category") else [],
        "test_rules": rules,
    }


def has_text(test_case: dict[str, Any]) -> bool:
    """채점기는 글자 정답이 하나도 없는 쪽에 점수를 내지 않는다."""
    return any(rule.get("content") for rule in test_case["test_rules"])


FRAME_TOLERANCE = 0.01


def pdf_page_size(pdf: bytes) -> tuple[float, float]:
    """화면에 보이는 첫 쪽 크기(포인트). CropBox와 /Rotate를 반영한다(채점기와 같은 pdfium)."""
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(pdf)
    try:
        if len(document) != 1:
            raise RouterError(f"한 쪽짜리 PDF가 아닙니다({len(document)}쪽).")
        width, height = document[0].get_size()
        return float(width), float(height)
    finally:
        document.close()


def frame_mismatch(pdf: bytes, meta: dict[str, Any], page_size=pdf_page_size, tolerance: float = FRAME_TOLERANCE) -> dict[str, Any] | None:
    """정답 좌표계(기록된 페이지 크기)와 채점 좌표계(화면 페이지 크기)가 어긋나면 그 내용을, 맞으면 None."""
    width, height = page_size(pdf)
    expected_width, expected_height = float(meta["original_width"]), float(meta["original_height"])
    if abs(width - expected_width) <= tolerance * expected_width and abs(height - expected_height) <= tolerance * expected_height:
        return None
    return {"doc": doc_name(meta["page_hash"]), "pdf_size": [round(width, 2), round(height, 2)], "original_size": [expected_width, expected_height]}


def download(raw_dir: Path) -> Path:
    from huggingface_hub import snapshot_download

    raw_dir.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        REPO_ID,
        repo_type="dataset",
        revision=DOCLAYNET_REVISION,
        allow_patterns=["data/test-*", "README.md"],
        local_dir=str(raw_dir),
    )
    return raw_dir


def iter_rows(raw_dir: Path):
    import pyarrow.parquet as pq

    files = sorted((raw_dir / "data").glob("test-*.parquet"))
    if not files:
        raise RouterError(f"DocLayNet test parquet가 없습니다: {raw_dir / 'data'} (prepare --download로 받습니다)")
    for path in files:
        parquet = pq.ParquetFile(path)
        for group in range(parquet.num_row_groups):
            yield from parquet.read_row_group(group, columns=COLUMNS).to_pylist()


def prepare(raw_dir: Path, data_dir: Path, exclude_docs: set[str], rows=None, page_size=pdf_page_size) -> dict[str, Any]:
    """정답과 PDF를 `data_dir`에 쓰고, 그 위 폴더에 `manifest.json`을 남긴다.

    좌표계가 어긋난 쪽은 빼지 않고 `frame_mismatch_pages`에 적는다(뺄지는 사용자가 정한다).
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    counts: Counter[str] = Counter()
    categories: Counter[str] = Counter()
    no_text: list[str] = []
    excluded: list[str] = []
    mismatched: list[dict[str, Any]] = []
    for row in rows if rows is not None else iter_rows(raw_dir):
        counts["rows"] += 1
        name = doc_name(row["metadata"]["page_hash"])
        if name in exclude_docs:
            excluded.append(name)
            continue
        test_case = row_to_test_case(row)
        (data_dir / f"{name}.pdf").write_bytes(row["pdf"])
        (data_dir / f"{name}.test.json").write_text(json.dumps(test_case, ensure_ascii=False), encoding="utf-8")
        counts["written"] += 1
        categories[row["metadata"].get("doc_category") or "unknown"] += 1
        if not has_text(test_case):
            no_text.append(name)
        mismatch = frame_mismatch(row["pdf"], row["metadata"], page_size)
        if mismatch:
            mismatched.append(mismatch)
    manifest = {
        "dataset_id": "doclaynet-test",
        "source": {"name": REPO_ID, "revision": DOCLAYNET_REVISION, "split": "test"},
        "prepared_at": datetime.now().astimezone().isoformat(),
        "rows": counts["rows"],
        "written": counts["written"],
        "excluded_parsebench_overlap": sorted(excluded),
        "no_text_pages": sorted(no_text),
        "frame_mismatch_pages": sorted(mismatched, key=lambda item: item["doc"]),
        "frame_check": f"pdfium 화면 페이지 크기(CropBox·회전 반영)와 original_width·original_height의 차이가 {FRAME_TOLERANCE:.0%} 넘으면 어긋남",
        "doc_categories": dict(sorted(categories.items())),
        "conversion": "bbox = COCO 좌표 / coco_width·coco_height, content = pdf_cells 글자를 공백으로 이음, Picture는 grade: box, 단어·줄 규칙 없음",
    }
    (data_dir.parent / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest

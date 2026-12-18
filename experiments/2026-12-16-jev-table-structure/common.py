"""두 스크립트가 함께 쓰는 쪽 선택과 저장 위치. data/cache는 읽기만 한다."""

import json
import random
from pathlib import Path

import rules

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CACHE = REPO / "data" / "cache"
# holdout은 건드리지 않고 dev 목록에서만 고른다.
SAMPLES = REPO / "samples" / "parsebench-layout-dev.txt"
PDF_DIR = REPO.parent / "parser-assess" / "data" / "parsebench-2" / "data_parsebench-2" / "layout"
MODELS = ("r-1-mini", "r-1")
JEV_DIR = HERE / "results" / "jev"


def markdown_by_doc(model: str) -> dict[str, str]:
    """저장된 `model` 파싱 결과의 {문서 이름: 마크다운}."""
    found = {}
    for record_path in (CACHE / model).glob("*-p1.json"):
        if record_path.name.endswith((".raw.json", ".job.json")):
            continue
        record = json.loads(record_path.read_text(encoding="utf-8"))
        md_path = record_path.with_suffix(".md")
        if md_path.is_file():
            found[record["doc"]] = md_path.read_text(encoding="utf-8")
    return found


def read_list(name: str) -> list[str]:
    """samples/parsebench-layout-<name>.txt의 쪽 이름 목록(name: dev, holdout, 514)."""
    path = REPO / "samples" / f"parsebench-layout-{name}.txt"
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_scores(model: str) -> dict[str, float]:
    """저장된 layout_grounding_pass_rate. 514쪽 전체."""
    path = CACHE / "scores" / "parsebench-layout-514" / f"{model}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def select_docs(count: int, seed: int = 0) -> list[str]:
    """dev 목록 중 두 모델 결과가 다 있는 쪽에서, 표가 있는 쪽과 없는 쪽을 반반 고른다(고정 seed)."""
    listed = [line.strip() for line in SAMPLES.read_text(encoding="utf-8").splitlines() if line.strip()]
    mini, r1 = markdown_by_doc("r-1-mini"), markdown_by_doc("r-1")
    usable = sorted(doc for doc in listed if doc in mini and doc in r1)
    random.Random(seed).shuffle(usable)
    with_table = [doc for doc in usable if rules.has_table(mini[doc]) or rules.has_table(r1[doc])]
    without = [doc for doc in usable if doc not in with_table]
    half = count - count // 2
    return sorted(with_table[:half] + without[: count - half])

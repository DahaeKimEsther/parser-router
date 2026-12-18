"""표 부문 쪽 실험의 공통 경로와 읽기 함수. data/는 읽기만 한다."""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DATA = REPO / "data" / "datasets" / "parsebench-2-tables"
MODELS = ("reducto_r1_mini", "reducto_r1")
PRICE = {
    "reducto_r1_mini": 0.001,
    "reducto_r1": 0.01,
}  # 쪽당 달러(공개 결과의 cost_usd와 같다)
# 표 차원 안의 부문별 가중치(ParseBench-2 README). 부문 평균을 이 비율로 섞은 값이 차원 점수다.
WEIGHTS = {
    "tables": 1 / 2,
    "complex_table_headers": 1 / 8,
    "financial_tables": 1 / 8,
    "insurance_filing_tables": 1 / 8,
    "dense_tables": 1 / 8,
}
SCORES = HERE / "results" / "scores_public.json"


def subset_of(page: str) -> str:
    return page.split("/", 1)[0]


def doc_of(page: str) -> str:
    """같은 문서의 쪽이 한 덩어리가 되도록 쪽 번호를 뗀 이름. 부문을 앞에 붙여 부문끼리 섞지 않는다."""
    subset, name = page.split("/", 1)
    return f"{subset}/{re.sub(r'[_-]?(?:page|p)\d+$', '', name)}"


def read_gt() -> dict[str, str]:
    """{쪽 id: 정답 markdown}"""
    found = {}
    for subset in WEIGHTS:
        for line in (
            (DATA / "gt" / f"{subset}.jsonl").read_text(encoding="utf-8").splitlines()
        ):
            row = json.loads(line)
            found[row["id"]] = row["expected_markdown"]
    return found


def read_outputs(model: str) -> dict[str, str]:
    """{쪽 id: 그 모델이 낸 markdown}"""
    found = {}
    for subset in WEIGHTS:
        for line in (
            (DATA / "results" / model / f"{subset}.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ):
            row = json.loads(line)
            found[row["output"]["example_id"]] = row["output"]["markdown"] or ""
    return found


def read_scores() -> dict[str, dict[str, float]]:
    return json.loads(SCORES.read_text(encoding="utf-8"))


def read_list(name: str) -> list[str]:
    return [
        p
        for p in (HERE / "samples" / f"{name}.txt")
        .read_text(encoding="utf-8")
        .split("\n")
        if p
    ]


def dimension(score: dict[str, float], pages: list[str]) -> float:
    """쪽 점수 → 표 차원 점수. 주어진 쪽만으로 부문 평균을 내고 가중 평균한다(없는 부문은 빼고 가중치를 다시 맞춘다)."""
    total = weight = 0.0
    for subset, w in WEIGHTS.items():
        mine = [score[p] for p in pages if subset_of(p) == subset]
        if mine:
            total += w * sum(mine) / len(mine)
            weight += w
    return total / weight

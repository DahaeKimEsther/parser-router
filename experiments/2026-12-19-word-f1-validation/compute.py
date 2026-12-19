"""쪽마다 word_f1과 parse-bench text_next(기준 = r-1 글, 대상 = mini 글)를 재서 results/pages.json에 쓴다. 무료, 로컬 계산만.

parse-bench가 설치된 파이썬으로 돌려야 한다(이 프로젝트 환경에는 없다):
  $(uv tool dir)/parse-bench/bin/python -I experiments/2026-12-19-word-f1-validation/compute.py
"""

import hashlib
import json
import sys
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from frozen import word_f1
from parse_bench.evaluation.metrics.parse.text_next import score_text_next

REPO = HERE.parents[1]
LAYOUT_PDFS = REPO.parent / "parser-assess/data/parsebench-2/data_parsebench-2/layout"
LAYOUT_CACHE = REPO / "data/cache"
LAYOUT_SAMPLES = REPO / "samples/parsebench-layout-514.txt"
TABLES = REPO / "data/datasets/parsebench-2-tables"
TABLE_SCORES = REPO / "experiments/2026-12-16-table-score/results/scores_public.json"
SUBSETS = ("tables", "complex_table_headers", "financial_tables", "insurance_filing_tables", "dense_tables")


def layout_rows():
    mini_scores = json.loads((LAYOUT_CACHE / "scores/parsebench-layout-514/r-1-mini.json").read_text(encoding="utf-8"))
    r1_scores = json.loads((LAYOUT_CACHE / "scores/parsebench-layout-514/r-1.json").read_text(encoding="utf-8"))
    for doc in [line for line in LAYOUT_SAMPLES.read_text(encoding="utf-8").splitlines() if line.strip()]:
        digest = hashlib.sha256((LAYOUT_PDFS / f"{doc}.pdf").read_bytes()).hexdigest()[:16]
        texts = [(LAYOUT_CACHE / model / f"{digest}-p1.md") for model in ("r-1", "r-1-mini")]
        if doc in mini_scores and doc in r1_scores and all(path.is_file() for path in texts):
            yield "layout-514", doc, texts[0].read_text(encoding="utf-8"), texts[1].read_text(encoding="utf-8"), mini_scores[doc], r1_scores[doc]


def table_rows():
    scores = json.loads(TABLE_SCORES.read_text(encoding="utf-8"))
    outputs = {}
    for model in ("reducto_r1_mini", "reducto_r1"):
        found = {}
        for subset in SUBSETS:
            for line in (TABLES / "results" / model / f"{subset}.jsonl").read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                found[row["output"]["example_id"]] = row["output"]["markdown"] or ""
        outputs[model] = found
    for page in sorted(scores["reducto_r1"]):
        if page in scores["reducto_r1_mini"] and page in outputs["reducto_r1"] and page in outputs["reducto_r1_mini"]:
            yield "tables-1753", page, outputs["reducto_r1"][page], outputs["reducto_r1_mini"][page], scores["reducto_r1_mini"][page], scores["reducto_r1"][page]


def work(row):
    dataset, page, reference, candidate, mini_score, r1_score = row
    return {
        "dataset": dataset, "id": page, "mini_score": mini_score, "r1_score": r1_score,
        "word_f1": word_f1(reference, candidate), "text_next": score_text_next(reference, candidate).score,
        "ref_chars": len(reference), "mini_chars": len(candidate),
    }


if __name__ == "__main__":
    rows = [*layout_rows(), *table_rows()]
    with Pool(8) as pool:
        results = pool.map(work, rows, chunksize=8)
    (HERE / "results" / "pages.json").write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    for dataset in sorted({r["dataset"] for r in results}):
        print(dataset, sum(r["dataset"] == dataset for r in results), "쪽")

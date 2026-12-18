"""공개 mini·r-1 결과(표 부문 1,753쪽)를 table_next로 채점한다. 무료, 내려받은 파일만 쓴다.

parse-bench가 설치된 파이썬으로 돌려야 한다(이 프로젝트 환경에는 없다):
  $(uv tool dir)/parse-bench/bin/python -I experiments/2026-12-16-table-score/score_public.py

주의: 정답 jsonl에는 test.json의 flag(max_top_title_rows 등)가 거의 없어 기본값으로 채점한다. 그래서 공식 점수와 조금 다르다.
"""

import sys
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import json

import common
from parse_bench.evaluation.metrics.parse.table_next import score_table_next


def work(pair: tuple[str, str]) -> float:
    return score_table_next(pair[0], pair[1]).score


if __name__ == "__main__":
    gt = common.read_gt()
    scores = {}
    for model in common.MODELS:
        out = common.read_outputs(model)
        pages = sorted(gt)
        with Pool(8) as pool:
            values = pool.map(work, [(gt[p], out[p]) for p in pages], chunksize=4)
        scores[model] = dict(zip(pages, values))
    common.SCORES.write_text(json.dumps(scores), encoding="utf-8")
    for model, score in scores.items():
        print(
            model,
            len(score),
            "쪽, 표 차원",
            round(common.dimension(score, list(score)), 4),
        )

"""표 부문 1,753쪽을 문서 단위로 반씩 나눠 dev·holdout 목록을 만든다(scripts/split_parsebench.py와 같은 방식).

같은 문서의 쪽이 양쪽에 섞이지 않게 문서 단위로 나누고, 부문과 양성(r-1이 mini보다 0.01 이상 높은 쪽) 수가 비슷한 문서끼리
묶어 번갈아 배정한다. 시드 고정. 사용: uv run python experiments/2026-12-16-table-score/split_tables.py
"""

import random
from collections import defaultdict

import common

SEED = 20261216
THRESHOLD = 0.01

if __name__ == "__main__":
    score = common.read_scores()
    pages = sorted(score["reducto_r1"])
    positive = {
        p: score["reducto_r1"][p] - score["reducto_r1_mini"][p] >= THRESHOLD
        for p in pages
    }
    docs = defaultdict(list)
    for p in pages:
        docs[common.doc_of(p)].append(p)
    strata = defaultdict(list)
    for doc, members in docs.items():
        strata[
            (
                common.subset_of(members[0]),
                sum(positive[p] for p in members),
                len(members),
            )
        ].append(doc)
    rng = random.Random(SEED)
    halves: tuple[list[str], list[str]] = ([], [])
    turn = 0
    for key in sorted(strata):
        group = sorted(strata[key])
        rng.shuffle(group)
        for doc in group:
            halves[turn % 2].extend(docs[doc])
            turn += 1
    for name, members in zip(("dev", "holdout"), halves):
        ordered = sorted(members)
        (common.HERE / "samples" / f"{name}.txt").write_text(
            "\n".join(ordered) + "\n", encoding="utf-8"
        )
        by_subset = {
            s: sum(common.subset_of(p) == s for p in ordered) for s in common.WEIGHTS
        }
        print(
            f"{name}: {len(ordered)}쪽, 문서 {len({common.doc_of(p) for p in ordered})}개, 양성 {sum(positive[p] for p in ordered)}쪽",
            by_subset,
        )

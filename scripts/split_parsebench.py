"""ParseBench-2 layout 514쪽을 문서 단위로 반씩 나눠 개발용·확인용 목록을 만든다.

같은 문서의 쪽이 양쪽에 섞이지 않게 문서 단위로 나누고, 양성(r-1이 mini보다 0.01 이상 높은 쪽)
비율이 두 절반에서 비슷해지도록 문서를 양성 수로 층을 나눠 번갈아 배정한다. 시드를 고정해 항상 같은 결과가 나온다.

사용: uv run python scripts/split_parsebench.py
"""

import json
import random
import re
from collections import defaultdict
from pathlib import Path

SEED = 20261216
THRESHOLD = 0.01
ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples" / "parsebench-layout-514.txt"
SCORES = ROOT / "data" / "cache" / "scores" / "parsebench-layout-514"


def main() -> None:
    pages = [line.strip() for line in SAMPLES.read_text(encoding="utf-8").splitlines() if line.strip()]
    mini = json.loads((SCORES / "r-1-mini.json").read_text(encoding="utf-8"))
    big = json.loads((SCORES / "r-1.json").read_text(encoding="utf-8"))
    positive = {page: big[page] - mini[page] >= THRESHOLD for page in pages}

    docs: dict[str, list[str]] = defaultdict(list)
    for page in pages:
        docs[re.sub(r"_p\d+$", "", page)].append(page)

    # 문서를 (양성 수, 쪽수)가 같은 것끼리 묶고, 묶음 안에서 섞은 뒤 번갈아 배정한다.
    rng = random.Random(SEED)
    strata: dict[tuple[int, int], list[str]] = defaultdict(list)
    for doc, members in docs.items():
        strata[(sum(positive[p] for p in members), len(members))].append(doc)
    halves: tuple[list[str], list[str]] = ([], [])
    turn = 0
    for key in sorted(strata):
        group = sorted(strata[key])
        rng.shuffle(group)
        for doc in group:
            halves[turn % 2].extend(docs[doc])
            turn += 1

    for name, members in zip(("dev", "holdout"), halves):
        ordered = [page for page in pages if page in set(members)]
        (SAMPLES.parent / f"parsebench-layout-{name}.txt").write_text("\n".join(ordered) + "\n", encoding="utf-8")
        count = sum(positive[p] for p in ordered)
        print(f"{name}: {len(ordered)}쪽, 문서 {len({re.sub(r'_p\d+$', '', p) for p in ordered})}개, 양성 {count}쪽")


if __name__ == "__main__":
    main()

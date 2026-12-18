"""mini 출력에서 뽑은 무료 신호가 'r-1이 더 나은 쪽'을 얼마나 가리는지 dev에서 본다.

신호마다 AUC(양성 = r-1이 mini보다 0.01 이상 높은 쪽)와, 비용 한도 쪽 수(60%)만큼 신호 상위를 r-1로 보냈을 때의 점수를 낸다.
사용: uv run python experiments/2026-12-16-table-score/signals.py [dev|holdout|all]
"""

import random
import re
import sys

import common

MINI, BIG = "reducto_r1_mini", "reducto_r1"
SPAN = re.compile(
    r"""<t[dh]\b[^>]*\b(?:row|col)span\s*=\s*["']?\s*(?:[2-9]|[1-9]\d)""", re.IGNORECASE
)
ROWSPAN = re.compile(
    r"""<t[dh]\b[^>]*\browspan\s*=\s*["']?\s*(?:[2-9]|[1-9]\d)""", re.IGNORECASE
)
CELL = re.compile(r"<t[dh]\b", re.IGNORECASE)
EMPTY = re.compile(r"<t[dh]\b[^>]*>\s*</t[dh]>", re.IGNORECASE)
ROW = re.compile(r"<tr\b", re.IGNORECASE)
TH_ROW = re.compile(
    r"<tr\b[^>]*>\s*(?:<th\b.*?</th>\s*)+</tr>", re.IGNORECASE | re.DOTALL
)


def features(md: str) -> dict[str, float]:
    cells = len(CELL.findall(md))
    return {
        "병합 칸 수": len(SPAN.findall(md)),
        "병합 칸 비율": len(SPAN.findall(md)) / cells if cells else 0,
        "rowspan 수": len(ROWSPAN.findall(md)),
        "표 수": len(re.findall(r"<table\b", md, re.IGNORECASE)),
        "칸 수": cells,
        "행 수": len(ROW.findall(md)),
        "th만 있는 행 수": len(TH_ROW.findall(md)),
        "빈 칸 수": len(EMPTY.findall(md)),
        "빈 칸 비율": len(EMPTY.findall(md)) / cells if cells else 0,
        "글자 수": len(md),
    }


def auc(values: list[float], positive: list[bool]) -> float:
    """Mann-Whitney AUC. 같은 값은 절반으로 센다."""
    ranked = sorted(range(len(values)), key=lambda i: values[i])
    rank = [0.0] * len(values)
    i = 0
    while i < len(ranked):
        j = i
        while j + 1 < len(ranked) and values[ranked[j + 1]] == values[ranked[i]]:
            j += 1
        for k in range(i, j + 1):
            rank[ranked[k]] = (i + j) / 2 + 1
        i = j + 1
    n_pos = sum(positive)
    n_neg = len(positive) - n_pos
    return (sum(r for r, p in zip(rank, positive) if p) - n_pos * (n_pos + 1) / 2) / (
        n_pos * n_neg
    )


def routed(score: dict, pages: list[str], sent: set[str]) -> float:
    return common.dimension(
        {p: score[BIG if p in sent else MINI][p] for p in pages}, pages
    )


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "dev"
    score = common.read_scores()
    pages = sorted(score[BIG]) if which == "all" else common.read_list(which)
    md = common.read_outputs(MINI)
    feats = {p: features(md[p]) for p in pages}
    positive = [score[BIG][p] - score[MINI][p] >= 0.01 for p in pages]
    big = routed(score, pages, set(pages))
    target, k = big * 0.995, int(len(pages) * 0.6)
    rng = random.Random(0)
    rand = sorted(routed(score, pages, set(rng.sample(pages, k))) for _ in range(1000))
    print(
        f"{which}: {len(pages)}쪽, 양성 {sum(positive)}, 통과 점수 {target:.4f}, 보낼 쪽 {k}, 무작위 평균 {sum(rand) / 1000:.4f} 상위5% {rand[950]:.4f}"
    )
    print(
        "| 신호 | AUC | 상위 60% 전송 점수 | 통과 | 무작위 상위5% 초과 |\n|---|---|---|---|---|"
    )
    for name in feats[pages[0]]:
        values = [feats[p][name] for p in pages]
        a = auc(values, positive)
        for sign, label in ((1, name), (-1, f"−{name}")):
            top = sorted(pages, key=lambda p: sign * feats[p][name], reverse=True)[:k]
            s = routed(score, pages, set(top))
            if sign == 1 or a < 0.5:
                print(
                    f"| {label} | {a if sign == 1 else 1 - a:.3f} | {s:.4f} | {'예' if s >= target else '아니오'} | {'예' if s > rand[950] else '아니오'} |"
                )

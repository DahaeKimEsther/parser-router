"""성공 기준을 표 점수로 다시 계산한다. 무료. 사용: uv run python experiments/2026-12-16-table-score/baseline.py

쪽 집합(전체·dev·holdout)마다 mini만·r-1만의 점수와 비용, 기준선(r-1의 0.5% 이내, 비용 70% 이하), 무작위로 같은 쪽 수를
보냈을 때의 기대 점수, 완벽한 탐지기(위쪽 한계), 지금 표 규칙(병합 칸)이 보내는 쪽을 보여 준다.
"""

import random

import common

from parser_router.decider import _MERGED_CELL

MINI, BIG = "reducto_r1_mini", "reducto_r1"
TOLERANCE = (
    0.005  # r-1만 쓴 점수의 상대 0.5%. layout 기준 0.8935 -> 0.889와 같은 계산이다
)
COST_LIMIT = 0.70
DRAWS = 1000


def routed(score: dict, pages: list[str], sent: set[str]) -> float:
    return common.dimension(
        {p: (score[BIG][p] if p in sent else score[MINI][p]) for p in pages}, pages
    )


def cost(pages: list[str], sent: set[str]) -> float:
    return len(pages) * common.PRICE[MINI] + len(sent) * common.PRICE[BIG]


def report(name: str, pages: list[str], score: dict, mini_md: dict) -> list[str]:
    mini, big = routed(score, pages, set()), routed(score, pages, set(pages))
    big_cost = len(pages) * common.PRICE[BIG]
    target, budget = big * (1 - TOLERANCE), big_cost * COST_LIMIT
    max_sent = int((budget - len(pages) * common.PRICE[MINI]) / (common.PRICE[BIG]))
    gap_order = sorted(
        pages, key=lambda p: score[BIG][p] - score[MINI][p], reverse=True
    )
    oracle_at_max = routed(score, pages, set(gap_order[:max_sent]))
    need = next(
        (
            k
            for k in range(len(pages) + 1)
            if routed(score, pages, set(gap_order[:k])) >= target
        ),
        None,
    )
    rule_sent = {p for p in pages if _MERGED_CELL.search(mini_md[p])}
    rng = random.Random(0)

    def random_scores(n: int) -> list[float]:
        return sorted(
            routed(score, pages, set(rng.sample(pages, n))) for _ in range(DRAWS)
        )

    at_max, at_rule = random_scores(max_sent), random_scores(len(rule_sent))
    rule_score = routed(score, pages, rule_sent)
    lines = [
        f"### {name} ({len(pages)}쪽)",
        "",
        "| 항목 | 값 |",
        "|---|---|",
        f"| mini만 | 점수 {mini:.4f}, 비용 ${len(pages) * common.PRICE[MINI]:.3f} |",
        f"| r-1만 | 점수 {big:.4f}, 비용 ${big_cost:.2f} |",
        f"| 격차(r-1 − mini) | {big - mini:+.4f} (허용 폭 {big * TOLERANCE:.4f}) |",
        f"| 통과 선: 점수 | {target:.4f} 이상 |",
        f"| 통과 선: 비용 | ${budget:.2f} 이하 → r-1로 다시 보내는 쪽 최대 {max_sent}쪽({max_sent / len(pages):.1%}) |",
        f"| 완벽한 탐지기, 최대 쪽 수만 보내면 | {oracle_at_max:.4f} |",
        f"| 완벽한 탐지기, 통과 선에 닿는 최소 쪽 수 | {need}쪽({need / len(pages):.1%}) |",
        f"| 무작위 {max_sent}쪽(비용 한도), {DRAWS}회 | 평균 {sum(at_max) / DRAWS:.4f}, 상위 5% {at_max[int(DRAWS * 0.95)]:.4f} |",
        f"| 표 규칙(mini 결과에 병합 칸)이 보낸 쪽 | {len(rule_sent)}쪽({len(rule_sent) / len(pages):.1%}), 점수 {rule_score:.4f}, 비용 ${cost(pages, rule_sent):.2f} |",
        f"| 같은 쪽 수를 무작위로 보내면 | 평균 {sum(at_rule) / DRAWS:.4f}, 상위 5% {at_rule[int(DRAWS * 0.95)]:.4f} |",
        "",
    ]
    return lines


if __name__ == "__main__":
    score = common.read_scores()
    gt_pages = sorted(score[BIG])
    mini_md = common.read_outputs(MINI)
    out = ["# 표 점수 기준선 (table_next, 기본 flag 채점)", ""]
    for name, pages in (
        ("전체", gt_pages),
        ("dev", common.read_list("dev")),
        ("holdout", common.read_list("holdout")),
    ):
        out += report(name, pages, score, mini_md)
    chars = sum(len(mini_md[p]) for p in common.read_list("dev"))
    out += [
        f"dev 쪽의 mini 결과 글자 수 합계: {chars:,}자, 쪽 평균 {chars // len(common.read_list('dev')):,}자",
        "",
    ]
    text = "\n".join(out)
    (common.HERE / "results" / "baseline.md").write_text(text, encoding="utf-8")
    print(text)

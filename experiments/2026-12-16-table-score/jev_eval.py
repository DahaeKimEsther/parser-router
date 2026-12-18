"""모은 Jev 확률이 'r-1이 더 나은 쪽'을 가리는지 본다. 무료. signals.py와 같은 기준(AUC, 비용 한도 60% 전송 점수, 무작위 상위 5%).

Jev 답이 있는 쪽만 대상이다. 사용: uv run python experiments/2026-12-16-table-score/jev_eval.py [text|image] [same]
  image: results/jev-image/(글+이미지)를 본다. text(기본): results/jev/(글만).
  same: 글만 저장본에서도 이미지 저장본이 있는 쪽만 본다(같은 쪽끼리 견주기).
"""

import json
import random
import sys

import common
import signals
from collect_jev import IMAGE_DIR, JEV_DIR
from signals import BIG, MINI, auc, routed


def rank(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    for r, i in enumerate(order):
        out[i] = r / (len(values) - 1)
    return out


if __name__ == "__main__":
    score = common.read_scores()
    answers = {}
    mode, same = (sys.argv[1] if len(sys.argv) > 1 else "text"), "same" in sys.argv
    only = {p.name for p in IMAGE_DIR.glob("*.json")} if same else None
    print(f"모드: {mode}{' (이미지 저장본이 있는 쪽만)' if same else ''}")
    for path in (IMAGE_DIR if mode == "image" else JEV_DIR).glob("*.json"):
        if only is not None and path.name not in only:
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        answers[record["page"]] = {
            q: a["probability"] for q, a in record["answers"].items()
        }
    pages = sorted(answers)
    md = common.read_outputs(MINI)
    positive = [score[BIG][p] - score[MINI][p] >= 0.01 for p in pages]
    big = routed(score, pages, set(pages))
    target, k = big * 0.995, int(len(pages) * 0.6)
    rng = random.Random(0)
    rand = sorted(routed(score, pages, set(rng.sample(pages, k))) for _ in range(1000))
    print(
        f"Jev 답이 있는 {len(pages)}쪽, 양성 {sum(positive)}, 통과 점수 {target:.4f}, 보낼 쪽 {k}, 무작위 평균 {sum(rand) / 1000:.4f} 상위5% {rand[950]:.4f}"
    )
    print(f"mini만 {routed(score, pages, set()):.4f}, r-1만 {big:.4f}")
    columns = {q: [answers[p][q] for p in pages] for q in answers[pages[0]]}
    for name in ("병합 칸 수", "칸 수"):
        columns[f"규칙: {name}"] = [signals.features(md[p])[name] for p in pages]
    print(
        "| 신호 | AUC | 상위 60% 전송 점수 | 통과 | 무작위 상위5% 초과 |\n|---|---|---|---|---|"
    )
    results = {}
    for name, values in columns.items():
        a = auc(values, positive)
        top = sorted(range(len(pages)), key=lambda i: values[i], reverse=True)[:k]
        s = routed(score, pages, {pages[i] for i in top})
        results[name] = (a, values)
        print(
            f"| {name} | {a:.3f} | {s:.4f} | {'예' if s >= target else '아니오'} | {'예' if s > rand[950] else '아니오'} |"
        )
    best = sorted(results, key=lambda n: results[n][0], reverse=True)[:3]
    mean_rank = [
        sum(r[i] for r in (rank(results[n][1]) for n in best)) / 3
        for i in range(len(pages))
    ]
    top = sorted(range(len(pages)), key=lambda i: mean_rank[i], reverse=True)[:k]
    s = routed(score, pages, {pages[i] for i in top})
    print(
        f"| 결합(AUC 상위 3개 {', '.join(best)}의 순위 평균, dev에서 고른 것이라 낙관적) | {auc(mean_rank, positive):.3f} | {s:.4f} | {'예' if s >= target else '아니오'} | {'예' if s > rand[950] else '아니오'} |"
    )

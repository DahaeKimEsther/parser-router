"""results/pages.json으로 상관과 가려내는 정도를 계산해 results/summary.json, summary.md에 쓴다. 표준 라이브러리만 쓴다.

쪽 차이 a = 1 − word_f1(기준 r-1 글, 대상 mini 글). b = 정답 점수 차이(r-1 점수 − mini 점수).
"나쁜 쪽" = b가 0.05 이상(mini가 실제로 더 나쁜 쪽).
"""

import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
BAD_GAP = 0.05
TOP_SHARE = 0.20


def ranks(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            result[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return result


def pearson(x, y):
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx, syy = sum((a - mx) ** 2 for a in x), sum((b - my) ** 2 for b in y)
    return sxy / math.sqrt(sxx * syy) if sxx and syy else float("nan")


def spearman(x, y):
    return pearson(ranks(x), ranks(y))


def auc(scores, labels):
    """라벨이 참인 쪽의 점수가 거짓인 쪽보다 클 확률(동점은 절반)."""
    r = ranks(scores)
    positives = [i for i, label in enumerate(labels) if label]
    n_pos, n_neg = len(positives), len(labels) - len(positives)
    if not n_pos or not n_neg:
        return float("nan")
    return (sum(r[i] for i in positives) - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)


def top_share(scores, labels, share=TOP_SHARE):
    """점수 상위 share(동점은 점수가 큰 것부터, 같으면 앞 쪽부터)에 든 쪽 중 나쁜 쪽의 비율(정밀도)과 나쁜 쪽 중 걸린 비율(재현율)."""
    count = max(1, round(len(scores) * share))
    top = sorted(range(len(scores)), key=lambda i: -scores[i])[:count]
    hit = sum(labels[i] for i in top)
    return {"top_n": count, "precision": hit / count, "recall": hit / sum(labels) if sum(labels) else float("nan")}


def summarize(rows):
    gap = [r["r1_score"] - r["mini_score"] for r in rows]
    bad = [g >= BAD_GAP for g in gap]
    out = {"pages": len(rows), "bad_pages": sum(bad), "bad_rate": sum(bad) / len(rows),
           "zero_difference_pages_word_f1": sum(r["word_f1"] == 1.0 for r in rows)}
    measures = {"word_f1": [1 - r["word_f1"] for r in rows], "text_next": [1 - r["text_next"] for r in rows]}
    for name, difference in measures.items():
        out[name] = {
            "pearson": pearson(difference, gap), "spearman": spearman(difference, gap),
            "auc_bad": auc(difference, bad), "top20": top_share(difference, bad),
        }
    out["word_f1_vs_text_next"] = {
        "pearson": pearson(measures["word_f1"], measures["text_next"]),
        "spearman": spearman(measures["word_f1"], measures["text_next"]),
    }
    return out


def main():
    rows = json.loads((HERE / "results" / "pages.json").read_text(encoding="utf-8"))
    summary = {}
    for dataset in sorted({r["dataset"] for r in rows}):
        summary[dataset] = summarize([r for r in rows if r["dataset"] == dataset])
    (HERE / "results" / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["| 데이터 | 쪽 | 나쁜 쪽(비율) | 쪽 차이 | 피어슨 | 스피어먼 | AUC | 상위 20% 정밀도 | 상위 20% 재현율 |", "|---|---|---|---|---|---|---|---|---|"]
    for dataset, s in summary.items():
        for name in ("word_f1", "text_next"):
            m = s[name]
            lines.append(f"| {dataset} | {s['pages']} | {s['bad_pages']} ({s['bad_rate']:.1%}) | 1−{name} | {m['pearson']:.3f} | {m['spearman']:.3f} | {m['auc_bad']:.3f} | {m['top20']['precision']:.1%} | {m['top20']['recall']:.1%} |")
    lines += ["", "word_f1 대 text_next(쪽 차이끼리):"]
    for dataset, s in summary.items():
        lines.append(f"- {dataset}: 피어슨 {s['word_f1_vs_text_next']['pearson']:.3f}, 스피어먼 {s['word_f1_vs_text_next']['spearman']:.3f}")
    (HERE / "results" / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    for dataset, s in summary.items():
        print(dataset, "word_f1이 정확히 1.0(차이 0)인 쪽", s["zero_difference_pages_word_f1"])


main()

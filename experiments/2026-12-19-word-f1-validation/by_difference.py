"""낱말 차이(1 − word_f1) 구간별로 나쁜 쪽(정답 점수 차이 ≥ 0.05)이 얼마나 되는지 센다. results/by_difference.json에 쓴다."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BAD_GAP = 0.05
# (이름, 낮은 쪽 제외 경계, 높은 쪽 포함 경계). 첫 구간은 낱말이 정확히 같은 쪽이다.
BINS = (("0(낱말 같음)", None, 0.0), ("0~0.02", 0.0, 0.02), ("0.02~0.05", 0.02, 0.05), ("0.05~0.15", 0.05, 0.15), ("0.15~1.01", 0.15, 1.01))


def is_bad(row):
    return row["r1_score"] - row["mini_score"] >= BAD_GAP


def main():
    rows = json.loads((HERE / "results" / "pages.json").read_text(encoding="utf-8"))
    out = {}
    for dataset in sorted({r["dataset"] for r in rows}):
        pages = [r for r in rows if r["dataset"] == dataset]
        entry = {"구간": []}
        for name, low, high in BINS:
            chosen = [r for r in pages if (1 - r["word_f1"] == 0 if low is None else low < 1 - r["word_f1"] <= high)]
            bad = sum(map(is_bad, chosen))
            entry["구간"].append({"구간": name, "쪽": len(chosen), "나쁜 쪽": bad, "비율": round(bad / len(chosen), 3) if chosen else None})
        same = [r for r in pages if r["word_f1"] == 1.0]
        entry["낱말 같음"] = {"쪽": len(same), "나쁜 쪽": sum(map(is_bad, same))}
        entry["낱말 다름"] = {"쪽": len(pages) - len(same), "나쁜 쪽": sum(map(is_bad, pages)) - entry["낱말 같음"]["나쁜 쪽"]}
        out[dataset] = entry
    (HERE / "results" / "by_difference.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


main()

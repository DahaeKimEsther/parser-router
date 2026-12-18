"""저장된 점수와 저장된 Jev 답으로 판단 규칙을 시뮬레이션한다. 무료(Jev를 부르지 않는다).

판단 규칙: 고른 질문들 중 하나라도 확률이 기준(threshold) 이상이면 그 쪽을 r-1로 다시 보낸다(OR).
규칙 후보는 질문 1~3개의 모든 조합 x 기준 {0.3, 0.5, 0.7}이다. 쪽 수가 적으므로 후보가 많을수록 우연히 좋아 보일 위험이 커서,
규칙은 dev에서만 고르고 holdout에서는 --rule로 고정한 규칙 하나만 시험한다.

세 조건(쪽 목록 안에서 계산):
- 점수: r-1만 쓴 평균 점수의 99.5% 이상(0.5% 이내).
- 비용: mini 전부 + Jev 호출 + 다시 보낸 쪽의 r-1 파싱이 r-1만 쓴 비용(쪽 수 x $0.01)의 70% 이하.
- 무작위 대비: 같은 쪽 수를 무작위로 보냈을 때의 기대 점수보다 높아야 한다(참고로 순열 p값도 낸다).
"""

import argparse
import itertools
import json
import random
import statistics

import common
import rules
from questions import QUESTIONS

MINI_COST, R1_COST = 0.001, 0.01
SCORE_RATIO, COST_RATIO = 0.995, 0.70
THRESHOLDS = (0.3, 0.5, 0.7)
PERMUTATIONS = 5000


def load_answers(docs: list[str]) -> dict[str, dict[str, float]]:
    """{문서: {질문: 확률}}. 현재 질문 내용(digest)과 같은 답만 쓴다. 빠진 질문이 있는 쪽은 건너뛴다."""
    folder = common.JEV_DIR / "text-image" / "r-1-mini"
    answers, missing = {}, 0
    for doc in docs:
        path = folder / f"{doc}.json"
        saved = json.loads(path.read_text(encoding="utf-8"))["answers"] if path.is_file() else {}
        row = {q.id: saved[q.id]["probability"] for q in QUESTIONS if saved.get(q.id, {}).get("digest") == q.digest()}
        if len(row) == len(QUESTIONS):
            answers[doc] = row
        else:
            missing += 1
    if missing:
        print(f"주의: Jev 답이 없는 쪽 {missing}개는 뺀다.")
    # `<질문>@rule`: 같은 질문을 mini 마크다운에서 규칙으로 계산한 0/1. 탐색 후보에는 넣지 않고 --rule로 직접 고를 때만 쓴다.
    markdown = common.markdown_by_doc("r-1-mini")
    for doc, row in answers.items():
        for name, rule in rules.RULES.items():
            row[f"{name}@rule"] = float(rule(markdown[doc]))
    return answers


def jev_cost_per_page(docs: list[str]) -> float:
    """쪽당 Jev 비용. 저장본 비용의 중앙값(요청 한 번의 비용으로 본다)."""
    folder = common.JEV_DIR / "text-image" / "r-1-mini"
    costs = [json.loads((folder / f"{d}.json").read_text(encoding="utf-8"))["cost_usd"] for d in docs if (folder / f"{d}.json").is_file()]
    return statistics.median(costs) if costs else 0.0


def evaluate(sent: set[str], docs: list[str], mini: dict, big: dict, jev_per_page: float, rng: random.Random, permutations: int = 0) -> dict:
    n = len(docs)
    score = statistics.mean(big[d] if d in sent else mini[d] for d in docs)
    cost = n * (MINI_COST + jev_per_page) + len(sent) * R1_COST
    mini_mean, big_mean = statistics.mean(mini[d] for d in docs), statistics.mean(big[d] for d in docs)
    expected_random = mini_mean + len(sent) / n * (big_mean - mini_mean)
    beaten = 0
    for _ in range(permutations):
        pick = set(rng.sample(docs, len(sent)))
        if statistics.mean(big[d] if d in pick else mini[d] for d in docs) >= score:
            beaten += 1
    return {
        "sent": len(sent), "score": score, "cost": cost, "expected_random": expected_random, "perm_p": beaten / permutations if permutations else None,
        "ok_score": score >= SCORE_RATIO * big_mean, "ok_cost": cost <= COST_RATIO * n * R1_COST, "ok_random": score > expected_random,
        "mini_mean": mini_mean, "r1_mean": big_mean, "r1_cost": n * R1_COST,
    }


def candidates():
    ids = [q.id for q in QUESTIONS]
    for size in (1, 2, 3):
        for combo in itertools.combinations(ids, size):
            for threshold in THRESHOLDS:
                yield combo, threshold


def sent_pages(answers: dict, combo, threshold: float) -> set[str]:
    return {d for d, row in answers.items() if any(row[q] >= threshold for q in combo)}


def describe(rule: tuple[tuple[str, ...], float]) -> str:
    return " OR ".join(rule[0]) + f" >= {rule[1]}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set", choices=("dev", "holdout"), default="dev")
    parser.add_argument("--rule", help="고정한 규칙(예: 'designed_layout,many_icons>=0.5'). 없으면 dev 후보 전체를 탐색")
    parser.add_argument("--top", type=int, default=5)
    args = parser.parse_args()

    docs_all = common.read_list(args.set)
    answers = load_answers(docs_all)
    docs = list(answers)
    mini, big = common.read_scores("r-1-mini"), common.read_scores("r-1")
    jev_per_page = jev_cost_per_page(docs)
    rng = random.Random(0)
    print(f"{args.set} {len(docs)}쪽 | mini {statistics.mean(mini[d] for d in docs):.4f} r-1 {statistics.mean(big[d] for d in docs):.4f}"
          f" | 점수 기준 {SCORE_RATIO * statistics.mean(big[d] for d in docs):.4f} 비용 기준 ${COST_RATIO * len(docs) * R1_COST:.2f}"
          f" | Jev 쪽당 ${jev_per_page:.5f}")

    if args.rule:
        names, _, threshold = args.rule.partition(">=")
        rules_to_run = [(tuple(names.split(",")), float(threshold))]
    else:
        rules_to_run = list(candidates())
    results = []
    for rule in rules_to_run:
        sent = sent_pages(answers, *rule)
        results.append((rule, sent, evaluate(sent, docs, mini, big, jev_per_page, rng)))
    # 비용 조건을 넘지 않는 후보 중 (점수 - 무작위 기대)가 큰 순서
    results = [r for r in results if r[2]["ok_cost"] or args.rule]
    results.sort(key=lambda r: r[2]["score"] - r[2]["expected_random"], reverse=True)
    shown = results[: args.top]
    results = [(rule, sent, evaluate(sent, docs, mini, big, jev_per_page, rng, PERMUTATIONS)) for rule, sent, _ in shown] + results[args.top :]
    print(f"{'규칙':<62}{'보냄':>5}{'점수':>8}{'비용$':>7}{'무작위기대':>9}{'p':>7}  점수/비용/무작위")
    for rule, sent, r in results[: args.top]:
        flags = "".join("✅" if r[k] else "❌" for k in ("ok_score", "ok_cost", "ok_random"))
        print(f"{describe(rule):<62}{r['sent']:>5}{r['score']:>8.4f}{r['cost']:>7.2f}{r['expected_random']:>9.4f}{r['perm_p']:>7.3f}  {flags}")
    if not results:
        print("비용 조건을 넘지 않는 후보가 없다.")
    print(f"참고: mini만 {results[0][2]['mini_mean']:.4f}, r-1만 {results[0][2]['r1_mean']:.4f} (${results[0][2]['r1_cost']:.2f})" if results else "")


if __name__ == "__main__":
    main()

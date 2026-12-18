"""같은 질문을 규칙으로 계산하고, 저장된 Jev 답이 있으면 일치율을 낸다. 비용이 없다(Jev를 부르지 않는다).

Jev 확률은 0.5 이상이면 참으로 본다(src/parser_router/jev.py와 같은 값이며 측정으로 정한 값이 아니다).
결과: results/rules.json(쪽별 규칙 값), results/agreement.md(질문별 표).
"""

import argparse
import json

import common
import rules
from collect_jev import MODES, load_saved
from questions import QUESTIONS

RULE_QUESTIONS = [q for q in QUESTIONS if q.id in rules.RULES]

THRESHOLD = 0.5


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=20)
    args = parser.parse_args()

    docs = common.select_docs(args.pages)
    markdown = {model: common.markdown_by_doc(model) for model in common.MODELS}
    table = {
        model: {doc: {q.id: rules.RULES[q.id](markdown[model][doc]) for q in RULE_QUESTIONS} for doc in docs}
        for model in common.MODELS
    }
    out = common.HERE / "results"
    out.mkdir(exist_ok=True)
    (out / "rules.json").write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [f"# 규칙 값과 Jev 일치율 ({len(docs)}쪽)", ""]
    lines += ["## 규칙이 참인 쪽 수", "", "| 질문 | " + " | ".join(common.MODELS) + " |", "|---|" + "---|" * len(common.MODELS)]
    for q in RULE_QUESTIONS:
        counts = " | ".join(str(sum(table[m][d][q.id] for d in docs)) for m in common.MODELS)
        lines.append(f"| {q.id} | {counts} |")

    have_any = False
    lines += ["", "## Jev와 규칙의 일치", ""]
    lines += ["| 모드 | 모델 | 질문 | 비교한 쪽 | 일치 | 규칙만 참 | Jev만 참 | 일치율 |", "|---|---|---|---|---|---|---|---|"]
    for mode in MODES:
        for model in common.MODELS:
            for q in RULE_QUESTIONS:
                pairs = []
                for doc in docs:
                    answer = load_saved(mode, model, doc).get("answers", {}).get(q.id)
                    if answer and answer["digest"] == q.digest():
                        pairs.append((table[model][doc][q.id], answer["probability"] >= THRESHOLD))
                if not pairs:
                    continue
                have_any = True
                same = sum(rule == jev for rule, jev in pairs)
                rule_only = sum(rule and not jev for rule, jev in pairs)
                jev_only = sum(jev and not rule for rule, jev in pairs)
                lines.append(f"| {mode} | {model} | {q.id} | {len(pairs)} | {same} | {rule_only} | {jev_only} | {same / len(pairs):.0%} |")
    if not have_any:
        lines.append("(저장된 Jev 답이 없다. collect_jev.py를 `--run`으로 실행하면 채워진다.)")
    text = "\n".join(lines) + "\n"
    (out / "agreement.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"저장: {out / 'rules.json'}, {out / 'agreement.md'}")


if __name__ == "__main__":
    main()

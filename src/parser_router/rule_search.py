"""차이 재기와 규칙 찾기. 저장된 샘플(6단계)만 읽는 순수 계산이다(API를 부르지 않는다).

비싼 파서의 출력을 기준으로, 싼 파서의 출력이 쪽마다 얼마나 다른지 잰다. 허용 오차를 지키면서
비싼 파서로 보내는 쪽이 가장 적은 규칙(Jev 질문 1~3개의 OR, 기준값 하나)을 찾는다.
"""

import html
import itertools
import json
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from parse_bench.evaluation.metrics.parse.table_next import table_next_metrics

from parser_router.parsers import get_parser
from parser_router.questions import Question
from parser_router.rules import Rule

THRESHOLDS = (0.3, 0.5, 0.7)
MAX_QUESTIONS_PER_RULE = 3
SAMPLE_NOTE = "샘플에서 잰 값이라 다른 문서에서는 다를 수 있습니다."
_TAG = re.compile(r"<[^>]+>")
_LINK_TARGET = re.compile(r"\]\([^)]*\)")
_WORD = re.compile(r"[^\W_]+")


def _words(text: str) -> Counter:
    text = _LINK_TARGET.sub("]", _TAG.sub(" ", html.unescape(text)))
    return Counter(_WORD.findall(text.lower()))


def word_f1(reference: str, candidate: str) -> float:
    """두 글의 낱말 F1(0~1). 마크다운·HTML 표시를 걷어내고, 소문자 낱말·숫자 토큰의 다중집합으로 센다. 둘 다 비면 1.0.

    ParseBench `text_next`의 대용이다. `text_next`는 parse-bench 도구에만 있어 서버에서 가져다 쓸 수 없다.
    읽는 순서와 표 구조는 보지 않는다.

    검증(2026-12-19, `experiments/2026-12-19-word-f1-validation/`): 쪽 차이(1 − word_f1)가 정답 점수 차이(r-1 점수 − mini 점수)를
    따라가는 정도는 약하다. 표 1,753쪽에서 스피어먼 0.24, AUC 0.69(0.5가 우연)이고, `text_next`도 AUC 0.75로 약하다.
    낱말이 같은 쪽 1,063개 중 12.8%는 점수 차이가 0.05 이상이다. layout 514쪽은 영역 위치 점수라 이 검증에 맞지 않는다.
    한계: 차이 0은 낱말이 같다는 뜻이지 싼 파서로 충분하다는 뜻이 아니다.
    """
    expected, found = _words(reference), _words(candidate)
    if not expected and not found:
        return 1.0
    overlap = sum((expected & found).values())
    if overlap == 0:
        return 0.0
    precision, recall = overlap / sum(found.values()), overlap / sum(expected.values())
    return 2 * precision * recall / (precision + recall)


def table_score(reference: str, candidate: str) -> float | None:
    """ParseBench `table_next`(0~1, 표의 구조와 칸 글자). `reference`에 표가 없으면 None."""
    return next((m.value for m in table_next_metrics(reference, candidate) if m.metric_name == "table_next"), None)


def page_score(reference: str, candidate: str) -> float:
    """쪽 점수. 낱말 F1과 표 점수 중 낮은 값(차이가 큰 쪽)을 쓴다. 기준에 표가 없으면 낱말 F1만 쓴다.

    두 파서끼리의 `table_next` 차이가 정답 점수 차이를 따라가는지는 아직 재지 않았다.
    """
    words, table = word_f1(reference, candidate), table_score(reference, candidate)
    return words if table is None else min(words, table)


def page_difference(reference: str, candidate: str, score: Callable[[str, str], float] = page_score) -> float:
    """쪽 차이 = 1 − 점수(0~1). `reference`는 비싼 파서의 출력이다."""
    return 1 - score(reference, candidate)


def _union_area(rects: Sequence[tuple[float, float, float, float]]) -> float:
    """겹친 곳을 한 번만 센 사각형들(왼, 위, 오른, 아래)의 넓이."""
    area = 0.0
    for left, right in itertools.pairwise(sorted({x for rect in rects for x in (rect[0], rect[2])})):
        height, covered = 0.0, float("-inf")
        for top, bottom in sorted((rect[1], rect[3]) for rect in rects if rect[0] <= left and rect[2] >= right):
            height += max(0.0, bottom - max(top, covered))
            covered = max(covered, bottom)
        area += (right - left) * height
    return area


def box_difference(reference: Sequence[dict], candidate: Sequence[dict]) -> float:
    """두 파서의 영역 상자가 덮은 곳의 차이 = 1 − IoU(0~1). 상자는 저장본의 `boxes`(x, y, w, h)다.

    위치만 본다. 상자의 종류(label), 글, 순서, 나눈 개수는 보지 않는다. 둘 다 상자가 없으면 0.0.
    """
    first, second = (
        [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for b in boxes if b["w"] > 0 and b["h"] > 0]
        for boxes in (reference, candidate)
    )
    union = _union_area(first + second)
    if union == 0:
        return 0.0
    intersection = _union_area(first) + _union_area(second) - union
    return max(0.0, 1 - intersection / union)


@dataclass(frozen=True)
class SampleData:
    id: str
    cheap_text: str
    expensive_text: str
    probabilities: dict[str, float]  # 질문 id -> 예일 확률
    jev_cost: float  # 이 쪽에 지금까지 쓴 Jev 비용 합계(규칙을 찾으며 여러 번 부른 것 포함)
    jev_call_cost: float | None = None  # 요청 한 번의 비용. 이 값을 남기기 전 저장본은 None
    cheap_boxes: Sequence[dict] = ()
    expensive_boxes: Sequence[dict] = ()


def sample_difference(sample: SampleData, score: Callable[[str, str], float] = page_score) -> float:
    """판정에 쓰는 쪽 차이. 글·표 차이와 상자 차이 중 큰 값이다.

    한쪽이라도 상자가 없으면(상자를 남기기 전 저장본, 상자를 만들 수 없는 응답) 상자 차이는 뺀다.
    """
    difference = page_difference(sample.expensive_text, sample.cheap_text, score)
    if not sample.expensive_boxes or not sample.cheap_boxes:
        return difference
    return max(difference, box_difference(sample.expensive_boxes, sample.cheap_boxes))


@dataclass(frozen=True)
class LoadedSamples:
    pages: list[SampleData]
    skipped: int  # 글이나 Jev 답이 빠졌거나 질문 digest가 달라 건너뛴 쪽 수


def load_samples(store_dir: Path, cheap: str, expensive: str, questions: Sequence[Question]) -> LoadedSamples:
    """`sampling.collect_samples`가 저장한 폴더를 읽는다. 질문이 하나라도 빠졌거나 digest가 다른 쪽은 건너뛴다."""
    pages, skipped = [], 0
    for record_path in sorted(store_dir.glob("*.json")):
        if record_path.name.endswith(".job.json"):
            continue
        base = record_path.name.removesuffix(".json")
        texts = [store_dir / f"{base}.{name}.md" for name in (cheap, expensive)]
        record = json.loads(record_path.read_text(encoding="utf-8"))
        answers = (record.get("jev") or {}).get("answers", {})
        if not all(path.is_file() for path in texts) or any(answers.get(q.id, {}).get("digest") != q.digest() for q in questions):
            skipped += 1
            continue
        pages.append(SampleData(
            base,
            texts[0].read_text(encoding="utf-8"),
            texts[1].read_text(encoding="utf-8"),
            {q.id: answers[q.id]["probability"] for q in questions},
            record["jev"]["cost_usd"],
            record["jev"].get("call_usd"),
            *(record.get("parses", {}).get(name, {}).get("boxes", []) for name in (cheap, expensive)),
        ))
    return LoadedSamples(pages, skipped)


@dataclass(frozen=True)
class RuleSearchResult:
    rules: list[Rule]  # 질문 하나당 Rule 하나. 걸린 규칙 중 하나라도 있으면 비싼 파서(OR)
    found: bool
    reason: str  # found가 False일 때 이유(숫자 포함). 찾았으면 빈 글
    pages: int  # 샘플 쪽 수
    sent: int | None  # 규칙으로 비싼 파서에 보낸 쪽 수
    mean_difference: float | None  # 규칙을 적용한 뒤 쪽 평균 차이(보낸 쪽은 0)
    cost_cheap_only: float
    cost_expensive_only: float
    cost_with_rule: float | None  # 싼 파서 전부 + 쪽마다 Jev 한 번 + 보낸 쪽의 비싼 파서. 규칙이 없으면 Jev는 쓰지 않는다
    savings: float | None  # 1 − 규칙 적용 비용 / 비싼 파서만 비용
    note: str = SAMPLE_NOTE
    closest: "RuleSearchResult | None" = None  # 허용 오차 안의 규칙이 없을 때, 평균 차이가 가장 작았던 후보


def find_rule(
    samples: Sequence[SampleData],
    tolerance: float,
    cheap: str,
    expensive: str,
    min_pages: int = 2,
    score: Callable[[str, str], float] = page_score,
) -> RuleSearchResult:
    """허용 오차(쪽 평균 차이) 안에서 비싼 파서로 보내는 쪽이 가장 적은 규칙을 찾는다.

    후보는 질문 1~3개 조합의 OR × 기준값 {0.3, 0.5, 0.7}이다(확률 ≥ 기준값이면 걸린다). 아무 쪽도 안 보내는 빈 규칙도 후보다.
    보낸 쪽 수가 같으면 질문 수가 적은 것, 그다음 질문 id·기준값 순서로 고른다. 같은 입력이면 결과가 항상 같다.
    """
    n = len(samples)
    cheap_price, expensive_price = get_parser(cheap).cost_per_page, get_parser(expensive).cost_per_page
    cheap_only, expensive_only = n * cheap_price, n * expensive_price

    def result(rules=(), found=False, reason="", sent=None, mean=None, cost=None) -> RuleSearchResult:
        savings = None if cost is None or not expensive_only else 1 - cost / expensive_only
        return RuleSearchResult(list(rules), found, reason, n, sent, mean, cheap_only, expensive_only, cost, savings)

    if n < min_pages:
        return result(reason=f"쪽 수가 부족합니다: {n}쪽(최소 {min_pages}쪽). 규칙을 내놓지 않습니다.")

    differences = [sample_difference(page, score) for page in samples]
    # 규칙을 새 문서에 적용할 때의 Jev 비용. 규칙을 찾으며 여러 번 부른 비용은 빼고 쪽마다 한 번만 센다.
    jev_apply = sum(page.jev_cost if page.jev_call_cost is None else page.jev_call_cost for page in samples)
    ids = sorted(samples[0].probabilities)
    candidates = [((), 0.0)] + [
        (combo, threshold)
        for size in range(1, MAX_QUESTIONS_PER_RULE + 1)
        for combo in itertools.combinations(ids, size)
        for threshold in THRESHOLDS
    ]
    best, closest, near = None, None, None
    for combo, threshold in candidates:
        sent = {i for i, page in enumerate(samples) if any(page.probabilities[q] >= threshold for q in combo)}
        mean = sum(d for i, d in enumerate(differences) if i not in sent) / n
        closest = mean if closest is None else min(closest, mean)
        if sent:  # 보여 줄 후보는 한 쪽이라도 보내는 규칙만. 차이가 같으면 적게 보내는 것
            near_key = (mean, len(sent), len(combo), combo, threshold)
            if near is None or near_key < near:
                near = near_key
        if mean > tolerance + 1e-12:
            continue
        key = (len(sent), len(combo), combo, threshold)
        if best is None or key < best[0]:
            best = (key, combo, threshold, len(sent), mean)
    if best is None:
        missed = result(reason=f"허용 오차 {tolerance} 안에 드는 규칙이 없습니다. 후보 중 가장 작은 평균 차이는 {closest:.4f}입니다.")
        if near is None:
            return missed
        mean, sent, _, combo, threshold = near
        cost = cheap_only + jev_apply + sent * expensive_price
        return replace(missed, closest=result([Rule(q, threshold, expensive) for q in combo], sent=sent, mean=mean, cost=cost))

    _, combo, threshold, sent, mean = best
    cost = cheap_only + (jev_apply if combo else 0.0) + sent * expensive_price
    if cost >= expensive_only:
        return result(
            reason=f"이득이 없습니다. 규칙을 쓴 비용 ${cost:.4f}이 비싼 파서만 쓴 비용 ${expensive_only:.4f} 이상입니다.",
            sent=sent, mean=mean, cost=cost,
        )
    return result([Rule(q, threshold, expensive) for q in combo], True, "", sent, mean, cost)

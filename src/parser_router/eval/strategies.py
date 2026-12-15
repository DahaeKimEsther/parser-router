"""네 가지 파싱 전략의 순수 계산."""

from collections.abc import Mapping
from typing import Any

from parser_router.decider import CHART_MODEL, route
from parser_router.pricing import page_cost

MODELS = ("r-1-mini", "r-1")


def page_strategies(
    results: Mapping[str, Mapping[str, Any]], tolerance: float = 0, judge: Mapping[str, Any] | None = None
) -> dict[str, dict[str, Any]]:
    """`judge`는 저장해 둔 차트 판정이다. 없으면 라우터는 표 규칙만 적용한다."""
    scores = {model: results.get(model, {}).get("score") for model in (*MODELS, CHART_MODEL)}
    costs = {model: results.get(model, {}).get("cost_usd") for model in (*MODELS, CHART_MODEL)}
    decision = None
    if "r-1-mini" in results:
        decision = route(results["r-1-mini"].get("md", ""), bool(judge and judge["has_chart"]))
    oracle_model = None
    if scores["r-1-mini"] is not None and scores["r-1"] is not None:
        oracle_model = "r-1-mini" if scores["r-1-mini"] >= scores["r-1"] - tolerance else "r-1"

    def chosen(model: str | None) -> dict[str, Any]:
        if model is None or costs[model] is None:
            return {"model": model, "cost_usd": None, "score": None}
        return {"model": model, "cost_usd": costs[model], "score": scores[model]}

    routed = {"model": None, "cost_usd": None, "score": None, "reasons": []}
    if decision is not None:
        model, mini_cost, cost = decision.model, costs["r-1-mini"], costs[decision.model]
        # LlamaParse 결과를 아직 모으지 않았어도 쪽당 가격은 정해져 있다. 점수는 채우지 않는다.
        if model == CHART_MODEL and cost is None:
            cost = page_cost(CHART_MODEL)
        if model != "r-1-mini":
            cost = None if cost is None or mini_cost is None else cost + mini_cost
        if cost is not None and judge:
            cost += judge["cost_usd"]
        routed = {"model": model, "cost_usd": cost, "score": scores[model], "reasons": list(decision.reasons)}
    return {
        "r-1-only": chosen("r-1"),
        "mini-only": chosen("r-1-mini"),
        "routed": routed,
        "oracle": chosen(oracle_model),
    }


def aggregate(pages: list[Mapping[str, Any]], tolerance: float = 0) -> dict[str, dict[str, Any]]:
    """고른 모델에 점수가 없는 쪽이 하나라도 있는 전략은 `score`가 None이다(일부 쪽만의 평균은 비교할 수 없다)."""
    names = ("r-1-only", "mini-only", "routed", "oracle")
    totals = {name: {"cost": 0.0, "scores": [], "counts": {}} for name in names}
    for page in pages:
        results = page.get("results", {})
        if any(results.get(model, {}).get("score") is None for model in MODELS):
            continue
        for name, choice in page_strategies(results, tolerance, page.get("judge")).items():
            if choice["model"] is None or choice["cost_usd"] is None:
                continue
            totals[name]["cost"] += choice["cost_usd"]
            totals[name]["scores"].append(choice["score"])
            totals[name]["counts"][choice["model"]] = totals[name]["counts"].get(choice["model"], 0) + 1
    return {
        name: {
            "cost_usd": round(values["cost"], 6),
            "score": sum(values["scores"]) / len(values["scores"])
            if values["scores"] and None not in values["scores"]
            else None,
            "counts": {model: values["counts"][model] for model in (*MODELS, CHART_MODEL) if model in values["counts"]},
        }
        for name, values in totals.items()
    }

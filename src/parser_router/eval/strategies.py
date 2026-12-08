"""네 가지 파싱 전략의 순수 계산."""

from collections.abc import Mapping
from typing import Any

from parser_router.decider import route

MODELS = ("r-1-mini", "r-1")


def page_strategies(results: Mapping[str, Mapping[str, Any]], tolerance: float = 0) -> dict[str, dict[str, Any]]:
    scores = {model: results.get(model, {}).get("score") for model in MODELS}
    costs = {model: results.get(model, {}).get("cost_usd") for model in MODELS}
    routed_model = route(results.get("r-1-mini", {}).get("md", "")).model if "r-1-mini" in results else None
    oracle_model = None
    if scores["r-1-mini"] is not None and scores["r-1"] is not None:
        oracle_model = "r-1-mini" if scores["r-1-mini"] >= scores["r-1"] - tolerance else "r-1"

    def chosen(model: str | None, extra_cost: float = 0) -> dict[str, Any]:
        if model is None or costs[model] is None:
            return {"model": model, "cost_usd": None, "score": None}
        return {"model": model, "cost_usd": costs[model] + extra_cost, "score": scores[model]}

    if routed_model == "r-1" and costs["r-1-mini"] is None:
        routed = {"model": "r-1", "cost_usd": None, "score": scores["r-1"]}
    else:
        routed = chosen(routed_model, costs["r-1-mini"] if routed_model == "r-1" else 0)
    if routed_model and scores[routed_model] is None:
        routed["score"] = None
    routed["reasons"] = list(route(results["r-1-mini"].get("md", "")).reasons) if "r-1-mini" in results else []
    return {
        "r-1-only": chosen("r-1"),
        "mini-only": chosen("r-1-mini"),
        "routed": routed,
        "oracle": chosen(oracle_model),
    }


def aggregate(pages: list[Mapping[str, Any]], tolerance: float = 0) -> dict[str, dict[str, Any]]:
    names = ("r-1-only", "mini-only", "routed", "oracle")
    totals = {name: {"cost": 0.0, "scores": [], "counts": {model: 0 for model in MODELS}} for name in names}
    for page in pages:
        results = page.get("results", {})
        if any(results.get(model, {}).get("score") is None for model in MODELS):
            continue
        for name, choice in page_strategies(results, tolerance).items():
            if choice["model"] is None or choice["score"] is None or choice["cost_usd"] is None:
                continue
            totals[name]["cost"] += choice["cost_usd"]
            totals[name]["scores"].append(choice["score"])
            totals[name]["counts"][choice["model"]] += 1
    return {
        name: {
            "cost_usd": round(values["cost"], 6),
            "score": sum(values["scores"]) / len(values["scores"]) if values["scores"] else None,
            "counts": {model: count for model, count in values["counts"].items() if count},
        }
        for name, values in totals.items()
    }

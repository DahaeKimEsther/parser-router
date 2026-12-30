"""Jev(TypeSafe)에게 쪽에 대한 질문을 묻는다(`ask`). 차트가 있는지 묻는 `judge_chart`가 그 위에 있다. 글만 보내고 이미지는 보내지 않는다.

참고: https://docs.typesafe.ai/api/system-one (POST /v1/systemone, noul 질문)
"""

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from parser_router import retry
from parser_router.errors import RouterError
from parser_router.pricing import jev_cost
from parser_router.questions import HAS_CHART, Question

URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-1.14.0"
TIMEOUT_SECONDS = 60
# 예일 확률이 이 값 이상이면 차트로 본다. 측정으로 정한 값이 아니다.
CHART_THRESHOLD = 0.5
# 질문 하나의 문맥 한도(32k 토큰)를 넘지 않게 본문을 자른다.
MAX_TEXT_CHARS = 20_000


@dataclass(frozen=True)
class ChartJudgement:
    has_chart: bool
    probability: float
    cost_usd: float


@dataclass(frozen=True)
class Answers:
    probabilities: dict[str, float]  # 질문 id -> 예일 확률
    cost_usd: float


def ask(
    markdown: str,
    figures: Sequence[str],
    questions: Sequence[Question],
    api_key: str,
    opener: Callable = retry.urlopen,
) -> Answers:
    """질문 여러 개를 한 요청으로 보내 질문마다 예일 확률을 받는다. 글만 보내고 이미지는 보내지 않는다."""
    if not api_key:
        raise RouterError("JEV_API_KEY가 없습니다. 환경 변수나 .env 파일에 넣으세요.")
    payload = {
        "model": MODEL,
        "state": {
            "figure_descriptions": "\n".join(figures)[:MAX_TEXT_CHARS // 2],
            "page_text": markdown[:MAX_TEXT_CHARS // 2],
        },
        "questions": {question.id: question.payload() for question in questions},
    }
    request = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response:
            body = json.loads(response.read())
        probabilities = {question.id: float(body["answers"][question.id]["noul"]) for question in questions}
        cost = jev_cost(body["usage"]["input_tokens"])
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise RouterError(f"Jev 요청 실패(HTTP {error.code}): {detail}") from error
    except (OSError, ValueError) as error:
        raise RouterError(f"Jev 요청 실패: {error}") from error
    except (KeyError, TypeError) as error:
        raise RouterError(f"Jev 응답 형식을 알 수 없습니다: {error!r}") from error
    return Answers(probabilities, cost)


def judge_chart(markdown: str, figures: Sequence[str], api_key: str, opener: Callable = retry.urlopen) -> ChartJudgement:
    answers = ask(markdown, figures, (HAS_CHART,), api_key, opener)
    probability = answers.probabilities[HAS_CHART.id]
    return ChartJudgement(probability >= CHART_THRESHOLD, probability, answers.cost_usd)

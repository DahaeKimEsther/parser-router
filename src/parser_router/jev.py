"""Jev(TypeSafe)에게 쪽의 그림 중에 차트가 있는지 묻는다. 글만 보내고 이미지는 보내지 않는다.

참고: https://docs.typesafe.ai/api/system-one (POST /v1/systemone, noul 질문)
"""

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from parser_router.errors import RouterError
from parser_router.pricing import jev_cost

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


def judge_chart(markdown: str, figures: Sequence[str], api_key: str, opener: Callable = urllib.request.urlopen) -> ChartJudgement:
    if not api_key:
        raise RouterError("JEV_API_KEY가 없습니다. 환경 변수나 .env 파일에 넣으세요.")
    payload = {
        "model": MODEL,
        "state": {
            "figure_descriptions": "\n".join(figures)[:MAX_TEXT_CHARS // 2],
            "page_text": markdown[:MAX_TEXT_CHARS // 2],
        },
        "questions": {
            "has_chart": {
                "type": "noul",
                "instructions": "Is at least one figure on this page a chart or graph that plots data values?",
                "criteria": {
                    "true": "A bar, line, pie, scatter or similar chart that presents numeric data",
                    "false": "Only photos, logos, icons, illustrations, maps or diagrams without plotted data",
                },
            }
        },
    }
    request = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response:
            body = json.loads(response.read())
        probability = float(body["answers"]["has_chart"]["noul"])
        cost = jev_cost(body["usage"]["input_tokens"])
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise RouterError(f"Jev 요청 실패(HTTP {error.code}): {detail}") from error
    except (OSError, ValueError) as error:
        raise RouterError(f"Jev 요청 실패: {error}") from error
    except (KeyError, TypeError) as error:
        raise RouterError(f"Jev 응답 형식을 알 수 없습니다: {error!r}") from error
    return ChartJudgement(probability >= CHART_THRESHOLD, probability, cost)

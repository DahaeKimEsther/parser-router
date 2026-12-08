# 평가 결과 파일 형식

작성: 2026-12-08. 평가 길(`parser-router-eval report`)이 쓰고, 화면(`web/`)이 읽는 두 파일의 약속이다. 화면은 이 두 파일과 페이지 이미지만 읽고 `src/`의 코드는 쓰지 않는다.

## 위치

```
data/output/eval/
  summary.json      전략별 합계
  pages.json        페이지별 결과 (배열)
  pages/<id>.png    원본 페이지 이미지 (parser-router-eval render로 만든다. 없을 수 있다)
```

- 파일 안의 경로는 모두 `data/output/eval/` 기준 상대 경로다. 화면은 이 폴더를 그대로 서빙하면 된다.
- 인코딩은 UTF-8, 숫자는 JSON 숫자다. 금액 단위는 미국 달러, 시간 단위는 초다.
- 값이 아직 없으면(채점 전 등) 키를 빼지 않고 `null`을 넣는다.

## 용어

| 이름 | 뜻 |
|---|---|
| `r-1-mini`, `r-1` | Reducto 모델 이름. 결과 파일의 키로 그대로 쓴다 |
| `score` | ParseBench-2 `layout_grounding_pass_rate`(0~1). 리더보드의 Visual Grounding 지표다. 문서 하나가 한 쪽이므로 쪽별 점수다 |
| `routed` | 실제 라우터. r-1-mini 결과에 `review()`를 적용해 고른 모델 |
| `oracle` | 정답 점수를 미리 안다고 가정하고 고른 모델. 라우터가 아니라 비교용 상한이다 |

## pages.json

페이지마다 객체 하나인 배열이다. `id` 순서로 정렬한다.

```json
{
  "id": "annotated__2023-Sustainability-Report_p12-p1",
  "doc": "annotated__2023-Sustainability-Report_p12",
  "page": 1,
  "source": "../../../../parser-assess/data/parsebench-2/data_parsebench-2/layout/annotated__2023-Sustainability-Report_p12.pdf",
  "image": "pages/annotated__2023-Sustainability-Report_p12-p1.png",
  "tags": ["medium"],
  "results": {
    "r-1-mini": {"md": "# ...", "seconds": 1.95, "cost_usd": 0.001, "score": 0.685, "origin": "public"},
    "r-1": {"md": "# ...", "seconds": 6.2, "cost_usd": 0.01, "score": 0.912, "origin": "public"}
  },
  "routed": {"model": "r-1", "reasons": ["table"], "cost_usd": 0.011, "score": 0.912},
  "oracle": {"model": "r-1", "cost_usd": 0.01, "score": 0.912},
  "gt": [
    {"class": "Table", "bbox": [0.08, 0.31, 0.84, 0.22]},
    {"class": "Text", "bbox": [0.08, 0.12, 0.40, 0.05]}
  ]
}
```

| 키 | 형식 | 뜻 |
|---|---|---|
| `id` | 문자열 | `<doc>-p<page>`. 이미지 파일 이름과 화면 주소에 쓴다 |
| `doc` | 문자열 | 원본 파일 이름(확장자 없음) |
| `page` | 정수 | 원본 문서 안의 쪽 번호(1부터). layout 데이터는 모두 1 |
| `source` | 문자열 | 원본 PDF 경로(이 폴더 기준 상대 경로). 표시용이며 화면이 읽을 수 있다고 보장하지 않는다 |
| `image` | 문자열 또는 `null` | 페이지 이미지 경로. `render`를 돌리기 전에는 `null` |
| `tags` | 문자열 배열 | 정답 데이터의 난이도 태그(`easy`, `medium`, `hard` 등) |
| `results.<모델>.md` | 문자열 | 그 모델의 마크다운 본문 |
| `results.<모델>.seconds` | 숫자 | 파싱에 걸린 시간 |
| `results.<모델>.cost_usd` | 숫자 | 그 모델로 이 쪽을 한 번 파싱한 비용 |
| `results.<모델>.score` | 숫자 또는 `null` | 그 모델 결과의 정답률 |
| `results.<모델>.origin` | 문자열 | 결과 출처. `public`(ParseBench-2 공개 결과) 또는 `api`(직접 호출) |
| `routed.model` | 문자열 | 라우터가 최종으로 고른 모델 |
| `routed.reasons` | 문자열 배열 | 판정 이유. 표가 있어 r-1로 보냈으면 `["table"]`, mini로 끝났으면 `["no_table"]` |
| `routed.cost_usd` | 숫자 | 이 쪽의 라우터 비용. r-1로 갔으면 mini와 r-1을 모두 낸 값(두 번 과금) |
| `routed.score` | 숫자 또는 `null` | 고른 모델의 정답률 |
| `oracle.model` | 문자열 또는 `null` | 비교용 상한이 고른 모델. 점수가 없으면 `null` |
| `oracle.cost_usd`, `oracle.score` | 숫자 또는 `null` | 고른 모델을 한 번만 파싱했다고 본 비용과 그 정답률 |
| `gt` | 배열 | 정답 영역. `class`는 정답의 `canonical_class`, `bbox`는 `[x, y, w, h]`(페이지 크기 대비 0~1, 왼쪽 위 기준). 줄·단어 단위와 채점 제외(`grade: none`) 영역은 넣지 않는다 |

### `gt` 좌표의 기준

- 기준은 **화면에 보이는 페이지**다. CropBox 영역이고, 페이지의 `/Rotate`를 적용한 뒤의 방향이다. pdfium(`pypdfium2`)의 `page.get_size()`와 기본 렌더링이 이 기준이며, parse-bench 채점기(`layout_grounding.py`의 `source_page_sizes`)도 같은 값으로 좌표를 해석한다.
- `pages/<id>.png`도 같은 기준으로 그린다(`render`: 가로 1000px, pdfium 기본값). 그래서 화면은 `bbox`에 이미지의 가로·세로 픽셀 수를 곱하기만 하면 된다. 따로 회전하거나 잘라낼 필요가 없다.
- 확인(2026-12-08): 514쪽 중 CropBox가 MediaBox와 다른 쪽 13개, 회전된 쪽 3개. 그중 270도 회전 쪽 하나와 CropBox가 다른 쪽 하나에 정답 상자를 겹쳐 그려 어긋나지 않음을 눈으로 확인했다.

`results`에는 저장본이 있는 모델만 들어간다. 한쪽 모델이 없으면 그 쪽의 `routed`, `oracle` 값 중 계산할 수 없는 것은 `null`이다.

## summary.json

```json
{
  "generated_at": "2026-12-08T17:20:00+09:00",
  "metric": "layout_grounding_pass_rate",
  "dataset": "ParseBench-2 layout (PDF 514쪽)",
  "pages": 514,
  "scored_pages": 514,
  "oracle_tolerance": 0.0,
  "strategies": [
    {"name": "r-1-only", "cost_usd": 5.14, "score": 0.899, "counts": {"r-1": 514}},
    {"name": "mini-only", "cost_usd": 0.514, "score": 0.885, "counts": {"r-1-mini": 514}},
    {"name": "routed", "cost_usd": 2.07, "score": 0.893, "counts": {"r-1-mini": 358, "r-1": 156}},
    {"name": "oracle", "cost_usd": 1.9, "score": 0.91, "counts": {"r-1-mini": 300, "r-1": 214}}
  ]
}
```

위 숫자는 형식 예시다.

| 키 | 뜻 |
|---|---|
| `generated_at` | 파일을 만든 시각(ISO 8601, 시간대 포함) |
| `metric` | `score`의 지표 이름 |
| `dataset` | 평가 대상 설명 |
| `pages` | `pages.json`의 페이지 수 |
| `scored_pages` | 두 모델 점수가 모두 있는 페이지 수. 전략 합계는 이 페이지들로만 계산한다 |
| `oracle_tolerance` | oracle 기준. mini 점수가 `r-1 점수 - 이 값` 이상이면 mini를 고른다. 기본 0 |
| `strategies[].name` | `r-1-only`, `mini-only`, `routed`, `oracle` 네 개, 이 순서 |
| `strategies[].cost_usd` | 전략 전체 비용 합계 |
| `strategies[].score` | 페이지 정답률의 평균(단순 평균) |
| `strategies[].counts` | 최종으로 고른 모델별 쪽수. 비용·점수와 같은 범위, 즉 **채점된 쪽(`scored_pages`)만** 센다. 그래서 모든 전략에서 `counts` 값의 합은 `scored_pages`와 같다. 0쪽인 모델은 키를 뺀다 |

채점 안 된 쪽(`pages - scored_pages`)은 전략 합계에 들어가지 않는다. 화면은 요약표에 "채점된 N쪽 기준"을 함께 보여 주는 것을 권한다. 그런 쪽은 `pages.json`에는 그대로 있고, 해당 `score`와 `oracle` 값이 `null`이다.

## 바뀌면

이 문서를 먼저 고치고, 화면 쪽에 알린다. 키를 없애거나 뜻을 바꾸지 않고, 되도록 새 키를 더한다.

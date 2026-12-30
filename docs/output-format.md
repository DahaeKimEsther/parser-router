# 평가 결과 파일 형식

작성: 2026-12-08, 실행별 폴더와 `runs.json` 추가: 2026-12-09. 평가 길(`parser-router-eval report`)이 쓰고, 화면(`web/`)이 읽는 파일의 약속이다. 화면은 `runs.json`과 실행마다의 `summary.json`, `pages.json`, 페이지 이미지만 읽고 `src/`의 코드는 쓰지 않는다.

## 위치

```
data/output/eval/
  runs.json           실행 목록. 화면의 실험 고르기(드롭다운)가 읽는다
  runs/<run_id>/      실행 하나. 예: parsebench-layout-514, doclaynet-test-100
    summary.json      전략별 합계
    pages.json        페이지별 결과 (배열)
    pages/<id>.png    원본 페이지 이미지 (parser-router-eval render로 만든다. 없을 수 있다)
```

- **실행(run)** 은 데이터셋 하나의 페이지 목록 하나를 채점한 결과 묶음이다. 이름은 `<dataset_id>-<쪽수>`이고, 같은 데이터셋·쪽수를 또 만들면 `-2`, `-3`을 붙인다.
- ParseBench-2 layout 514쪽도 실행 하나(`runs/parsebench-layout-514/`)다. `data/output/eval/` 바로 아래에는 `runs.json`만 둔다(2026-12-09 이전의 `summary.json`, `pages.json`, `pages/`는 이 폴더로 옮겼다).
- `summary.json`, `pages.json` 안의 경로는 모두 **그 실행 폴더 기준** 상대 경로다. 화면은 `data/output/eval/` 폴더를 그대로 서빙하고, 고른 실행의 `path`를 앞에 붙여 읽으면 된다.
- 인코딩은 UTF-8, 숫자는 JSON 숫자다. 금액 단위는 미국 달러, 시간 단위는 초다.
- 값이 아직 없으면(채점 전 등) 키를 빼지 않고 `null`을 넣는다. 예외는 `results.<모델>.boxes`와 `judge`로, 없으면 키를 뺀다. `results.llamaparse-agentic-plus`도 결과가 없으면 키를 뺀다.

## 용어

| 이름 | 뜻 |
|---|---|
| `r-1-mini`, `r-1` | Reducto 모델 이름. 결과 파일의 키로 그대로 쓴다 |
| `score` | ParseBench-2 `layout_grounding_pass_rate`(0~1). 리더보드의 Visual Grounding 지표다. 문서 하나가 한 쪽이므로 쪽별 점수다 |
| `llamaparse-agentic-plus` | LlamaParse Agentic Plus. 차트로 판정된 쪽에만 결과가 있다(`parser-router-eval collect-charts`로 모은다) |
| `routed` | 실제 라우터. r-1-mini 결과에 `review()`를 적용해 고른 모델. 차트 판정(`judge`)이 저장돼 있지 않은 쪽은 표 규칙만 적용한다 |
| `oracle` | 정답 점수를 미리 안다고 가정하고 고른 모델. 라우터가 아니라 비교용 상한이다 |

## pages.json

페이지마다 객체 하나인 배열이다. `id` 순서로 정렬한다.

```json
{
  "id": "annotated__2023-Sustainability-Report_p12-p1",
  "doc": "annotated__2023-Sustainability-Report_p12",
  "page": 1,
  "title": null,
  "source": "../../../../../../parser-assess/data/parsebench-2/data_parsebench-2/layout/annotated__2023-Sustainability-Report_p12.pdf",
  "image": "pages/annotated__2023-Sustainability-Report_p12-p1.png",
  "tags": ["medium"],
  "results": {
    "r-1-mini": {"md": "# ...", "seconds": 1.95, "cost_usd": 0.001, "score": 0.685, "origin": "public"},
    "r-1": {"md": "# ...", "seconds": 6.2, "cost_usd": 0.01, "score": 0.912, "origin": "public"}
  },
  "routed": {"model": "r-1", "reasons": ["complex_table"], "cost_usd": 0.011, "score": 0.912},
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
| `title` | 문자열 또는 `null` | 화면에 보일 이름. 정답의 `metadata.original_filename`이 있으면 `<문서명> · 원본 <쪽>쪽`(예: `IBM-i-s5445349.pdf · 원본 122쪽`). 없으면 `null`이고, 화면은 `doc`을 쓴다. DocLayNet의 `doc`은 해시(`doclaynet__<page_hash>`)라 알아보기 어려워 따로 둔다. 주소와 이미지 파일 이름은 계속 `id`를 쓴다 |
| `source` | 문자열 | 원본 PDF 경로(실행 폴더 기준 상대 경로). 표시용이며 화면이 읽을 수 있다고 보장하지 않는다 |
| `image` | 문자열 또는 `null` | 페이지 이미지 경로. `render`를 돌리기 전에는 `null` |
| `tags` | 문자열 배열 | 정답 데이터의 태그. ParseBench는 난이도(`easy`, `medium`, `hard` 등), DocLayNet은 문서 종류(`financial_reports` 등) |
| `results.<모델>.md` | 문자열 | 그 모델의 마크다운 본문 |
| `results.<모델>.seconds` | 숫자 | 파싱에 걸린 시간 |
| `results.<모델>.cost_usd` | 숫자 | 그 모델로 이 쪽을 한 번 파싱한 비용 |
| `results.<모델>.score` | 숫자 또는 `null` | 그 모델 결과의 정답률 |
| `results.<모델>.origin` | 문자열 | 결과 출처. `public`(ParseBench-2 공개 결과) 또는 `api`(직접 호출) |
| `results.<모델>.boxes` | 배열(없을 수 있음) | 모델이 낸 레이아웃 상자. 읽는 순서 그대로다. 저장본 `raw.json`의 `output.layout_pages[0].items[]`에서 온다. LlamaParse는 page point 좌표를 쪽 크기로 나누고, 영역(`layout_segments`)마다 상자 하나를 낸다. `raw.json`이 없거나 그 안에 상자가 없으면 **키를 뺀다**(`null`을 넣지 않는다). 화면은 키가 없으면 글자만 비교한다 |
| `results.<모델>.boxes[].label` | 문자열 | 상자 종류(`item.bbox.label`, LlamaParse는 `item.type`). 예: `Text`, `Section-header`, `Table` |
| `results.<모델>.boxes[].bbox` | 숫자 4개 | `[x, y, w, h]`. `gt`의 `bbox`와 같은 기준이다 |
| `results.<모델>.boxes[].text` | 문자열 | 상자 안 글자(`item.value`, LlamaParse의 표·그림처럼 비어 있으면 `item.md`) |
| `routed.model` | 문자열 | 라우터가 최종으로 고른 모델 |
| `routed.reasons` | 문자열 배열 | 판정 이유. 병합 칸이 있는 표라 r-1로 보냈으면 `["complex_table"]`, mini로 끝났으면 `["simple_table"]`(표는 있으나 병합 칸 없음) 또는 `["no_table"]`. 2026-12-11 전에 만든 파일에는 `["table"]`(표가 있어 r-1)이 있다. 차트로 판정돼 LlamaParse로 보냈으면 `["chart"]` 또는 `["chart", "complex_table"]` |
| `routed.cost_usd` | 숫자 | 이 쪽의 라우터 비용. r-1이나 LlamaParse로 갔으면 mini 비용을 더한 값(두 번 과금). `judge`가 있으면 판정 비용도 더한다. LlamaParse 결과를 아직 모으지 않았으면 목록 가격으로 계산한다 |
| `judge` | 객체(없을 수 있음) | Jev 차트 판정 `{"has_chart": 참/거짓, "chart_probability": 0~1, "cost_usd": 숫자}`. 판정하지 않은 쪽은 키를 뺀다 |
| `routed.score` | 숫자 또는 `null` | 고른 모델의 정답률. 그 모델 결과를 모으지 않았거나 채점 전이면 `null` |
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
  "run_id": "parsebench-layout-514",
  "dataset_id": "parsebench-layout",
  "dataset_source": {"name": "llamaindex/ParseBench-2 (layout)", "revision": null, "split": null},
  "pages_list": {"path": "samples/parsebench-layout-514.txt", "sha256": "3f1c…"},
  "gt_note": "ParseBench-2 정답(test.json) 그대로",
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
| `dataset` | 평가 대상 설명(사람이 읽는 문구) |
| `run_id` | 실행 이름. `runs.json`의 `id`, 실행 폴더 이름과 같다 |
| `dataset_id` | 데이터셋 이름. `parsebench-layout`, `doclaynet-test` 등 |
| `dataset_source.name` | 원본 데이터 출처(저장소 이름 등) |
| `dataset_source.revision` | 원본의 버전(커밋 등). 모르면 `null` |
| `dataset_source.split` | 원본에서 쓴 부분(`test` 등). 없으면 `null` |
| `pages_list.path` | 이 실행의 페이지 목록 파일(저장소 루트 기준 경로) |
| `pages_list.sha256` | 그 파일 내용의 sha256 |
| `gt_note` | 정답을 어떻게 만들었는지 한 줄. 예: DocLayNet은 "DocLayNet 상자 + PDF 글자 조각. 단어 규칙 없음" |
| `pages` | `pages.json`의 페이지 수 |
| `scored_pages` | 두 모델 점수가 모두 있는 페이지 수. 전략 합계는 이 페이지들로만 계산한다 |
| `oracle_tolerance` | oracle 기준. mini 점수가 `r-1 점수 - 이 값` 이상이면 mini를 고른다. 기본 0 |
| `strategies[].name` | `r-1-only`, `mini-only`, `routed`, `oracle` 네 개, 이 순서 |
| `strategies[].cost_usd` | 전략 전체 비용 합계 |
| `strategies[].score` | 페이지 정답률의 평균(단순 평균). 고른 모델에 점수가 없는 쪽이 하나라도 있으면 `null`(LlamaParse로 보낸 쪽을 아직 채점하지 않은 `routed`가 그렇다) |
| `strategies[].counts` | 최종으로 고른 모델별 쪽수. 비용·점수와 같은 범위, 즉 **채점된 쪽(`scored_pages`)만** 센다. 그래서 모든 전략에서 `counts` 값의 합은 `scored_pages`와 같다. 0쪽인 모델은 키를 뺀다 |

채점 안 된 쪽(`pages - scored_pages`)은 전략 합계에 들어가지 않는다. 화면은 요약표에 "채점된 N쪽 기준"을 함께 보여 주는 것을 권한다. 그런 쪽은 `pages.json`에는 그대로 있고, 해당 `score`와 `oracle` 값이 `null`이다.

## runs.json

실행 목록이다. `parser-router-eval report`가 실행을 쓸 때마다 그 항목을 더하거나 바꾼다. 데이터셋끼리 점수를 한 표에 섞지 않도록, 화면은 실행 하나를 골라 그 실행의 파일만 보여 준다.

```json
{
  "generated_at": "2026-12-09T18:00:00+09:00",
  "runs": [
    {"id": "parsebench-layout-514", "label": "ParseBench-2 layout 514쪽", "dataset_id": "parsebench-layout", "pages": 514, "scored_pages": 514, "path": "runs/parsebench-layout-514", "generated_at": "2026-12-08T17:20:00+09:00"},
    {"id": "doclaynet-test-100", "label": "DocLayNet test 100쪽 (1차)", "dataset_id": "doclaynet-test", "pages": 100, "scored_pages": 98, "path": "runs/doclaynet-test-100", "generated_at": "2026-12-09T18:00:00+09:00"}
  ]
}
```

| 키 | 뜻 |
|---|---|
| `generated_at` | 이 파일을 마지막으로 쓴 시각 |
| `runs[].id` | 실행 이름. 그 실행 `summary.json`의 `run_id`와 같다 |
| `runs[].label` | 드롭다운에 보일 이름 |
| `runs[].dataset_id` | 데이터셋 이름 |
| `runs[].pages`, `runs[].scored_pages` | 그 실행 `summary.json`의 같은 키 값 |
| `runs[].path` | 실행 폴더(`data/output/eval/` 기준). `runs/<id>` |
| `runs[].generated_at` | 그 실행 `summary.json`의 `generated_at` |

- 순서: `id` 순서. 위 숫자는 형식 예시다.
- 같은 데이터셋의 실행들은 서로 다른 페이지를 쓴다(겹치지 않는 표본). 그래서 실행끼리 점수를 더하거나 평균 내지 않는다.

## 규칙 찾기 결과 (`result.json`)

`question_loop.save_result`가 규칙 찾기 폴더(샘플 저장 폴더)에 쓰는 파일이다(2026-12-19). 위의 평가 파일과 별개이고 지금 화면(`web/`)은 읽지 않는다. 키는 들어 있지 않다. 값이 없으면 `null`이다.

| 키 | 뜻 |
|---|---|
| `found` | 허용 오차 안의 규칙을 찾았는가 |
| `rules` | 규칙 목록 `{question, threshold, parser}`. 질문 하나에 규칙 하나이고, 걸린 것이 하나라도 있으면 그 파서로 보낸다. 비어 있으면 아무 쪽도 안 보낸다. 못 찾았으면 비어 있다 |
| `reason` | 못 찾은 이유(숫자 포함). 찾았으면 빈 글 |
| `pages`, `sent` | 샘플 쪽 수, 비싼 파서로 보낸 쪽 수 |
| `mean_difference` | 규칙을 적용한 뒤 쪽 평균 차이(0~1, 낱말 F1, `table_next`, 상자 겹침 기준. 보낸 쪽은 0) |
| `cost_cheap_only`, `cost_expensive_only`, `cost_with_rule` | 샘플 전체를 싼 파서만, 비싼 파서만, 규칙대로 처리한 비용(USD). 규칙 적용은 싼 파서 전부 + 쪽마다 Jev 요청 한 번 + 보낸 쪽의 비싼 파서(규칙이 비면 Jev 없음). 규칙을 찾으며 반복해 부른 Jev와 질문 만들기 비용은 넣지 않는다 |
| `savings` | 비싼 파서만 대비 절감률(`1 − cost_with_rule / cost_expensive_only`) |
| `iterations`, `questions_added` | 반복 횟수, 이번 실행에서 더한 질문 수 |
| `added_questions` | 이 결과가 쓰는 질문 전문 `{id, instructions, true, false}`(기본 질문 제외). 규칙이 이 질문을 쓰므로 함께 보관한다 |
| `stop_reason` | 멈춘 이유(찾음, 최대 반복, Jev 비용 한도, 새 질문 없음, 질문 만들기 오류, 비용 확인 거절, 쪽 수 부족) |
| `jev_usd`, `question_gen_usd` | 규칙을 찾는 데 쓴 Jev 비용 합계, 질문 만들기(Claude Haiku 5.5) 비용 합계 |
| `tolerance`, `cheap`, `expensive` | 입력한 허용 오차와 두 파서 |
| `note` | "샘플에서 잰 값이라 다른 문서에서는 다를 수 있습니다." 화면은 이 문구를 결과와 함께 보여야 한다 |

- 쪽 차이는 낱말 차이(1 − 낱말 F1), 표 차이(1 − `table_next`), 상자 차이(1 − 덮은 면적의 IoU) 중 큰 값이다. 비싼 파서 결과에 표가 없으면 표 차이를, 한쪽이라도 상자가 없으면 상자 차이를 뺀다. 읽는 순서 등이 다를 수 있어, 차이 0은 싼 파서로 충분하다는 뜻이 아니다(`experiments/2026-12-19-word-f1-validation/`).
- 확인을 거절해 한 번도 못 찾아봤으면 `found`는 false, `rules`는 빈 목록, `pages`는 0이다.

## 파서가 낸 영역 상자 (`boxes`)

두 파서(Reducto, LlamaParse)가 낸 영역 상자를 쪽 이미지 위에 겹쳐 보여 주려고 저장한다(2026-12-19). 위의 평가 파일(`pages.json`의 `results.<모델>.boxes`)과 별개이고 지금 화면은 읽지 않는다.

저장 위치(둘 다 상자 목록은 같은 모양이다):
- 샘플 모으기 `.json`(`sampling.collect_samples`): `parses.<파서 이름>.boxes`. **이 기능 전에 저장한 쪽에는 키가 없다.** 읽는 쪽은 키가 없어도 동작해야 한다(`rule_search.load_samples`는 이미 그렇다). 이미 저장된 쪽은 다시 파싱하지 않으므로 옛 저장본은 채워지지 않는다.
- 단독 실행 `.json`(`pipeline.run_parser`): `runs.<파서 이름>.boxes`. `pipeline.run()`의 기록 형식은 바뀌지 않았다(상자 없음).

```json
{"label": "Section Header", "x": 0.1, "y": 0.2, "w": 0.5, "h": 0.05, "confidence": 1.0}
```

| 키 | 뜻 |
|---|---|
| `x`, `y`, `w`, `h` | 쪽 크기 대비 0~1 비율. 왼쪽 위가 원점이다(`gt`의 `bbox`와 같은 기준) |
| `label` | 파서가 붙인 이름 **그대로**다. 두 파서의 이름은 서로 다르며 이 단계에서 맞추지 않는다(맞추는 일은 화면이 정한다) |
| `confidence` | 숫자(0~1) 또는 `null`(파서가 숫자를 주지 않았을 때) |

응답에 상자가 없으면 빈 목록이다(오류가 아니다).

두 파서의 응답 구조가 다르다:

| | Reducto | LlamaParse |
|---|---|---|
| 상자가 있는 곳 | 응답 `result.chunks[].blocks[].bbox` | 응답 `items.pages[].items[].bbox`(목록. 목록·머리글 같은 묶음 항목은 `items[].items[]` 안에 또 있다) |
| 키 | `left`, `top`, `width`, `height`(+ `page`, `original_page`) | `x`, `y`, `w`, `h`(+ `label`, `confidence`, `start_index`, `end_index`, `r`) |
| 단위 | 쪽 크기 대비 비율(0~1) 그대로 | page point. 같은 쪽의 `page_width`, `page_height`로 나눠 비율로 바꾼다 |
| `label` | 블록 `type`(`Text`, `Section Header`, `Table`, `Figure`, `Title`, `Header`, `Footer` …) | 상자 `label`(`text`, `paragraph_title`, `header`, `chart`, `image` …). 없으면 항목 `type`(`text`, `heading`, `table`, `image` …) |
| `confidence` | 블록 `granular_confidence.parse_confidence`(숫자일 때만) | 상자 `confidence`(숫자일 때만) |
| 한 항목의 상자 수 | 블록 하나에 상자 하나 | 항목 하나에 상자 여러 개 가능(영역마다 하나씩 낸다) |

- 쪽 크기를 응답에서 알 수 없는 LlamaParse 쪽은 상자를 만들지 않는다(point 값을 그대로 저장하면 비율과 섞여 잘못 겹쳐 보인다).
- 공식 문서 예시에는 LlamaParse 상자의 `label`이 없다. 공개 결과(SDK 응답)에는 있어서 있으면 쓰고, 없으면 항목 `type`을 쓴다. 실제 API 응답으로는 확인하지 못했다.

## 바뀌면

이 문서를 먼저 고치고, 화면 쪽에 알린다. 키를 없애거나 뜻을 바꾸지 않고, 되도록 새 키를 더한다.

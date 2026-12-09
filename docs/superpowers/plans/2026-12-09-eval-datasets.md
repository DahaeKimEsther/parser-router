# 계획: 평가 데이터셋 추가 (DocLayNet test, OmniDocBench v1.0)

작성: 2026-12-09. **상태: 사용자 결정(아래 "결정") 반영. DocLayNet 무료 단계까지 구현함. OmniDocBench는 보류.** 앞선 계획은 `2026-12-08-eval.md`, 결과 형식의 정본은 `docs/output-format.md`다.

## 목표와 원칙

- ParseBench-2 layout(514쪽) 말고도 영어 레이아웃 데이터 두 개로 같은 네 전략(`r-1-only`, `mini-only`, `routed`, `oracle`)의 비용과 점수를 잰다.
- 지표는 지금과 같은 parse-bench `layout_grounding_pass_rate`다. 그래서 두 데이터셋의 정답을 parse-bench 정답 형식(`<doc>.test.json`)으로 바꾼다.
- 데이터셋끼리 점수를 한 표에 섞지 않는다. 결과마다 데이터셋 이름, 버전(커밋), 페이지 목록을 남긴다.
- 지금 ParseBench-2 흐름(명령, 기본값)과 결과 숫자는 그대로여야 한다. 결과 위치만 `data/output/eval/runs/parsebench-layout-514/`로 옮긴다.

## 결정 (사용자, 2026-12-09)

1. 이번에는 **DocLayNet만** 진행한다(100쪽 시험, 약 $1.10). OmniDocBench는 보류한다(아래 조사 결과는 남겨 둠). 코드는 데이터셋을 더할 수 있게만 둔다.
2. DocLayNet v1.2 test parquet 다운로드와 parse-bench 재설치(`parse-bench[reducto]==2.1.3`)는 해도 된다.
3. 결과는 실행별 폴더 `data/output/eval/runs/<run_id>/`에 두고, 목록은 `data/output/eval/runs.json`이다. ParseBench 514쪽도 `runs/parsebench-layout-514/`로 옮긴다. 형식은 `docs/output-format.md`(확정)를 따른다.
4. 표본은 **겹치지 않게** 한다. 고정 시드로 쪽 순서를 한 번 섞고, 실험마다 앞 실험에서 쓰지 않은 쪽을 그 순서대로 잘라 쓴다. 그래서 실험을 늘릴 때 저장본 재사용은 없고 새 쪽은 모두 과금된다.
5. 실험 기록 문서(`docs/experiments/`)는 아직 만들지 않는다.
6. 100쪽 시험 뒤 정할 것: 변환 정답의 한계를 받아들일지, 글자 층 없는 쪽을 뺄지, 표본을 키울지. 지금은 기본값(빼지 않음)으로 하고, 글자 층 없는 쪽 수는 `prepare`가 `manifest.json`에 남긴다.

## 이번에 확인한 것 (2026-12-09)

### parse-bench 채점기 (2.1.3, 설치본 코드를 읽음)

- `layout_grounding.py`: 영역 규칙(`granularity` 없음)마다 상자 위치를 맞추고, 영역 글자(`content`)를 기준으로 글자를 맞춘다. 영역 글자가 없으면 그 영역에 속한 단어 규칙의 글자가 대신 쓰인다. **모든 규칙에 글자가 없으면 점수를 내지 않는다.** `Picture`, `grade: box`, LaTeX가 든 영역은 상자만 본다.
- 단어(`word`)·줄(`line`) 규칙은 없어도 채점된다. 단어 규칙은 하이픈 이어 붙이기, 표 단어 덮기 비율, 상자 여유(`bbox_tolerance`)에 쓰인다.
- 좌표는 `bbox` = `[x, y, w, h]`(0~1)이고, 채점기는 pdfium `page.get_size()`(CropBox, 회전 반영)로 이를 포인트로 바꾼다.

### 직접 파싱 경로

- 두 데이터셋에는 Reducto 공개 결과가 없다. 지금 `collect --model`(직접 호출)은 원본 응답을 저장하지 않아 layout 채점이 안 된다(`collect.py` 주석). 또 우리 `reducto.py`는 `settings.model`만 보내지만, 공개 결과를 만든 parse-bench 파이프라인(`reducto_r1`, `reducto_r1_mini`)은 `ocr_system: standard`, `table_output_format: html`도 보낸다.
- parse-bench에는 같은 설정으로 Reducto를 부르는 명령이 있다: `parse-bench inference run reducto_r1 -i <정답 폴더> -o <출력 폴더>`. 출력 `<example_id>.result.json`은 공개 결과 한 줄과 같은 형식이고(`output.layout_pages`, `raw_output.cost_usd` 포함), 키는 `REDUCTO_API_KEY` 환경 변수로 읽는다.
- 지금 설치된 parse-bench에는 Reducto SDK(`reductoai`)가 없다. `uv tool install --force "parse-bench[reducto]==2.1.3"`로 다시 설치해야 한다.
- **결정(제안):** 새 데이터셋의 유료 수집은 parse-bench 추론으로 한다. 공개 결과와 설정·형식이 같아지고, `.raw.json`이 생겨 지금의 `score` 흐름을 그대로 쓴다.

### DocLayNet

- **어디서 받나:** Hugging Face `ds4sd/DocLayNet`은 이제 `docling-project/DocLayNet`으로 넘어간다. 이 저장소는 core zip을 받는 로더뿐이다.
- **v1.1** (`docling-project/DocLayNet-v1.1`): test parquet 2개(1.94GB)에 페이지 이미지, 상자, 영역별 PDF 글자 조각(`pdf_cells`), `page_hash`가 있다. **원본 PDF는 없다.**
- **v1.2** (`docling-project/DocLayNet-v1.2`, 커밋 `0daf93102e2efce76c3e11a274a5e0d0969391d3`): test parquet 6개(2.42GB)에 v1.1 내용과 **원본 PDF 바이트(`pdf`)** 가 모두 있다. 라이선스는 CDLA-Permissive-1.0이다.
  - test만 받으면 되고, extra zip(약 7.5GB)과 core zip은 필요 없다.
- **test 쪽수:** 4,999쪽. 문서 종류별로 financial_reports 1,755, scientific_articles 943, laws_and_regulations 784, manuals 802, patents 442, government_tenders 273쪽이다. 원격 parquet의 `metadata` 열만 읽어 셌다.
- **겹치는 47쪽:**
  - ParseBench의 `doclaynet__<해시>` 47개가 모두 v1.2 test의 `metadata.page_hash`와 맞는다.
  - v1.2의 `pdf` 바이트는 ParseBench의 PDF 47개와 바이트 단위로 같다.
  - `page_hash`는 PDF 바이트의 sha256이 아니다. 그래서 파일 해시가 아니라 `page_hash` 문자열로 뺀다.
  - 남는 쪽은 **4,952쪽**이다.
- **좌표:**
  - `bboxes`는 1025×1025 COCO 픽셀 기준 `[x, y, w, h]`다.
  - `x / coco_width`, `y / coco_height`로 나누면 ParseBench 정답 상자와 맞는다. 47쪽 전체 영역에서 가장 가까운 상자와의 L1 오차 중앙값은 0, 95%는 0.010이었다.
  - 이것은 ParseBench가 같은 방식으로 바꿨다는 근거일 뿐이고, CropBox나 회전이 있는 쪽에서도 맞는지는 **확인 못 함**. 구현 1단계에서 확인한다.
- **영역 글자:** `pdf_cells`가 영역마다 PDF 글자 조각(줄에 가까운 단위, 상자 포함)을 준다. ParseBench 정답의 글자 영역 562개 중 374개는 조각을 공백으로 이어 붙인 글자와 같았다. 나머지가 왜 다른지는 **확인 못 함**.
- **변환 시험 (무료, 공개 결과 사용):**
  - **방법:** 47쪽을 아래 규칙으로 `test.json`으로 바꿔, 같은 Reducto 공개 결과를 ParseBench 원래 정답과 내 정답으로 각각 채점했다.
    - 영역 상자를 정규화하고 클래스는 ParseBench와 같은 대응을 쓴다. Section-header는 `Section`, Caption·Footnote·Formula·List-item은 `Text` + `text_role`이다.
    - 영역 글자는 조각을 이어 붙인 것이다. `Picture`는 `grade: box`로 상자만 본다.
    - 단어·줄 규칙은 만들지 않았다.
  - **결과:**

    | | ParseBench 정답 평균 | 변환 정답 평균 | 쪽별 상관 | 차이 0.1 넘는 쪽 |
    |---|---|---|---|---|
    | r-1 | 0.926 | 0.906 | 0.90 | 2 |
    | r-1-mini | 0.917 | 0.897 | 0.93 | 3 |

  - 47쪽 모두 점수가 나왔다. 평균은 약 0.02 낮고, 두 모델 차이(0.009)는 같다.
  - 다만 쪽마다 `oracle`이 고르는 모델은 34/47쪽만 같다. 두 모델 점수가 비슷한 쪽이 많아 작은 차이에도 선택이 바뀐다.
  - 결론: 합계 비교에는 쓸 만하다. 쪽 단위 판단(oracle, 오판 사례)은 ParseBench 정답보다 덜 믿을 만하다. 결과 문서에 이 한계를 적는다.
  - 시험 스크립트와 결과는 `data/scratch/2026-12-09/`(git 제외)에 옮겨 두었다. 구현 때 같은 비교를 테스트 가능한 명령으로 다시 만든다.

### OmniDocBench v1.0

조사는 Codex가 했다. 보고서 원본은 `data/scratch/2026-12-09/omni/REPORT.md`에 옮겨 두었고, 겹쳐 그린 이미지 하나는 직접 보았다.

- **어디서 받나:** Hugging Face `opendatalab/OmniDocBench`의 `v1_0` 브랜치, 커밋 `f5f559bddf50e36f7f9899d842d0006f13ce8afc`.
  - 정답 `OmniDocBench.json`은 약 74.5MiB다.
  - `ori_pdfs/`에는 981개, 약 513.6MiB가 있다. 영어 290쪽만 받으면 더 작지만 그 합은 세지 않았다.
  - `images/`와 `pdfs/`는 쓰지 않는다.
- **라이선스:**
  - Hugging Face 카드와 v1_0 브랜치에는 라이선스 표기가 없다.
  - GitHub README에는 "연구 목적으로만, 상업적 사용 금지"라고 적혀 있다. 저장소의 Apache 2.0은 코드에 붙은 것으로 보인다.
  - CC BY-NC 4.0이라는 표기는 **확인 못 함**.
- **영어 쪽수 (v1.0 정답 기준):**
  - `page_attribute.language == "english"`인 쪽은 **290쪽**이고, 그중 표 있는 쪽은 90쪽이다.
  - `en_ch_mixed` 79쪽은 뺀다.
  - 영어 쪽을 종류별로 나누면 academic_literature 129, book 39, newspaper 37, magazine 36, colorful_textbook 25, exam_paper 12, PPT2PDF 11, note 1, research_report 0쪽이다.
  - 영어 290쪽 모두 `image_path`의 `.jpg`를 `.pdf`로 바꾸면 `ori_pdfs/`의 파일과 맞는다.
- **좌표:**
  - poly 꼭짓점의 최소·최대에서 `[xmin/W, ymin/H, (xmax-xmin)/W, (ymax-ymin)/H]`를 만든다. `W`, `H`는 `page_info.width/height`다.
  - 영어 표 있는 쪽 5개를 받아 비교했다. 5개 모두 pdfium `get_size()`(CropBox 반영)와 이미지의 가로세로 비율이 맞았고, 회전은 없었다.
    - 3개는 CropBox가 MediaBox와 다르다.
  - 5쪽 모두 겹쳐 그려 어긋남이 없음을 확인했다(Codex 육안, 1쪽은 직접 봄).
  - 나머지 285쪽은 구현 때 `prepare`가 비율을 모두 검사하고, 회전 쪽이 있으면 겹쳐 그려 본다.
- **범주와 글자:**
  - 영역에 `text`(글자), `html`(표), `latex`(수식)가 있다.
  - README에 따르면 평가 이미지에는 가림(mask)이 있어 원본 PDF와 내용이 다를 수 있다. 그래서 가린 영역(`text_mask`, `table_mask`, `need_mask`)과 `abandon`은 `grade: none`으로 채점에서 뺀다.
- **변환 대응 (제안):** ParseBench의 DocLayNet 정답과 같은 `basic` 표기를 따른다.

  | OmniDocBench | parse-bench |
  |---|---|
  | `text_block` | `Text` |
  | `title` | `Section` |
  | `header` | `Page-header` |
  | `footer` | `Page-footer` |
  | `page_number` | `Page-footer` + `text_role: page_number` |
  | `figure` | `Picture` (상자만) |
  | `table` | `Table` (`content.html`) |
  | `*_caption` | `Text` + `text_role: caption` |
  | `*_footnote` | `Text` + `text_role: footnote` |
  | `equation_isolated` | `Text` + `text_role: formula` (글자 없이 상자만. LaTeX를 넣어도 채점기가 상자만 본다) |
  | `reference` | `Text` |
  | `code_txt` | `Code` |
  | 가린 영역, `abandon` | `grade: none` (채점에서 뺌) |

  - Codex는 `Caption`, `Footnote`, `Formula`를 클래스로 쓰자고 제안했다. 하지만 ParseBench와 표기를 맞추려고 위처럼 바꿨다.
- **줄·단어 규칙:**
  - `text_span`으로 줄 규칙은 만들 수 있다. 단어 상자는 없다.
  - 채점기에서 줄 규칙은 단어를 묶는 데만 쓰이므로, 단어 없이 줄만 넣는 것은 의미가 없다. DocLayNet처럼 영역 규칙만 만든다.
- **시험 변환:** 영어 표 있는 쪽 하나를 `test.json`으로 바꿔 parse-bench 스키마(`LayoutDetectionTestCase`)로 읽히는 것을 확인했다. 16개 규칙이고, 채점은 하지 않았다. 겹치는 데이터가 없어 DocLayNet 같은 정답 비교 시험은 할 수 없다.

## 데이터 위치와 용량

저장소의 `data/`는 git에서 제외되어 있다(`.gitignore`의 `data/`).

| 경로 | 내용 | 용량 |
|---|---|---|
| `data/raw/doclaynet-v1.2/data/test-*.parquet` | 받은 원본(고정 커밋). 변환 뒤 지워도 된다 | 2.42GB |
| `data/datasets/doclaynet-test/layout/doclaynet__<page_hash>.{pdf,test.json}` | 변환한 정답과 PDF (4,952쪽) | `prepare` 뒤 기록 |
| `data/datasets/doclaynet-test/manifest.json` | 출처·커밋, 뺀 47쪽, 글자 정답 없는 쪽, 문서 종류별 쪽수, 변환 규칙 | 작음 |
| `samples/doclaynet-test-<쪽수>[-<번호>].txt` | 실험(실행)마다의 페이지 목록. 커밋 대상 | 작음 |
| `data/cache/scores/<run_id>/<model>.json` | 실행별 점수 | 작음 |
| `data/output/eval/runs.json`, `runs/<run_id>/` | 화면이 읽는 결과 | 실행마다 |
| `data/scratch/2026-12-09/` | 이번 조사의 임시 결과(47쪽 시험, OmniDocBench 보고서 등) | 약 0.1GB |

폴더 이름을 `layout/`으로 두는 것은 parse-bench가 `example_id`를 `layout/<doc>`로 만들어 지금 `score.py`의 읽기 규칙을 그대로 쓰기 위해서다.

## eval/ 코드 변경 (구현함)

| 파일 | 변경 |
|---|---|
| `eval/datasets.py` (새로) | 데이터셋 목록(`parsebench-layout`, `doclaynet-test`): 정답 폴더, 출처·커밋, `gt_note`, 외부 API 전송 허용 여부. 실행 이름 = 페이지 목록 파일 이름 |
| `eval/doclaynet.py` (새로) | 고정 커밋 다운로드, parquet 행 → `test.json` + PDF 변환, ParseBench 겹침 47쪽 제외, `manifest.json` |
| `eval/sampling.py` (새로) | 고정 시드(`20261209`)로 섞은 순서에서 앞 실험이 안 쓴 쪽을 잘라 `samples/<dataset>-<쪽수>[-<번호>].txt`를 쓴다. ParseBench 목록의 쪽도 뺀다 |
| `collect.py` | `from_parse_bench`: 저장본에 없는 쪽만 임시 폴더에 링크해 `parse-bench inference run reducto_r1[_mini]`을 실행하고, 나온 `result.json`을 `origin: "api"`로 저장(`.raw.json` 포함). 결과가 빠진 쪽은 저장한 것을 남기고 오류로 알린다. 공개 결과 저장과 같은 `save_result`를 쓴다 |
| `score.py` | 점수 파일을 실행별로 나눔: `data/cache/scores/<run_id>/<model>.json` |
| `report.py` | 실행 폴더에 쓰고 `runs.json`을 갱신(id 순). `summary.json`에 `run_id`, `dataset_id`, `dataset_source`, `pages_list`, `gt_note` |
| `cli.py` | 모든 명령에 `--dataset`(기본 `parsebench-layout`). 새 명령 `prepare [--download]`, `sample --size N`. `collect --model`은 이제 parse-bench 경로(옛 방식은 `--direct`). 외부 전송이 허용되지 않은 데이터셋은 멈춘다 |
| `samples/parsebench-layout.txt` | `samples/parsebench-layout-514.txt`로 이름 변경(실행 이름 규칙) |
| `pyproject.toml` | 선택 의존성 `eval`에 `pyarrow`, `huggingface_hub` |
| `tests/eval/test_datasets.py` (새로) | 기본값 유지, DocLayNet 행 변환, prepare(겹침 제외·글자 없는 쪽 세기), 표본 겹치지 않음·고정 순서, 저장소의 표본 목록끼리·ParseBench와 겹치지 않음, `from_parse_bench`(가짜 subprocess), `runs.json` 갱신 |

ParseBench 확인(2026-12-09): 새 코드로 `report`를 임시 폴더에 쓴 결과가 전과 같다(전략 숫자, 쪽수, 쪽별 결과·정답 상자·태그). `source`만 실행 폴더 기준 상대 경로로 바뀐다.

## 비용 (1,000쪽당 r-1-mini $1, r-1 $10)

| 실험 | 쪽수 | mini | r-1 | 합 |
|---|---|---|---|---|
| DocLayNet 1차 | 100 | $0.10 | $1.00 | $1.10 |
| 다음 실험 예 | 300 | $0.30 | $3.00 | $3.30 (앞 실험과 겹치지 않아 전부 새로 과금) |
| DocLayNet 전체 (47쪽 제외) | 4,952 | $4.95 | $49.52 | $54.47 |

- 비용은 parse-bench가 적는 목록 가격(`raw_output.cost_usd`)이다. 실제 청구액과 같은지는 **확인 못 함**.
- 결과가 빠져 다시 돌리면 저장본에 없는 쪽만 다시 보낸다. parse-bench가 실패한 쪽에도 과금되는지는 **확인 못 함**.

## 구현 순서

1. ~~`datasets.py`, `--dataset`, 점수 경로 분리, ParseBench 결과 확인~~ 끝
2. DocLayNet `prepare`, 100쪽 표본: 다운로드 뒤 실행 (진행 상황은 작업 정리 참고)
3. OmniDocBench: 보류
4. ~~`from_parse_bench`와 테스트~~ 끝. 유료 명령은 안내만 한다
5. ~~실행별 출력과 `runs.json`~~ 끝. 기존 `data/output/eval/`의 ParseBench 결과 옮기기는 frontend 진행을 확인한 뒤 마지막에 한다
6. ~~`uv run pytest`, `uv run ruff check .`~~ 통과

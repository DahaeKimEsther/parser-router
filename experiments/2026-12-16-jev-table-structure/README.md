# Jev 표 구조 질문 후보 (2026-12-16)

## 질문

mini와 r-1이 만든 마크다운을 Jev에 보여 표 구조를 묻는다면 어떤 question이 좋은가. 같은 신호를 규칙으로 잡는 것과 비교해 Jev가 의미 있는 곳은 어디인가.

## 상태

1차(2026-12-16 낮): 표 구조 질문 6개와 규칙 비교 스크립트를 만들었다.
2차(2026-12-16 밤): r-1-mini 결과 중 r-1로 다시 보낼 쪽을 Jev로 고르는 규칙을 찾았다. 질문은 10개(표 6 + 새 4)로 늘었다. 과정과 결과는 `ROUNDS.md`. Jev 호출은 dev 260쪽과 holdout 254쪽에 했고 합계 약 $0.11이다.
결과: dev에서는 세 조건(점수·비용·무작위 대비)을 넘는 규칙이 나왔으나 holdout에서 모두 실패했다(점수 0.8870 < 기준 0.8915, 무작위 기대 0.8895보다 낮음).

## 질문 후보 (6개, `questions.py`)

instructions와 criteria(true/false)는 영어로 `questions.py`에 있다. 요약:

| id | 왜 이 질문인가 | 규칙으로 |
|---|---|---|
| `has_table` | 기준선. 표가 없으면 표 규칙을 볼 필요가 없다 | 쉬움 |
| `has_merged_cells` | 지금 r-1로 보내는 기준(complex_table). 마크다운에서 병합이 안 보이는 경우를 본다 | HTML만 쉬움 |
| `multi_row_header` | header 행 수는 마크다운 표로는 항상 1로 보인다 | HTML만 가능 |
| `nested_table` | 드문 경우를 Jev가 놓치거나 지어내는지 본다 | 쉬움 |
| `table_flattened_to_lines` | 표가 일반 줄로 풀리면 표 규칙에 안 걸려 mini에 남는다 | 약한 근사만 |
| `blank_cells_in_table` | 마크다운에서 병합은 빈 칸·반복 글로 나타난다 | 근사 |

비교와 가설은 `ANALYSIS.md`에 있다.

## 파일

| 파일 | 역할 |
|---|---|
| `questions.py` | 질문 후보와 이유 |
| `rules.py` | 같은 질문을 규칙으로 계산(`frozen.py`에 고정한 실험 당시 `_TABLE`, `_MERGED_CELL`을 씀) |
| `common.py` | 쪽 선택(dev 목록에서 표 있는 쪽·없는 쪽 반반, seed 고정)과 저장 위치 |
| `collect_jev.py` | 질문을 Jev에 보내 확률을 모은다. `--run`이 있을 때만 호출 |
| `compare_rules.py` | 규칙 값을 계산해 저장하고, Jev 답이 있으면 일치율 표를 만든다. 무료 |
| `test_rules.py` | 규칙 함수의 작은 확인 |
| `simulate.py` | 저장된 점수와 Jev 답으로 판단 규칙을 시뮬레이션(세 조건 확인, 무료) |
| `ROUNDS.md` | 라운드별 질문, 보낸 쪽 수, 점수, 비용, 무작위 대비 기록 |
| `results/` | `rules.json`, `agreement.md`, `jev/<모드>/<모델>/<문서>.json`(Jev 답 저장본) |

저장본은 `data/cache/jev`처럼 쪽마다 한 파일이다. 질문 내용이 바뀌면(digest) 그 질문만 다시 보낸다. 기존 `src/`는 고치지 않았다.

## 실행

```bash
# 무료: 규칙 값 계산과 테스트 (Jev 답이 있으면 일치율도)
uv run python experiments/2026-12-16-jev-table-structure/compare_rules.py
uv run pytest experiments/2026-12-16-jev-table-structure

# 무료: 보낼 요청 수와 예상 비용만 보기 (--run 없음)
uv run python experiments/2026-12-16-jev-table-structure/collect_jev.py --mode all
```

**유료(직접 실행하지 않았다).** `.env`의 `JEV_API_KEY`가 필요하다. 처음엔 20쪽만 한다.

```bash
# 1단계: 글만 보낸다 (mini, r-1 각 20쪽 = 40건)
uv run python experiments/2026-12-16-jev-table-structure/collect_jev.py --mode text --run

# 2단계: 글 + 쪽 이미지 (40건). 헤더 TypeSafe-Danger-Zone-Images를 붙인다
uv run python experiments/2026-12-16-jev-table-structure/collect_jev.py --mode text+image --run

# 끝나면 일치율 표
uv run python experiments/2026-12-16-jev-table-structure/compare_rules.py
```

## 예상 비용

Jev는 입력 토큰만 과금한다(1백만 토큰당 $0.042). 아래는 `--run` 없이 낸 거친 예상이며 **실제 usage와 다를 수 있다.**

| 실행 | 요청 | 예상 입력 | 예상 비용 |
|---|---|---|---|
| `--mode text` | 40건 | 약 46만 토큰 | 약 $0.02 |
| `--mode text+image` | 40건 | 약 118만 토큰 | 약 $0.05 |

가정 두 가지는 근거가 약하다.

- (2026-12-16 실측으로 정정) 쪽 글과 이미지는 질문 수와 무관하게 요청당 한 번만 세어진다. 질문 6~10개, 이미지 포함 요청 하나가 약 5,000토큰(쪽당 약 $0.00022)이었다. 아래 표는 처음 가정(질문 수만큼 곱함)이라 실제보다 크다.
- 이미지 한 장은 3,000토큰으로 가정했다. 실측으로는 약 4,000토큰 안팎으로 보인다(문서에 계산식 없음).

둘 다 맞아도 두 실행을 합쳐 약 $0.07 이하다. 첫 실행 뒤 `results/jev/*/*/*.json`의 `input_tokens`로 예상을 고친다.

## 확인한 것과 못 한 것

- 확인: 규칙 20쪽 실행, `test_rules.py` 5개 통과, `ruff` 통과, `--run` 없는 dry-run, 쪽 20개의 PDF가 모두 있음.
- 2차에서 확인: 이미지 요청 동작(세로 1568px 초과 쪽은 HTTP 400 "Invalid image dimensions", 세로에 맞춰 줄여 해결), 쪽당 입력 토큰. 못 함: 규칙과 Jev의 일치율 표(`compare_rules.py`)는 새 질문으로 다시 만들지 않았다.
- Jev 이미지 입력은 문서가 "프로토타입용, 형식과 한도가 바뀔 수 있다"고 적었다(2026-12-16 확인).

## frozen.py의 출처

`frozen.py`는 실험 당시 `src/parser_router`의 값을 글자 그대로 복사해 고정한 것이다. 이후 src가 바뀌어도 이 실험은 영향을 받지 않는다.

- 복사한 기준 commit: `87437e53286639e4942c891453feade848af2925` (2026-12-19, 복사한 파일은 모두 이 commit과 같았다)
- 복사한 원본: `decider.py`(`_TABLE`, `_MERGED_CELL`), `jev.py`(`URL`, `MODEL`, `MAX_TEXT_CHARS`), `pricing.py`(`jev_cost`), `cli.py`(`load_api_key(s)`), `errors.py`(`RouterError`)
- 문제가 생기면 `git diff 87437e5 -- src/parser_router/<파일>`로 그 뒤 src가 어떻게 바뀌었는지 비교한다.

## 참고

- `results/agreement.md`: 커밋돼 있던 표는 쪽 5개 기준의 옛 값이었다. 저장된 Jev 답(20쪽)으로 `compare_rules.py`를 다시 돌려 갱신했다. 이 값은 이 실험의 결과를 바꾸지 않는다.
- `frozen.py`로 바꾼 뒤 `compare_rules.py`, `simulate.py`, `pytest`, `collect_jev.py`(`--run` 없이)의 출력은 바꾸기 전과 같았다.
- `rules.py`의 표 정규식과 병합 칸 정규식은 `frozen.py`의 것을 쓴다. 현재 src와 다를 수 있다.

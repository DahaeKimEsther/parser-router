# 표 점수로 보는 mini → r-1 라우터 (2026-12-16)

계획과 결과는 `PLAN.md`에 있다. 이 파일은 폴더 구성과 `frozen.py`의 출처만 적는다.

## 파일

- `baseline.py`: 쪽 집합별 mini·r-1 점수와 비용, 기준선, 병합 칸 규칙이 보내는 쪽(무료)
- `collect_jev.py`: dev 쪽을 Jev에 보내 확률을 모은다(유료, `--run`을 줄 때만 호출)
- `frozen.py`: 실험 당시 src의 값을 고정한 것

## frozen.py의 출처

`frozen.py`는 실험 당시 `src/parser_router`의 값을 글자 그대로 복사해 고정한 것이다. 이후 src가 바뀌어도 이 실험은 영향을 받지 않는다.

- 복사한 기준 commit: `87437e53286639e4942c891453feade848af2925` (2026-12-19, 복사한 파일은 모두 이 commit과 같았다)
- 복사한 원본: `decider.py`(`_MERGED_CELL`), `jev.py`(`URL`, `MODEL`, `MAX_TEXT_CHARS`), `pricing.py`(`jev_cost`), `cli.py`(`load_api_key(s)`), `errors.py`(`RouterError`)
- 문제가 생기면 `git diff 87437e5 -- src/parser_router/<파일>`로 그 뒤 src가 어떻게 바뀌었는지 비교한다.

## 참고

- 이 폴더에는 원래 README가 없었다(`PLAN.md`만 있었다). `frozen.py`를 두면서 이 파일을 만들었다.
- `frozen.py`로 바꾼 뒤 `baseline.py`와 `collect_jev.py`(`--run` 없이)의 출력은 바꾸기 전과 같았다.

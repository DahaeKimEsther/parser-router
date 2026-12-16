# web

parser-router 평가 결과를 보는 화면. 구상은 `../docs/frontend.md`를 본다.

화면은 파이프라인 코드(`../src/`)를 쓰지 않고 `../data/output/eval/`의 `runs.json`(실행 목록)과 실행 폴더 `runs/<id>/`의 `summary.json`, `pages.json`, `pages/<id>.png`만 읽는다. 형식은 `../docs/output-format.md`(pipeline 탭 작성)를 따른다. 가짜 데이터(`public/sample/`, 같은 구조로 실행 2개)를 쓸 때는 화면 위쪽에 "가짜 데이터"가 표시된다.

화면 위쪽 드롭다운에서 실행 하나를 고르면 세 화면이 모두 그 실행의 데이터로 바뀐다. 데이터셋마다 정답 기준이 달라 실행끼리 점수를 한 표에 섞지 않는다. runs.json이 없으면 빈 상태와 안내를 보여 준다.

## 실행

```bash
npm install
npm run dev          # 가짜 데이터로 개발 서버. 다른 기기에서 열려면 npm run dev -- --host
npm run dev:eval     # 실제 결과(../data/output/eval/)를 /eval/ 주소로 읽는 개발 서버
npm test             # 그룹 나누기, 실행 고르기, 주소 로직 테스트
npm run build        # 타입 검사 + 빌드
npm run sample       # 가짜 데이터 다시 만들기 (public/sample/)
```

## 화면

고른 실행은 해시 앞 쿼리 `?run=<id>`에 남는다(예: `/?run=doclaynet-test-100#/pages?group=all`). 없거나 목록에 없는 id면 `parsebench-layout` 실행, 그것도 없으면 첫 실행을 고르고, 히스토리를 늘리지 않고 주소에도 그 `?run=`을 남긴다. runs.json에서 `path`가 `runs/<id>`가 아닌 실행과, 실행 파일 안의 `..`·절대 경로는 쓰지 않는다. 페이지 상세에서 실행을 바꾸면 페이지 목록으로 간다.

요약 화면의 정보 항목 옆 (?)는 마우스를 올리거나, 키보드 초점을 옮기거나, 누르면 설명을 보인다(문구는 `src/help.ts`).

| 주소 | 화면 |
|---|---|
| `#/` | 요약표: 데이터셋·정답 메모 + 전략별 비용·정답률 (summary.json 값을 그대로 표시) |
| `#/pages?group=<그룹>` | 페이지 목록. 그룹: `all`, 라우터가 보낸 단계(`routed-mini`, `routed-r1`, `routed-llama`), 점수 차(`l2-higher`, `similar`, `l2-lower`, `no-score`), `l1-but-l2-higher` |
| `#/page/<id>` | 페이지 상세: 원본 페이지 + 정답 영역 · level 1 .md · level 2 .md (· level 3 .md) |

모델은 단계로 부른다: level 1 = r-1-mini, level 2 = r-1, level 3 = LlamaParse. 단계는 가격이 오르는 순서이며 품질 순서가 아니다. oracle은 summary.json·pages.json에 남아 있어도 화면에 보이지 않는다(2026-12-16). 목록의 점수 차 그룹은 level 2 점수 − level 1 점수로 가르고, 절댓값이 0.01 미만이면 비슷함이다(2026-12-16에 0.001에서 올림). "level 1을 골랐는데 level 2가 더 높음"이 예전의 "라우터가 놓친 쪽"이다.

페이지 상세는 라우터의 선택과 관계없이 모든 쪽에서 level 1과 level 2를 비교한다(시안 E). level 3 결과가 있는 쪽은 세 번째 칸으로 붙이고 상자를 그리지만, 글자·상자 차이 표시는 level 1과 2 사이만 한다. 위쪽 요약 줄에 상자 차이(합침·종류 다름·한쪽에만 있음) 칩과 글자 차이 수를 보이고, 처음 열면 첫 글자 차이로 스크롤한다. 빈 줄만 다른 것은 차이로 세지 않는다. 모델 상자는 pages.json의 `results.<모델>.boxes`(`[{label, bbox, text}]`)가 있을 때만 그리고, 없으면 글자만 비교한다. 비교 규칙은 `src/compare.ts`에 있다.

페이지 이름은 pages.json의 `title`(예: `IBM-i-s5445349.pdf · 원본 122쪽`)이 있으면 그것을 보이고 `doc`은 작은 글씨로 같이 둔다(목록은 앞 28자만, 마우스를 올리면 전체). `title`이 null이거나 키가 없는 옛 파일이면 예전처럼 `doc · <page>쪽`을 보인다. 주소와 이미지 파일 이름은 계속 `id`를 쓴다.

## 확인하지 않은 것

- 실제 결과(514쪽)는 개발 서버가 `/eval/`로 내보내는 것까지 확인했다(2026-12-08). 브라우저에서 bbox가 맞게 겹치는지는 아직 눈으로 보지 않았다.
- 실행 드롭다운(2026-12-09)은 테스트와 개발 서버 응답(가짜 runs.json·실행 폴더 파일, `/eval/runs.json` 없을 때 404)까지 확인했다. 브라우저 화면은 눈으로 보지 않았다.
- `/eval/` 서빙은 개발 서버에서만 동작한다. `npm run build` 결과물에는 실제 데이터가 들어가지 않는다.

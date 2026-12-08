# web

parser-router 평가 결과를 보는 화면. 구상은 `../docs/frontend.md`를 본다.

화면은 파이프라인 코드(`../src/`)를 쓰지 않고 `../data/output/eval/`의 `summary.json`, `pages.json`, `pages/<id>.png`만 읽는다. 형식은 `../docs/output-format.md`(pipeline 탭 작성)를 따른다. 가짜 데이터(`public/sample/`)를 쓸 때는 화면 위쪽에 "가짜 데이터"가 표시된다.

## 실행

```bash
npm install
npm run dev          # 가짜 데이터로 개발 서버. 다른 기기에서 열려면 npm run dev -- --host
npm run dev:eval     # 실제 결과(../data/output/eval/)를 /eval/ 주소로 읽는 개발 서버
npm test             # 그룹 나누기 로직 테스트
npm run build        # 타입 검사 + 빌드
npm run sample       # 가짜 데이터 다시 만들기 (public/sample/)
```

## 화면

| 주소 | 화면 |
|---|---|
| `#/` | 요약표: 전략별 비용·정답률 (summary.json 값을 그대로 표시) |
| `#/pages?group=all\|routed-mini\|routed-r1\|missed` | 페이지 목록 |
| `#/page/<id>` | 페이지 상세: 원본 페이지 + 정답 영역 · r-1-mini .md · r-1 .md |

## 확인하지 않은 것

- 실제 결과(514쪽)는 개발 서버가 `/eval/`로 내보내는 것까지 확인했다(2026-12-08). 브라우저에서 bbox가 맞게 겹치는지는 아직 눈으로 보지 않았다.
- `/eval/` 서빙은 개발 서버에서만 동작한다. `npm run build` 결과물에는 실제 데이터가 들어가지 않는다.

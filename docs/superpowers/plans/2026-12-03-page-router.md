# 구현 계획: 페이지 파서 라우터

설계: `docs/superpowers/specs/2026-12-03-page-router-design.md`
실행: 한 세션에서 테스트 먼저 작성, 마지막에 claude와 codex가 `spec-review`로 검토. 커밋은 요청 시에만.

## 제약
- Python 3.12+, uv. 의존성은 `liteparse`(신호 추출)만. HTTP는 표준 라이브러리.
- 테스트는 실제 API를 호출하지 않는다.

## 작업
| 파일 | 책임 | 인터페이스 |
|---|---|---|
| `errors.py` | 사용자에게 보여 줄 오류 | `RouterError` |
| `signals.py` | LiteParse 신호 추출 | `page_signals(pdf, page) -> dict` |
| `decider.py` | 규칙 결정기 | `decide(signals) -> Decision(model, reasons)` |
| `reducto.py` | 업로드, 파싱, `.md` 추출 | `parse_page(pdf, page, model, api_key) -> str` |
| `pipeline.py` | 연결, 저장, 기록 | `run(pdf, page, out_dir, signals, decider, parser) -> Path` |
| `cli.py` | `parser-router <PDF> --page N [--out 폴더]` | 오류는 종료 코드 2 |

## 검토 때 볼 입력
- 범위를 벗어난 페이지: 업로드 전에 실패
- API 키 없음: 업로드 전에 안내 후 실패
- 큰 응답(`result.type == "url"`): URL을 받아 읽되 인증 헤더는 보내지 않음
- 빈 결과: 빈 `.md`를 만들지 않고 실패
- HTTP 오류·네트워크 오류: 스택 대신 메시지

## 변경 (2026-12-03)
`signals.py`와 LiteParse를 제거했다. `decide(pdf, page) -> Decision`은 항상 `r-1-mini`이고, 입력 검사는 `pipeline.py`가 한다. 위 표의 해당 항목은 이 내용으로 대체한다.

## 변경 (2026-12-04)
- 실행 의존성은 `pypdf` 하나다. `pages.py`의 `extract_page(pdf, page) -> bytes`가 요청한 페이지만 잘라낸다(링크 주석 제거, 1쪽 문서는 원본 그대로).
- `reducto.py`는 `parse_page(page_pdf: bytes, model, api_key) -> str`로 바뀌었다.
- `decider.py`에 `review(markdown) -> Decision | None`을 더했다. `r-1-mini` 결과에 표가 있으면 `r-1`로 다시 파싱한다.
- `pipeline.py`는 `run(pdf, page, out_dir, api_key, decider, parser, reviewer) -> Path`이고, 결과 이름은 `<이름>-<해시>-p<페이지>.md`다.
- 테스트 입력은 `tests/samples.py`가 parser-assess의 실제 PDF에서 가져온다(`conftest.py`는 없다).

현재 구조는 이 문서가 아니라 코드와 설계 문서를 기준으로 본다.

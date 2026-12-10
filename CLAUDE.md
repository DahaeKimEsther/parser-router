# CLAUDE.md

**parser-router** - PDF 페이지마다 파서를 골라 `.md`로 만드는 파이프라인.

## 규칙

- 응답, 코드 주석, 커밋 메시지, 문서는 한국어로 쓴다. 변수명과 함수명은 영어로 쓴다.
- 작업 전에 `docs/intent/page-router.md`와 `docs/superpowers/specs/`의 설계를 읽는다.
- 코드를 쓰거나 고치기 전에 `karpathy-guidelines` 스킬을 불러 그 원칙을 따른다.
- API 키 등 비밀 값과 개인 경로는 커밋하지 않는다. 키는 `.env`에 둔다.
- 유료 API를 호출하는 스크립트는 직접 실행하지 않고 실행 명령만 안내한다.
- 커밋은 요청할 때만 한다.

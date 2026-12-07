# parser-router

PDF 한 페이지를 Reducto로 파싱해 `.md`로 저장한다. 먼저 `r-1-mini`로 파싱하고, 결과에 표가 있으면 `r-1`로 다시 파싱한다.

## 설치와 실행

```bash
cp .env.example .env                           # REDUCTO_API_KEY 값을 채운다
uv sync
uv run parser-router <PDF> --page 1            # 결과: data/output/<이름>-<해시>-p1.md, .json
uv run pytest                                  # 실제 API를 호출하지 않는다. ../parser-assess의 PDF가 없으면 일부를 건너뛴다
```

## 주의

- 실행하면 **Reducto 유료 API**를 호출한다. `.env`에 `REDUCTO_API_KEY=...`를 둔다(`.env.example` 참고).
- 요청한 페이지만 잘라 업로드한다. 다만 페이지끼리 리소스를 공유하는 PDF는 다른 페이지의 데이터가 남을 수 있으므로 올려도 되는 문서만 쓴다.
- 표가 있는 페이지는 두 번 과금된다(`r-1-mini`와 `r-1`).
- 실제 API 연동은 `r-1-mini` 1쪽만 확인했다(2026-12-03, 업로드 방식 변경 전).

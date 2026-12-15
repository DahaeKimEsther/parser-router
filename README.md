# parser-router

PDF 한 페이지를 파싱해 `.md`로 저장한다. 먼저 Reducto `r-1-mini`로 파싱하고, 그 결과에 따라 고른다.

- 차트가 있으면 LlamaParse Agentic Plus로 다시 파싱한다. 그림이 있는 쪽만 Jev에게 차트인지 묻는다.
- 차트 없이 병합 칸이 있는 표가 있으면 `r-1`로 다시 파싱한다.
- 그 밖에는 `r-1-mini` 결과를 그대로 쓴다.

## 설치와 실행

```bash
cp .env.example .env                           # 키 세 개를 채운다
uv sync
uv run parser-router <PDF> --page 1            # 결과: data/output/<이름>-<해시>-p1.md, .json
uv run pytest                                  # 실제 API를 호출하지 않는다. ../parser-assess의 PDF가 없으면 일부를 건너뛴다
```

## 주의

- 실행하면 **유료 API**(Reducto, Jev, LlamaParse)를 호출한다. `.env`에 `REDUCTO_API_KEY`, `JEV_API_KEY`, `LLAMA_CLOUD_API_KEY`를 둔다(`.env.example` 참고). 세 키 중 하나라도 없으면 그림이나 차트가 있는지와 상관없이 어떤 유료 호출도 하기 전에 없는 키를 알리고 끝난다. `parser-router-eval collect-charts`도 `JEV_API_KEY`와 `LLAMA_CLOUD_API_KEY`를 먼저 확인한다.
- Jev 요청이 실패하면 멈추지 않고 차트가 아닌 것으로 보고 표 규칙을 적용한다. 터미널(stderr)에 경고 한 줄을 띄우고 기록 `.json`의 `judge.error`에 오류 메시지를 남긴다. 실패한 판정 비용은 더하지 않는다.
- LlamaParse 작업을 만든 뒤 실패하면 기록 `.json`의 `unfinished_job`에 작업 ID와 예상 비용이 남는다(합계 `cost_usd`에는 넣지 않는다). 같은 명령을 다시 실행해 차트로 판정되면 새 작업을 만들지 않고 그 작업을 조회한다(`r-1-mini` 파싱과 Jev 판정은 다시 과금된다). 다시 실행할 때 Jev 판정이 실패하면 조회하지 않고 작업 ID만 남겨 둔다.
- Jev에는 글만, LlamaParse에는 잘라낸 페이지 PDF를 보낸다.
- 요청한 페이지만 잘라 업로드한다. 다만 페이지끼리 리소스를 공유하는 PDF는 다른 페이지의 데이터가 남을 수 있으므로 올려도 되는 문서만 쓴다.
- 다시 파싱하는 페이지는 두 번 과금된다(`r-1-mini`와 `r-1` 또는 LlamaParse).
- 평가에서 LlamaParse로 보낸 쪽은 `uv run parser-router-eval score --model llamaparse-agentic-plus`로 따로 채점한다. parse-bench가 `llama-cloud` 패키지와 함께 설치돼 있어야 하며, 없으면 점수가 하나도 나오지 않아 오류로 끝난다. `score`는 채점 전에 그 모델의 옛 점수 파일을 지우므로, 패키지를 설치하고 다시 채점한다(무료).
- 실제 API 연동은 `r-1-mini` 1쪽만 확인했다(2026-12-03, 업로드 방식 변경 전). Jev와 LlamaParse는 가짜 응답으로만 시험했다.

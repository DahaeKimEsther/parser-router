# parser-router

PDF 페이지마다 파서를 골라 `.md`로 만드는 파이프라인과, "싼 파서로 충분한 쪽"을 가려내는 규칙을 샘플에서 찾는 도구다. 목적은 라우팅 효과 검증이다: 비싼 파서(`r-1`)만 쓸 때보다 비용은 줄고 점수 하락은 작은지 직접 잰다. 의도와 설계는 `docs/intent/page-router.md`, `docs/superpowers/specs/`를 본다.

만들어 둔 것은 네 부분이다.

- **파이프라인(CLI):** 한 쪽을 Reducto `r-1-mini`로 먼저 파싱하고 그 결과로 다시 파싱할 파서를 고른다.
  - 차트가 있으면 LlamaParse Agentic Plus로 다시 파싱한다. 그림이 있는 쪽만 Jev에게 차트인지 묻는다.
  - 차트 없이 병합 칸이 있는 표가 있으면 `r-1`로 다시 파싱한다.
  - 그 밖에는 `r-1-mini` 결과를 그대로 쓴다.
- **규칙 찾기(엔진 모듈):** 샘플 쪽을 두 파서로 파싱하고 Jev 질문 확률을 모은 뒤(`sampling.py`), 허용 오차 안에서 비싼 파서로 보내는 쪽이 가장 적은 규칙을 찾는다(`rule_search.py`). 못 찾으면 Haiku 5.5로 질문을 더해 반복한다(`question_loop.py`). 명령줄 입구는 아직 없다.
- **평가(`parser-router-eval`)와 화면(`web/`):** 데이터셋의 쪽으로 전략별 비용과 점수를 재고 화면에서 본다.
- **서버(`server/`):** 규칙 찾기를 웹 요청으로 부르는 FastAPI 입구. 기본 서버는 항상 진짜 엔진이다. 화면 개발용 모의 서버는 따로 있다(`docs/server.md`).

## 폴더 지도

```
parser-router/
├── src/parser_router/        파이썬 패키지(엔진과 서버가 한 패키지)
│   ├── cli.py, pipeline.py, decider.py   한 쪽을 파싱해 .md로 저장(위의 CLI)
│   ├── parsers.py, reducto.py, llamaparse.py, jev.py, pages.py, pricing.py   파서 호출·쪽 자르기·비용
│   ├── sampling.py, rule_search.py, question_loop.py, questions.py, rules.py   샘플 모으기와 Jev 규칙 찾기
│   ├── eval/                 평가(parser-router-eval)
│   └── server/               백엔드 서버(FastAPI, 기본은 진짜 엔진, 모의 서버 별도). 설명: docs/server.md
├── web/                      평가 결과 화면(TypeScript, Vite). 파이썬이 아니라 따로 둔다
├── tests/                    pytest. tests/server/는 서버, tests/eval/은 평가
├── experiments/              실험별 폴더(날짜-이름). 개관은 experiments/README.md
├── docker/                   Dockerfile(server), web.Dockerfile, nginx.conf, docker-compose.yml (.dockerignore만 루트)
├── docs/                     의도(intent/), 설계(superpowers/specs/), 출력 형식, 서버 명세와 설명
├── scripts/                  실행 스크립트(demo.sh, dev.sh, smoke-mock.sh), 평가 보조(run-eval.sh)
├── samples/                  평가용 쪽 목록
└── data/                     실행 결과와 캐시(git에 올리지 않음)
```

## 설치와 실행

```bash
cp .env.example .env                           # 키 세 개를 채운다
uv sync                                        # 엔진, 서버, 테스트 의존성. 평가는 --extra eval을 더한다
uv run pytest                                  # 실제 API를 호출하지 않는다. ../parser-assess의 PDF가 없으면 일부를 건너뛴다
```

**파이프라인(유료):** `uv run parser-router <PDF> --page 1` → `data/output/<이름>-<해시>-p1.md`, `.json`

**평가:** `uv run parser-router-eval <prepare|sample|collect|collect-charts|score|report|render>`. `collect`와 `collect-charts`는 유료다(`collect --from-public`은 무료). 한 벌을 순서대로 돌리는 `scripts/run-eval.sh <데이터셋> <페이지 목록 파일>`이 있다. 결과는 `data/output/eval/`에 쓰고, 형식은 `docs/output-format.md`를 본다.

**화면:** `cd web && npm install && npm run dev`. 자세한 내용은 `web/README.md`.

**서버와 화면:** 기본 서버는 항상 진짜 엔진이라 작업을 시작하면 유료 호출이 나간다(`.env`에 API 키 4개가 필요하고, 계정 한도 안에서 쓴다). 유료 호출 없이 화면만 만지려면 모의 서버(`scripts/dev-mock.sh`)를 쓴다.

```bash
cp .env.example .env                  # 처음 한 번. PARSER_ROUTER_ACCESS_CODE를 비워 두면 실행할 때 임의 코드를 한 번 보여 준다
scripts/demo.sh                       # docker로 server + web을 띄운다(진짜 엔진, y/N 확인) → http://localhost:8080/#/rule
scripts/demo.sh stop                  # 끄기 (logs: 로그 보기)
scripts/dev.sh                        # docker 없이 개발용: 서버(8000) + 화면(5173)을 같이 띄운다(진짜 엔진, y/N 확인)
scripts/dev-mock.sh                   # 유료 호출 없는 모의 서버(8001, 키 불필요) + 화면(5174). dev.sh와 동시에 띄울 수 있다
scripts/smoke-mock.sh                      # 떠 있는 모의 서버(기본 http://localhost:8001)를 올리기→작업→지우기까지 한 번 건드려 본다. mock이 아니면 요청 없이 멈춘다
scripts/eval.sh                       # 벤치마크 평가 화면만 띄우고 브라우저로 /#/eval을 연다(API 서버 없음, 요금 없음)
```

모의 서버의 결과는 가짜이고 요금·차감이 없으며 저장 폴더는 `data/server-mock`이다(진짜 `data/server`와 섞이지 않는다). 직접 부르려면 `PARSER_ROUTER_ACCESS_CODE=<접속 코드> uv run python -m parser_router.server`(포트 8000, 항상 진짜 엔진) 또는 `docker compose --env-file .env -f docker/docker-compose.yml up --build`. 모의 서버는 `PARSER_ROUTER_ACCESS_CODE=<접속 코드> uv run --extra server python -m parser_router.server.mock_server`(포트 8001).

## 주의

- 실행하면 **유료 API**(Reducto, Jev, LlamaParse)를 호출한다. `.env`에 `REDUCTO_API_KEY`, `JEV_API_KEY`, `LLAMA_CLOUD_API_KEY`를 둔다(`.env.example` 참고). 세 키 중 하나라도 없으면 그림이나 차트가 있는지와 상관없이 어떤 유료 호출도 하기 전에 없는 키를 알리고 끝난다. `parser-router-eval collect-charts`도 `JEV_API_KEY`와 `LLAMA_CLOUD_API_KEY`를 먼저 확인한다.
- Jev 요청이 실패하면 멈추지 않고 차트가 아닌 것으로 보고 표 규칙을 적용한다. 터미널(stderr)에 경고 한 줄을 띄우고 기록 `.json`의 `judge.error`에 오류 메시지를 남긴다. 실패한 판정 비용은 더하지 않는다.
- LlamaParse 작업을 만든 뒤 실패하면 기록 `.json`의 `unfinished_job`에 작업 ID와 예상 비용이 남는다(합계 `cost_usd`에는 넣지 않는다). 같은 명령을 다시 실행해 차트로 판정되면 새 작업을 만들지 않고 그 작업을 조회한다(`r-1-mini` 파싱과 Jev 판정은 다시 과금된다). 다시 실행할 때 Jev 판정이 실패하면 조회하지 않고 작업 ID만 남겨 둔다.
- Jev에는 글만, LlamaParse에는 잘라낸 페이지 PDF를 보낸다.
- 요청한 페이지만 잘라 업로드한다. 다만 페이지끼리 리소스를 공유하는 PDF는 다른 페이지의 데이터가 남을 수 있으므로 올려도 되는 문서만 쓴다.
- 다시 파싱하는 페이지는 두 번 과금된다(`r-1-mini`와 `r-1` 또는 LlamaParse).
- 평가에서 LlamaParse로 보낸 쪽은 `uv run parser-router-eval score --model llamaparse-agentic-plus`로 따로 채점한다. parse-bench가 `llama-cloud` 패키지와 함께 설치돼 있어야 하며, 없으면 점수가 하나도 나오지 않아 오류로 끝난다. `score`는 채점 전에 그 모델의 옛 점수 파일을 지우므로, 패키지를 설치하고 다시 채점한다(무료).
- 실제 API로 확인한 범위는 이 문서에 정리하지 못했다. `r-1-mini` 1쪽 연동은 2026-12-03에 확인했다. Jev는 `experiments/2026-12-16-jev-table-structure/`에서 실제로 호출한 기록이 있다. 그 밖의 연동을 어디까지 직접 확인했는지는 아직 적지 않았다.

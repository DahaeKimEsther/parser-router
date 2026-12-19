# 백엔드 서버 (골격)

작성: 2026-12-19. 명세는 `2026-12-19-backend-api-spec.html`. 엔진은 두 가지다. **가짜 엔진**(`FakeEngine`, 기본)은 미리 정한 결과를 돌려주고 유료 API를 부르지 않는다. **진짜 엔진**(`RealEngine`)은 `question_loop.search_rule`을 불러 유료 API를 쓴다.

## 실행

```bash
# 한 줄(권장): scripts/demo.sh  (docker, http://localhost:8080/#/rule) · scripts/demo.sh stop · scripts/demo.sh logs
# 개발용(docker 없이 서버 8000 + 화면 5173): scripts/dev.sh · 떠 있는 서버 점검(가짜 엔진 전용): scripts/smoke.sh [주소]
# 처음 한 번 `cp .env.example .env`. PARSER_ROUTER_ACCESS_CODE가 비어 있으면 demo.sh/dev.sh가 임의 코드를 만들어 한 번만 보여 준다(파일에 저장하지 않는다).

# 로컬
PARSER_ROUTER_ACCESS_CODE=<접속 코드> uv run --extra server python -m parser_router.server   # 기본 포트 8000

# Docker: 서비스 둘(server, web)이 같이 뜬다
export PARSER_ROUTER_ACCESS_CODE=<접속 코드>
docker compose -f docker/docker-compose.yml up --build      # http://localhost:8080/
```

- **서비스 둘.** `server`(FastAPI)는 밖으로 포트를 열지 않고 `expose 8000`만 한다. `web`(nginx)이 화면 파일을 내보내고 `/api/`를 `http://server:8000`으로 넘긴다. 사용자는 `web` 포트 하나만 연다(`WEB_PORT`, 기본 `8080`). `web`은 `server`가 healthy일 때 시작한다(접속 코드가 필요해 요청으로는 확인할 수 없어 healthcheck는 8000번 포트 연결만 본다).
- **로그가 나뉜다.** `docker compose logs server`는 API 로그(KST, 작업 번호 앞 8자), `docker compose logs web`은 nginx 접속 기록이다. 접속 기록 형식은 `시각(KST) - access - IP - "메서드 경로" 상태 바이트 시간`이고, 요청 헤더(`X-Access-Code`, 키)·본문·쿼리 문자열은 찍지 않으며 경로의 작업·업로드 번호는 앞 8자만 남긴다. 로그 보관은 `server` 10MB × 10개, `web` 10MB × 3개(`json-file`).
- **업로드 크기.** nginx 기본 1MB 제한은 PDF 한 개도 막는다. `docker/nginx.conf`의 `client_max_body_size`를 200MB로 두었다(서버는 파일당 50MB를 검사하고 한 요청에 파일 여러 개를 받는다). 파일별 상한 검사는 서버가 한다.
- 로컬 개발(`npm run dev`)은 Vite 개발 서버가 `/api`를 `127.0.0.1:8000`으로 넘긴다(`web/vite.config.ts`).

- 환경 변수: `PARSER_ROUTER_ACCESS_CODE`(필수. 없으면 서버가 뜨지 않는다), `PARSER_ROUTER_DATA_DIR`(올린 PDF와 작업 저장 폴더, 기본 `data/server`), `HOST`, `PORT`, `PARSER_ROUTER_ENGINE`(`fake` 또는 `real`, 기본 `fake`. 실수로 유료 호출이 나가지 않게 `real`은 일부러 골라야 한다. 그 밖의 값이면 서버가 뜨지 않는다).
- 모든 요청에 헤더 `X-Access-Code`가 필요하다.
- `GET /api/parsers` 응답 최상위의 `engine`(`fake` 또는 `real`)으로 화면이 가짜 엔진인지 알 수 있다. 값은 설정이 아니라 실제로 쓰는 엔진 객체의 `kind`다.

## 구조 (`src/parser_router/server/`)

| 파일 | 역할 |
|---|---|
| `config.py` | 제한값(최대 50쪽, 파일당 50MB, 동시 작업 2개, 폴링 2~3초)과 환경 변수 설정 |
| `engine.py` | 엔진 입구 `SearchEngine`(Protocol: `estimate`, `search(…, on_progress, should_stop)`)과 `FakeEngine`·`RealEngine` |
| `store.py` | 작업 상태·이벤트 저장소 `JobStore`(메모리). 요청 처리 코드는 이 메서드로만 상태를 바꾼다 |
| `runner.py` | `ThreadSubmitter.submit`(작업 시작)과 `run_job`(한 작업의 실행) |
| `uploads.py` | 올린 PDF 보관 |
| `page_images.py` | 작업을 시작할 때 샘플 쪽을 그림(PNG, 긴 변 1200px)으로 만들어 작업 폴더에 `<page_id>.png`로 둔다(pypdfium2). 이미 있으면 건너뛰고(이어하기), 안 그려지는 쪽은 쪽 번호만 로그에 남기고 건너뛴다 |
| `pages_view.py` | 저장 폴더의 샘플 저장본으로 쪽 목록·상세·이미지 |
| `app.py` | 요청 13개 |
| `logs.py` | 로그 형식, KST, 키·번호 가리기 |

Docker 파일은 `docker/`에 모은다(`Dockerfile`: server, `web.Dockerfile`: 화면 빌드 후 nginx, `nginx.conf`, `docker-compose.yml`). `.dockerignore`만 빌드 컨텍스트인 저장소 루트에 둔다(이미지에 `.env` 등이 들어가지 않게 막는 허용 목록이다).

나중에 작업 큐로 바꿀 때는 `submit(fn)` 모양의 클래스와 `JobStore`와 같은 메서드를 가진 클래스를 갈아 끼운다.

## 정한 것과 이유

- **프로세스는 1개다(`uvicorn --workers` 금지).** 작업 상태와 이벤트가 서버 프로세스의 메모리에 있다. 프로세스가 둘이면 작업을 시작한 프로세스와 진행 상황을 묻는 프로세스가 달라 `404`가 난다. 동시 작업 상한도 프로세스마다 따로 세게 된다. 그래서 `docker-compose.yml`에도 `server` 서비스를 늘리지 말라고 적었다(`web`은 프로세스 상태가 없어 늘려도 된다).
- **동시 작업 2개, 넘치면 `429`가 아니라 `queued`.** 스레드 풀 크기가 2라 셋째 작업은 풀 대기열에서 기다린다. 대기 중에 중단하면 엔진을 부르지 않고 `stopped`가 된다.
- **저장 폴더는 작업마다 나눈다**(`<데이터>/jobs/<job_id>/`). 이유: `sampling.collect_samples`는 저장 파일 이름을 `<pdf 이름>-<해시 8자>-p<쪽>`으로 짓고, `rule_search.load_samples`는 폴더의 `*.json`을 **전부** 읽는다. 같은 업로드의 두 작업이 폴더를 같이 쓰면 (1) 같은 쪽을 고른 작업이 같은 파일을 동시에 쓰고, (2) 서로 다른 쪽을 고른 작업이 상대 쪽까지 규칙 찾기에 섞어 읽는다. 작업마다 폴더를 나누면 이 둘이 구조상 생기지 않고 409로 막는 코드도 필요 없다. 대가: 같은 쪽을 다른 작업에서 다시 고르면 다시 파싱한다(비용). 이어하기는 같은 작업이라 폴더를 그대로 쓰므로 저장된 쪽을 건너뛴다.
- **올린 PDF는 `f0.pdf`처럼 이름 없이 저장한다.** 사용자 파일 이름은 `meta.json`에만 둔다. 엔진이 저장 파일 이름에 PDF 이름을 쓰므로, 이렇게 해야 쪽 번호(`page_id`)·주소·로그에 사용자 파일 이름이 퍼지지 않는다.
- **키**는 요청 본문에서 `Secrets`로 옮겨 작업 실행 함수에만 넘긴다. 저장소·파일·로그·응답·이벤트에 쓰지 않는다. 검증 오류 응답도 입력 값을 되돌려 주지 않는다. 엔진 오류 글은 키 값과 서버 경로를 지우고 사용자에게 보인다.

## 로그

- 표준 출력만 쓴다(Docker는 `json-file` 10MB × 10개 = 최대 100MB). 파일 핸들러는 없다.
- 형식: `시각 - 수준 - 스레드 이름 - job=작업번호앞8자 - [파일 : 함수() : 줄] - 메시지`. 시각은 서버 시간대와 상관없이 KST다. uvicorn 로그도 같은 형식이다.
- 로그에 쓰지 않는 것: 키, 접속 코드, 요청 본문, 문서 내용, 파일 이름, 작업·업로드 번호 전체. 번호와 키 모양 글은 Filter가 한 번 더 가린다. 예외는 종류만 남긴다(원인 글에 파일 이름이 들어 있을 수 있다).

## 시험

```bash
uv run pytest tests/server -q
```

## 진짜 엔진 연결 (`RealEngine`)

- 이벤트는 엔진이 내는 그대로(`page_start`, `page_done`, `iteration_*`, `questions_*`, `stopped`) 저장소에 쌓인다. `page_done.cost_usd`(그 쪽에 쓴 비용)는 `JobStore.add_event`가 `progress.spent_usd`에 더한다.
- 중단(`SearchResult.stopped`)은 `SearchStopped`로 바꿔 `stopped` 상태로 둔다. 결과는 만들지 않는다. 이어하면 같은 작업 폴더의 저장본을 건너뛴다.
- `RouterError`는 `failed`와, 키·서버 경로를 뺀 메시지로 둔다. 질문 만들기 오류는 엔진이 `stop_reason`에 담아 돌려주므로 `stop_reason`(과 `rule.reason`)의 키 값을 `save_result`로 쓰기 전에 가린다(임시 파일에도 키가 닿지 않는다).
- 결과 dict는 `question_loop.save_result`를 임시 폴더에 써서 읽은 값이다(`save_result`와 같은 모양). 작업 폴더에 `result.json`을 두면 `rule_search.load_samples`가 폴더의 `*.json`을 샘플로 읽어 이어하기가 깨지기 때문이다.
- 비용 확인(`confirm`)은 항상 통과시킨다. 사용자가 확인한 금액(`accepted_estimate_usd`)은 작업을 받을 때 한 번 검사하고, 반복마다 질문이 늘어 Jev 추정이 커지는 것은 다시 검사하지 않는다(`max_jev_usd`로만 막는다).
- `GET /api/jobs/{job_id}` 응답에는 화면이 이어하기·지우기에 쓰는 작업 설정(`upload_id`, `cheap`, `expensive`, `tolerance`, `max_iterations`)이 들어 있다. 키·접속 코드·파일 이름은 넣지 않는다.

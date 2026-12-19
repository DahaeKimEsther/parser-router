# 백엔드 서버 (골격)

작성: 2026-12-19. 명세는 `2026-12-19-backend-api-spec.md`. 안쪽 엔진은 아직 붙이지 않았고 **가짜 엔진**(`FakeEngine`)이 미리 정한 결과를 돌려준다. 유료 API를 부르지 않는다.

## 실행

```bash
# 로컬
PARSER_ROUTER_ACCESS_CODE=<접속 코드> uv run --extra server python -m parser_router.server   # 기본 포트 8000

# Docker
export PARSER_ROUTER_ACCESS_CODE=<접속 코드>
docker compose -f docker/docker-compose.yml up --build
```

- 환경 변수: `PARSER_ROUTER_ACCESS_CODE`(필수. 없으면 서버가 뜨지 않는다), `PARSER_ROUTER_DATA_DIR`(올린 PDF와 작업 저장 폴더, 기본 `data/server`), `HOST`, `PORT`.
- 모든 요청에 헤더 `X-Access-Code`가 필요하다.

## 구조 (`src/parser_router/server/`)

| 파일 | 역할 |
|---|---|
| `config.py` | 제한값(최대 50쪽, 파일당 50MB, 동시 작업 2개, 폴링 2~3초)과 환경 변수 설정 |
| `engine.py` | 엔진 입구 `SearchEngine`(Protocol: `estimate`, `search(…, on_progress, should_stop)`)과 `FakeEngine` |
| `store.py` | 작업 상태·이벤트 저장소 `JobStore`(메모리). 요청 처리 코드는 이 메서드로만 상태를 바꾼다 |
| `runner.py` | `ThreadSubmitter.submit`(작업 시작)과 `run_job`(한 작업의 실행) |
| `uploads.py` | 올린 PDF 보관 |
| `pages_view.py` | 저장 폴더의 샘플 저장본으로 쪽 목록·상세·이미지 |
| `app.py` | 요청 13개 |
| `logs.py` | 로그 형식, KST, 키·번호 가리기 |

Docker 파일은 `docker/`에 모은다(`Dockerfile`, `docker-compose.yml`). `.dockerignore`만 빌드 컨텍스트인 저장소 루트에 둔다(이미지에 `.env` 등이 들어가지 않게 막는 허용 목록이다).

나중에 작업 큐로 바꿀 때는 `submit(fn)` 모양의 클래스와 `JobStore`와 같은 메서드를 가진 클래스를 갈아 끼운다.

## 정한 것과 이유

- **프로세스는 1개다(`uvicorn --workers` 금지).** 작업 상태와 이벤트가 서버 프로세스의 메모리에 있다. 프로세스가 둘이면 작업을 시작한 프로세스와 진행 상황을 묻는 프로세스가 달라 `404`가 난다. 동시 작업 상한도 프로세스마다 따로 세게 된다. 그래서 `docker-compose.yml`에도 서비스를 늘리지 말라고 적었다.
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

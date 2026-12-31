# 백엔드 서버 (골격)

작성: 2026-12-19, 갱신: 2026-12-27(SQLite 저장소, 접속 코드별 계정과 한도, 서버 키, 모의 서버 분리). 명세는 `2026-12-19-backend-api-spec.html`. **기본 서버는 항상 진짜 엔진**(`RealEngine`)이다. `question_loop.search_rule`을 불러 유료 API를 쓰고, 설정으로 바꿀 수 없다(`PARSER_ROUTER_ENGINE`은 없다). 화면 개발용 **모의 서버**는 별도 진입점이다. `MockRunner`(`mock_runner.py`)가 미리 정한 결과를 돌려주고 유료 API를 부르지 않는다.

## 실행

```bash
# 한 줄(권장): scripts/demo.sh  (docker, http://localhost:8080/#/rule) · scripts/demo.sh stop · scripts/demo.sh logs
# 개발용(docker 없이 서버 8000 + 화면 5173, 진짜 엔진): scripts/dev.sh
# 유료 호출 없는 모의 서버 8001 + 화면 5174(dev.sh와 동시에 가능): scripts/dev-mock.sh · 모의 서버 점검: scripts/smoke-mock.sh [주소] (기본 http://localhost:8001)
# 처음 한 번 `cp .env.example .env`. PARSER_ROUTER_ACCESS_CODE가 비어 있으면 demo.sh/dev.sh/dev-mock.sh가 임의 코드를 만들어 한 번만 보여 준다(파일에 저장하지 않는다).

# 로컬
PARSER_ROUTER_ACCESS_CODE=<접속 코드> uv run --extra server python -m parser_router.server   # 기본 포트 8000

# Docker: 서비스 둘(server, web)이 같이 뜬다. 접속 코드와 API 키는 셸 환경 변수나 저장소 루트의 .env로 넘긴다(compose 파일에는 값이 없다)
export PARSER_ROUTER_ACCESS_CODE=<접속 코드>
docker compose -f docker/docker-compose.yml up --build      # http://localhost:8080/
```

- **서비스 둘.** `server`(FastAPI)는 밖으로 포트를 열지 않고 `expose 8000`만 한다. `web`(nginx)이 화면 파일을 내보내고 `/api/`를 `http://server:8000`으로 넘긴다. 사용자는 `web` 포트 하나만 연다(`WEB_PORT`, 기본 `8080`). `web`은 `server`가 healthy일 때 시작한다(접속 코드가 필요해 요청으로는 확인할 수 없어 healthcheck는 8000번 포트 연결만 본다).
- **로그가 나뉜다.** `docker compose logs server`는 API 로그(KST, 작업 번호 앞 8자), `docker compose logs web`은 nginx 접속 기록이다. 접속 기록 형식은 `시각(KST) - access - IP - "메서드 경로" 상태 바이트 시간`이고, 요청 헤더(`X-Access-Code`, 키)·본문·쿼리 문자열은 찍지 않으며 경로의 작업·업로드 번호는 앞 8자만 남긴다. 로그 보관은 `server` 10MB × 10개, `web` 10MB × 3개(`json-file`).
- **업로드 크기.** nginx 기본 1MB 제한은 PDF 한 개도 막는다. `docker/nginx.conf`의 `client_max_body_size`를 200MB로 두었다(서버는 파일당 50MB를 검사하고 한 요청에 파일 여러 개를 받는다). 파일별 상한 검사는 서버가 한다.
- 로컬 개발(`npm run dev`)은 Vite 개발 서버가 `/api`를 `127.0.0.1:8000`으로 넘긴다(`web/vite.config.ts`).

- 환경 변수: `PARSER_ROUTER_ACCESS_CODE`(필수. 없으면 서버가 뜨지 않는다. `default` 계정의 코드), `PARSER_ROUTER_DATA_DIR`(DB `app.db`, 올린 PDF, 작업 저장 폴더를 두는 곳, 기본 `data/server`), `HOST`, `PORT`. 엔진을 고르는 환경 변수는 없다(기본 서버는 항상 진짜 엔진).
- **서버 키**: 사용자는 API 키를 넣지 않는다. 서버가 환경 변수 `REDUCTO_API_KEY`, `LLAMA_CLOUD_API_KEY`, `JEV_API_KEY`, `ANTHROPIC_API_KEY`(없으면 현재 폴더의 `.env`)에서 읽는다. 요청 본문에 키를 담아 보내도 무시한다. Docker에서는 `docker-compose.yml`이 이 넷을 호스트의 환경 변수나 `.env`에서 받아 `server`에 넘긴다.
  - 필요한 키가 없으면 작업 시작·이어하기가 `503`(`server_keys_missing`)이다. 파서 비용을 쓰기 전에 거절하고, 작업은 만들지 않는다. 필요한 키는 고른 두 파서의 키와 `JEV_API_KEY`이고, 반복 횟수가 2 이상이면 질문 만들기용 `ANTHROPIC_API_KEY`도 필요하다. 빠진 키 이름은 서버 로그에만 남고 응답에는 없다. 모의 서버는 키를 읽지 않고 키 없이 돈다.
- 모든 요청에 헤더 `X-Access-Code`가 필요하다. 코드마다 계정이 하나이고 자기 업로드와 작업만 보인다(남의 것은 있는지도 알려 주지 않는 `404`).
- `GET /api/parsers` 응답 최상위의 `engine`(`real` 또는 `mock`)으로 화면이 모의 서버인지 알 수 있다. 값은 설정이 아니라 실제로 쓰는 엔진 객체의 `kind`다.
- **모의 서버**: `python -m parser_router.server.mock_server`(`scripts/dev-mock.sh`가 화면과 같이 띄운다). 기본 포트 8001, 이 컴퓨터에서만 받는다(`HOST` 기본 `127.0.0.1`). 접속 코드만 환경 변수로 받고 **API 키는 읽지 않는다**(`Settings.keys`가 비어 있다). 유료 호출, 요금, 한도 차감이 없고 결과는 가짜다. 저장 폴더는 `data/server-mock`으로 고정이라 `PARSER_ROUTER_DATA_DIR`을 줘도 진짜 DB(`data/server`)와 섞이지 않는다. 점검은 `scripts/smoke-mock.sh`가 하며, `engine`이 `mock`이 아닌 서버에는 요청을 보내지 않고 멈춘다.

## 접속 코드, 계정, 한도

- **저장소는 SQLite**(`<데이터>/app.db`, 기본 `data/server/app.db`)다. 계정(코드의 해시, 한도, 쓴 금액), 올린 문서의 주인, 작업, 이벤트가 있고 **API 키는 두지 않는다**. 접속 코드는 SHA-256 해시만 저장한다. 올린 PDF와 작업 저장 폴더(`jobs/<job_id>/`)는 그대로 파일이다.
- **계정**: `.env`의 `PARSER_ROUTER_ACCESS_CODE`는 `default` 계정이다(서버를 켤 때 같은 이름의 코드만 바꾼다. 쓴 금액과 문서는 그대로). 초대할 사람의 코드는 명령으로 만든다. 서버가 켜져 있어도 바로 반영된다.

```bash
uv run python -m parser_router.server.codes add <이름> [--limit 5]   # 새 코드를 한 번만 보여 준다(다시 볼 수 없다)
uv run python -m parser_router.server.codes list                      # 이름, 쓴 금액, 한도
uv run python -m parser_router.server.codes limit <이름> <금액>       # 한도를 바꾼다
```

  명령은 `PARSER_ROUTER_DATA_DIR`의 DB를 쓴다. 한도는 0 이상의 유한한 금액만 받는다(`inf`는 한도가 없는 것과 같고 `nan`은 저장하지 못해 거절한다).
- **한도는 코드마다 누적 $5가 기본**이다(`db.py`의 `DEFAULT_LIMIT_USD`). 갱신은 없다. 비용 차감과 한도 검사는 **`real` 엔진(기본 서버)일 때만** 한다. 모의 서버는 하지 않는다.
  - 시작: 남은 한도(한도 − 쓴 금액 − 도는 작업이 잡아 둔 금액)가 추정 금액보다 적으면 `422 limit_exceeded`이고 작업을 만들지 않는다. 접수하면 추정 금액만큼 잡아 둔다.
  - 도는 중: 쪽 사이마다 "쓴 금액 + 한 쪽 분 ≤ 한도"를 본다. 반복이 끝난 뒤 질문 만들기(유료) 호출 전에도 본다. 모자라면 `stopped`가 되고 `error`와 `stopped` 이벤트에 "남은 한도가 부족해 멈췄습니다"가 담긴다. 한도를 확인하지 못해도(DB 오류 등) 멈춘다. 엔진은 `should_stop`의 예외를 삼키고 계속하기 때문이다.
  - 이어하기: 남은 한도가 한 쪽 분보다 적으면 `422`이다. 한도를 늘리거나 코드를 바꿔서 이어할 수 있다.
  - 차감: 작업 폴더의 기록(파서·Jev 비용)과 질문 만들기 비용으로 센 쓴 금액을 계정에 더한다. 실패하거나 멈춰도 받은 결과의 비용은 차감하고, 이미 차감한 것은 다시 더하지 않는다. 서버가 죽었다 켜지면 그때 이어서 차감한다(`real`로 켰을 때만). 작업을 지워도 쓴 금액은 줄지 않는다.
  - **한계: 한도를 한 쪽 분쯤 넘길 수 있다.** 검사는 다음 쪽을 시작하기 전에만 하고, 쪽 하나를 처리하는 동안은 막지 못한다. 같은 계정의 작업 2개가 동시에 검사하면 둘 다 통과해 약 한 쪽 분(r-1 기준 약 $0.011, 비싼 파서는 더 큼)을 넘길 수 있다. 추정에는 반복마다 Jev를 다시 묻는 비용과 질문 만들기 비용이 없어 실제 지출이 추정보다 클 수 있고, 그 부분은 쪽 사이 검사가 막는다.
- `GET /api/me`는 이름, 한도, 쓴 금액, 남은 금액을, `GET /api/jobs`는 이 계정의 작업 목록(`files`, `pages`, 상태, 파서 둘, `created_at`)을 준다.

## 구조 (`src/parser_router/server/`)

| 파일 | 역할 |
|---|---|
| `config.py` | 제한값(최대 400쪽, 파일당 50MB, 동시 작업 8개, 반복 최대 3번, 폴링 2~3초)과 환경 변수·서버 키 설정 |
| `db.py` | SQLite(`app.db`). 계정(코드 해시, 한도, 쓴 금액), 업로드 주인, 작업, 이벤트 테이블과 연결(잠금 하나로 나눠 씀) |
| `codes.py` | 접속 코드 관리 명령(`add`, `list`, `limit`) |
| `engine.py` | 엔진 입구 `SearchEngine`(Protocol: `estimate`, `search(…, on_progress, should_stop)`, `kind`)과 `RealEngine` |
| `mock_runner.py` | 모의 실행기 `MockRunner`(`kind = "mock"`). 미리 정한 결과, 유료 호출 없음. 시험과 모의 서버용이고 기본 서버는 가져오지 않는다 |
| `mock_server.py` | 모의 서버 진입점(포트 8001, 키 없음, 저장 폴더 `data/server-mock`) |
| `store.py` | 작업 상태·이벤트 저장소 `JobStore`(SQLite). 요청 처리 코드는 이 메서드로만 상태를 바꾼다. 켤 때 끝나지 않은 작업을 `stopped`로 바꾸고(`recover`), 쓴 금액을 계정에 더한다(`charge`) |
| `runner.py` | `ThreadSubmitter.submit`(작업 시작)과 `run_job`(한 작업의 실행, 한도 검사와 차감) |
| `uploads.py` | 올린 PDF 보관(주인은 DB에 있다) |
| `page_images.py` | 작업을 시작할 때 샘플 쪽을 그림(PNG, 긴 변 1200px)으로 만들어 작업 폴더에 `<page_id>.png`로 둔다(pypdfium2). 이미 있으면 건너뛰고(이어하기), 안 그려지는 쪽은 쪽 번호만 로그에 남기고 건너뛴다 |
| `pages_view.py` | 저장 폴더의 샘플 저장본으로 쪽 목록·상세·이미지 |
| `app.py` | 요청 15개(계정을 확인하고 자기 것만 보여 준다) |
| `logs.py` | 로그 형식, KST, 키·번호 가리기 |

Docker 파일은 `docker/`에 모은다(`Dockerfile`: server, `web.Dockerfile`: 화면 빌드 후 nginx, `nginx.conf`, `docker-compose.yml`). `.dockerignore`만 빌드 컨텍스트인 저장소 루트에 둔다(이미지에 `.env` 등이 들어가지 않게 막는 허용 목록이다).

나중에 작업 큐로 바꿀 때는 `submit(fn)` 모양의 클래스와 `JobStore`와 같은 메서드를 가진 클래스를 갈아 끼운다.

## 정한 것과 이유

- **프로세스는 1개다(`uvicorn --workers` 금지).** 작업 상태와 이벤트는 DB에 있지만, 작업을 도는 스레드와 동시 작업 상한(2개), 한도 검사·업로드 삭제를 맞추는 잠금(`upload_lock`)이 프로세스 안에 있고 DB 연결도 프로세스마다 하나다. 프로세스가 둘이면 동시 상한이 프로세스마다 따로 세어지고 잠금이 서로 막지 못해 한도 검사와 업로드 삭제가 어긋날 수 있다. 서버를 켤 때는 끝나지 않은 작업을 모두 `stopped`로 바꾸므로, 다른 프로세스가 돌리던 작업도 멈춘 것으로 본다. 그래서 `docker-compose.yml`에도 `server` 서비스를 늘리지 말라고 적었다(`web`은 프로세스 상태가 없어 늘려도 된다).
- **동시 작업 2개, 넘치면 `429`가 아니라 `queued`.** 스레드 풀 크기가 2라 셋째 작업은 풀 대기열에서 기다린다. 대기 중에 중단하면 엔진을 부르지 않고 `stopped`가 된다.
- **저장 폴더는 작업마다 나눈다**(`<데이터>/jobs/<job_id>/`). 이유: `sampling.collect_samples`는 저장 파일 이름을 `<pdf 이름>-<해시 8자>-p<쪽>`으로 짓고, `rule_search.load_samples`는 폴더의 `*.json`을 **전부** 읽는다. 같은 업로드의 두 작업이 폴더를 같이 쓰면 (1) 같은 쪽을 고른 작업이 같은 파일을 동시에 쓰고, (2) 서로 다른 쪽을 고른 작업이 상대 쪽까지 규칙 찾기에 섞어 읽는다. 작업마다 폴더를 나누면 이 둘이 구조상 생기지 않고 409로 막는 코드도 필요 없다. 대가: 같은 쪽을 다른 작업에서 다시 고르면 다시 파싱한다(비용). 이어하기는 같은 작업이라 폴더를 그대로 쓰므로 저장된 쪽을 건너뛴다.
- **올린 PDF는 `f0.pdf`처럼 이름 없이 저장한다.** 사용자 파일 이름은 `meta.json`에만 둔다. 엔진이 저장 파일 이름에 PDF 이름을 쓰므로, 이렇게 해야 쪽 번호(`page_id`)·주소·로그에 사용자 파일 이름이 퍼지지 않는다.
- **재시작하면 돌던 작업은 `stopped`다.** 켤 때 `queued`·`running`·`stopping`인 작업을 `stopped`로 바꾸고 `error`에 "서버가 다시 시작되어 멈췄습니다…"를 둔다. 이어하기를 누르면 저장된 쪽은 건너뛴다. 끝난 작업의 결과·이벤트·목록, 올린 문서, 계정의 쓴 금액과 한도는 그대로다. 서버를 끌 때(정상 종료)는 도는 작업에 중단 표시를 켠다.
- **올린 문서는 작업이 쓰는 동안 지울 수 없다.** `DELETE /api/uploads/{upload_id}`는 그 업로드를 쓰는 작업이 하나라도 있으면(끝난 것 포함) `409`다. 끝난 작업도 쪽 그림과 이어하기에 이 PDF를 쓰기 때문이다. 작업을 먼저 지운 뒤 지운다. 작업을 지울 때는 쓴 금액이 줄지 않는다.
- **키**는 서버 설정(환경 변수, `.env`)에서 `Secrets`로 옮겨 작업 실행 함수에만 넘긴다. DB·파일·로그·응답·이벤트에 쓰지 않는다. 검증 오류 응답도 입력 값을 되돌려 주지 않는다. 엔진 오류 글은 키 값과 서버 경로를 지우고 사용자에게 보인다.

## 로그

- 표준 출력만 쓴다(Docker는 `json-file` 10MB × 10개 = 최대 100MB). 파일 핸들러는 없다.
- 형식: `시각 - 수준 - 스레드 이름 - job=작업번호앞8자 - [파일 : 함수() : 줄] - 메시지`. 시각은 서버 시간대와 상관없이 KST다. uvicorn 로그도 같은 형식이다.
- 로그에 쓰지 않는 것: 키, 접속 코드, 요청 본문, 문서 내용, 파일 이름, 작업·업로드 번호 전체. 번호와 키 모양 글은 Filter가 한 번 더 가린다. 예외는 종류와 난 위치(우리 코드의 가장 안쪽 `파일 : 함수() : 줄`)만 남기고, 원인 글과 traceback은 남기지 않는다(파일 이름·키가 들어 있을 수 있다). 예: `작업 실패: KeyError (sampling.py : _collect_page() : 231)`. 예상한 `RouterError` 실패도 ERROR로 남긴다.
- 작업 하나를 따라가는 줄들(`업로드 저장`만 빼고 `job=` 번호가 붙는다):
  - `업로드 저장: u_3f9a1c20 파일 2개`(작업이 생기기 전이라 `job=-`), `작업 접수: u_3f9a1c20 쪽 5개, r-1-mini → r-1`(`job=` 번호가 붙는다) — 업로드 번호는 앞 8자만 남긴다. 작업 번호로 `업로드 저장` 줄을 찾으려면 `작업 접수` 줄의 업로드 번호로 검색한다.
  - `작업 시작: 쪽 51개` → `1번째 확인 끝: 쪽 51개, 21.4초, $0.5661` → `작업 끝남: 규칙 찾음`(못 찾으면 `규칙 못 찾음`) (INFO) — 가운데 줄은 반복 하나가 끝날 때(`iteration_done`) 한 줄이다. 시간은 그 반복의 첫 `page_start`부터 마지막 `page_done`까지 흐른 시간(질문 만들기 시간은 넣지 않는다), 비용은 그 반복의 `page_done.cost_usd` 합계다. 쪽 수 뒤에 저장본만 쓴 쪽이 있으면 `(저장본 3개)`를 붙이고, 모두 저장본이면 `1번째 확인 끝: 쪽 51개, 모두 저장본 사용`이다. 반복마다 새로 세고, 값은 `LOG_LEVEL`과 상관없이 센다. 진짜 엔진과 모의 서버 모두 `runner.py`의 `on_progress`가 남긴다.
  - `쪽 완료: f0 12쪽, 8.2초, $0.0375` (DEBUG, 평소에는 안 찍힌다) — 파일은 저장 이름(`f0`), 쪽은 그 파일의 실제 쪽 번호다(이벤트의 `page`는 순번이라 샘플 목록에서 찾는다). 시간은 그 쪽의 `page_start`부터 `page_done`까지(자리를 기다린 시간 포함), 비용은 이번에 쓴 합계다. 새로 부른 것이 없으면 `쪽 완료: f0 12쪽, 저장본 사용`. 평소에 한 쪽의 시간·비용은 작업 저장 폴더의 쪽 기록 `.json`에서 본다.
  - `쪽 실패: f0 13쪽, RouterError (reducto.py : _request() : 68)` (ERROR) — 동시에 도는 쪽이 여럿 실패하면 각각 남긴다. 원인 글은 남기지 않는다. 마지막의 `작업 실패` 줄은 그대로다.
- **화면의 작업 번호로 찾는 순서**: ① 로그에서 `job=<작업 번호 앞 8자>`로 검색 → ② `작업 접수` 줄의 업로드 번호(`u_…`)와 `쪽 실패`(DEBUG이면 `쪽 완료`) 줄의 `f0`·쪽 번호 확인 → ③ `uploads/<업로드 번호 전체>/meta.json`에서 `f0`의 원래 파일 이름 확인(폴더 이름이 업로드 번호 전체이니 `uploads/` 안에서 앞 8자가 같은 폴더를 찾는다). 로그에는 원래 파일 이름을 남기지 않는다.
- 화면이 자동으로 반복해 묻는 조회가 성공하면(`GET /api/me`, `GET /api/jobs`, `GET /api/jobs/<작업 번호>`, 상태 400 미만) uvicorn 접속 로그를 찍지 않는다. 실패(400 이상)와 다른 주소·`POST`·`DELETE`는 그대로 찍고, `LOG_LEVEL=DEBUG`이면 모두 찍는다(`logs.py`의 `PollFilter`).
- 수준: 환경 변수 `LOG_LEVEL`(`DEBUG`·`INFO`·`WARNING`·`ERROR`, 대소문자 무관). 없거나 비면 INFO, 모르는 값이면 INFO로 쓰고 경고 한 줄을 남긴다(값은 찍지 않는다). 서버 로그와 uvicorn 로그가 같은 값을 따른다. docker는 `.env`·셸의 `LOG_LEVEL`을 compose가 `server`에 넘기고, `scripts/dev.sh`·`dev-mock.sh`도 `.env`의 값을 넘긴다(셸 환경 변수가 `.env`보다 우선).

## 시험

```bash
uv run --extra server pytest tests/server -q
```

## 진짜 엔진 연결 (`RealEngine`)

- 이벤트는 엔진이 내는 그대로(`page_start`, `page_done`, `iteration_*`, `questions_*`, `stopped`) 저장소에 쌓인다. `page_done.cost_usd`(그 쪽에 쓴 합계. 나눠 보기용으로 `parser_usd`=이번에 부른 파서별 비용(저장본이면 `{}`)과 `jev_usd`=Jev 비용(안 물었으면 0)이 함께 간다)는 `JobStore.add_event`가 `progress.spent_usd`에 더한다.
- 중단(`SearchResult.stopped`)은 `SearchStopped`로 바꿔 `stopped` 상태로 둔다. 결과는 만들지 않는다. 이어하면 같은 작업 폴더의 저장본을 건너뛴다.
- `RouterError`는 `failed`와, 키·서버 경로를 뺀 메시지로 둔다. 질문 만들기 오류는 엔진이 `stop_reason`에 담아 돌려주므로 `stop_reason`(과 `rule.reason`)의 키 값을 `save_result`로 쓰기 전에 가린다(임시 파일에도 키가 닿지 않는다).
- 결과 dict는 `question_loop.save_result`를 임시 폴더에 써서 읽은 값이다(`save_result`와 같은 모양). 작업 폴더에 `result.json`을 두면 `rule_search.load_samples`가 폴더의 `*.json`을 샘플로 읽어 이어하기가 깨지기 때문이다.
- 비용 확인(`confirm`)은 항상 통과시킨다. 사용자가 확인한 금액(`accepted_estimate_usd`)은 작업을 받을 때 한 번 검사하고, 반복마다 질문이 늘어 Jev 추정이 커지는 것은 다시 검사하지 않는다(`max_jev_usd`와 계정 한도로만 막는다).
- `questions_added` 이벤트의 `cost_usd`(질문 만들기 비용)는 차감에 쓴다. 새 질문이 나오지 않은 경우에도 이 이벤트(`count: 0`)가 나온다.
- `GET /api/jobs/{job_id}` 응답에는 화면이 이어하기·지우기에 쓰는 작업 설정(`upload_id`, `cheap`, `expensive`, `tolerance`, `max_iterations`)이 들어 있다. 키·접속 코드·파일 이름은 넣지 않는다.

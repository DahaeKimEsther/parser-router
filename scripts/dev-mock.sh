#!/usr/bin/env bash
# 모의 서버(8001)와 화면(vite, 5174)을 같이 띄운다. scripts/dev.sh(서버 8000, 화면 5173)와 동시에 띄울 수 있다.
# 모의 서버는 API 키가 필요 없고 유료 호출·요금·한도 차감이 없다. 결과는 가짜이고, 저장 폴더는 data/server-mock이다(진짜 DB와 섞이지 않는다).
# 접속 코드: .env의 PARSER_ROUTER_ACCESS_CODE, 비어 있으면 임의 코드를 한 번 보여 준다.
# 점검: PARSER_ROUTER_ACCESS_CODE=<코드> scripts/smoke-mock.sh   (기본 주소가 이 모의 서버다)
# 끄기: Ctrl+C (이 스크립트가 띄운 둘만 끈다)
#
# 사용: scripts/dev-mock.sh
set -euo pipefail

cd "$(dirname "$0")/.."
source scripts/lib-env.sh

code=$(env_value PARSER_ROUTER_ACCESS_CODE)
if [[ -z "$code" ]]; then
  code=$(random_code)
  echo "접속 코드(이번에만 보여 줍니다. .env에 저장하지 않았습니다): $code"
fi
[[ -d web/node_modules ]] || (cd web && npm install)

# 프로세스 그룹을 따로 만들어(set -m) 그룹째 끈다. npm과 uv가 자식 프로세스를 띄우기 때문이다.
set -m
server_pid=""
web_pid=""
cleanup() {
  trap - EXIT INT TERM
  for pid in $server_pid $web_pid; do
    kill -TERM -- "-$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# 모의 서버는 이 컴퓨터에서만 받는다(HOST 기본값 127.0.0.1)
PORT=8001 PARSER_ROUTER_ACCESS_CODE=$code LOG_LEVEL=$(env_value LOG_LEVEL) uv run --extra server python -m parser_router.server.mock_server &
server_pid=$!
# 화면은 /api를 8001로 넘기고, 5173이 이미 쓰이고 있어도 5174를 고집한다(--strictPort).
(cd web && API_PROXY_TARGET=http://127.0.0.1:8001 exec npm run dev -- --port 5174 --strictPort) &
web_pid=$!

echo
echo "열기: http://localhost:5174/#/rule    (모의 서버 http://localhost:8001, 끄기: Ctrl+C)"
while kill -0 "$server_pid" 2>/dev/null && kill -0 "$web_pid" 2>/dev/null; do
  sleep 1
done
echo "서버나 화면이 끝났습니다. 나머지도 끕니다." >&2

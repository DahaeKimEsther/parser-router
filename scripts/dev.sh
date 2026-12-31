#!/usr/bin/env bash
# docker 없이 개발용으로 서버(포트 8000)와 화면(vite, 포트 5173)을 같이 띄운다. Ctrl+C로 이 스크립트가 띄운 둘만 끈다.
# 화면의 개발 서버가 /api를 127.0.0.1:8000으로 넘긴다(web/vite.config.ts).
# 접속 코드: .env의 PARSER_ROUTER_ACCESS_CODE, 비어 있으면 임의 코드를 한 번 보여 준다.
# 서버는 항상 진짜 엔진이다(유료 호출이 나가므로 y/N로 확인한다). 유료 호출 없이 화면만 만지려면 scripts/dev-mock.sh(서버 8001, 화면 5174).
#
# 사용: scripts/dev.sh
set -euo pipefail

cd "$(dirname "$0")/.."
source scripts/lib-env.sh

echo "경고: 진짜 서버입니다. 작업을 시작하면 유료 호출이 나갑니다(계정 한도 안에서 비용이 듭니다). 유료 호출 없이 보려면 scripts/dev-mock.sh를 쓰세요." >&2
confirm_yes "계속할까요?" || { echo "취소했습니다."; exit 1; }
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

# HOST=127.0.0.1: 개발 서버가 같은 네트워크(LAN, Tailscale)에 열리지 않게 이 컴퓨터에서만 받는다(서버 기본값은 0.0.0.0).
HOST=127.0.0.1 PARSER_ROUTER_ACCESS_CODE=$code LOG_LEVEL=$(env_value LOG_LEVEL) uv run --extra server python -m parser_router.server &
server_pid=$!
(cd web && exec npm run dev) &
web_pid=$!

echo
echo "열기: http://localhost:5173/#/rule    (서버 http://localhost:8000, 끄기: Ctrl+C)"
while kill -0 "$server_pid" 2>/dev/null && kill -0 "$web_pid" 2>/dev/null; do
  sleep 1
done
echo "서버나 화면이 끝났습니다. 나머지도 끕니다." >&2

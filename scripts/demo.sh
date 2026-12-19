#!/usr/bin/env bash
# 화면(web)과 서버(server)를 docker로 한 번에 띄우고 끈다.
#
# 사용: scripts/demo.sh [stop|logs]
#   (없음) 빌드해서 띄운다(up -d --build)   stop  내린다(down)   logs  로그를 따라 본다(logs -f)
# .env의 PARSER_ROUTER_ACCESS_CODE가 비어 있으면 임의 코드를 만들어 화면에 한 번만 보여 준다(파일에는 저장하지 않는다).
# PARSER_ROUTER_ENGINE=real이면 유료 호출이 나가므로 y/N로 확인한다.
set -euo pipefail

cd "$(dirname "$0")/.."
source scripts/lib-env.sh

if [[ ! -f .env ]]; then
  echo ".env가 없습니다. 먼저 'cp .env.example .env'로 만든 뒤 다시 실행하세요." >&2
  exit 1
fi

compose() { docker compose --env-file .env -f docker/docker-compose.yml "$@"; }

case "${1:-up}" in
  up)
    engine=$(env_value PARSER_ROUTER_ENGINE)
    engine=${engine:-fake}
    if [[ "$engine" == "real" ]]; then
      echo "경고: PARSER_ROUTER_ENGINE=real입니다. 유료 호출이 나갑니다(비용이 듭니다)." >&2
      confirm_yes "계속할까요?" || { echo "취소했습니다."; exit 1; }
    fi
    code=$(env_value PARSER_ROUTER_ACCESS_CODE)
    generated=no
    if [[ -z "$code" ]]; then
      code=$(random_code)
      generated=yes
    fi
    export PARSER_ROUTER_ACCESS_CODE=$code PARSER_ROUTER_ENGINE=$engine
    compose up -d --build
    port=$(env_value WEB_PORT)
    echo
    echo "열기: http://localhost:${port:-8080}/#/rule"
    if [[ "$generated" == "yes" ]]; then
      echo "접속 코드(이번에만 보여 줍니다. .env에 저장하지 않았습니다): $code"
    fi
    echo "끄기: scripts/demo.sh stop    로그: scripts/demo.sh logs"
    ;;
  stop)
    # down에는 접속 코드가 필요 없지만 compose 파일이 값을 요구하므로 자리만 채운다.
    export PARSER_ROUTER_ACCESS_CODE=${PARSER_ROUTER_ACCESS_CODE:-unused}
    compose down
    ;;
  logs)
    export PARSER_ROUTER_ACCESS_CODE=${PARSER_ROUTER_ACCESS_CODE:-unused}
    compose logs -f
    ;;
  *)
    echo "사용: $0 [stop|logs]" >&2
    exit 2
    ;;
esac

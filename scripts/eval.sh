#!/usr/bin/env bash
# 벤치마크 평가 화면만 띄운다(vite). API 서버는 켜지 않아 요금이 들지 않는다. 끄기: Ctrl+C.
# data/output/eval/의 결과를 읽는다(web/vite.config.ts). 5173이 쓰이고 있으면 vite가 다음 빈 포트를 쓰고 그 주소로 브라우저를 연다.
#
# 사용: scripts/eval.sh
set -euo pipefail

cd "$(dirname "$0")/.."
[[ -d web/node_modules ]] || (cd web && npm install)
cd web && exec npm run dev:eval -- --open /#/eval

#!/usr/bin/env bash
# 평가 한 벌을 순서대로 돌린다: collect(mini, r-1) → score → render → report.
# 유료 호출(collect)이 들어 있다. 저장본에 없는 쪽이 있으면 쪽수와 예상 비용을 보여 주고 확인을 받는다.
# render는 반드시 report보다 먼저여야 한다. report가 그때 있는 PNG만 pages.json의 image에 적는다.
#
# 사용: scripts/run-eval.sh <데이터셋> <페이지 목록 파일> [--yes]
#   예: scripts/run-eval.sh doclaynet-test samples/doclaynet-test-100.txt
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "사용: $0 <데이터셋> <페이지 목록 파일> [--yes]" >&2
  exit 2
fi
dataset=$1
samples=$2
assume_yes=${3:-}
cache_dir=${CACHE_DIR:-data/cache}
[[ -f "$samples" ]] || { echo "페이지 목록 파일이 없습니다: $samples" >&2; exit 2; }

cd "$(dirname "$0")/.."
eval_cli=(uv run parser-router-eval)
common=(--dataset "$dataset" --samples "$samples")

# 모델마다 저장본이 없는 쪽을 센다. 저장본 위치 규칙(PDF 해시)은 store.load()와 같은 함수로 맞춘다.
missing() {
  uv run python - "$dataset" "$samples" "$cache_dir" "$1" <<'PY'
import sys
from pathlib import Path

from parser_router.eval.collect import read_samples
from parser_router.eval.datasets import get_dataset
from parser_router.eval.store import load

dataset, samples, cache_dir, model = sys.argv[1:]
sources = read_samples(Path(samples), get_dataset(dataset).data_dir)
print(sum(load(Path(cache_dir), model, source) is None for source in sources))
PY
}
mini_missing=$(missing r-1-mini)
r1_missing=$(missing r-1)
cost=$(awk -v a="$mini_missing" -v b="$r1_missing" 'BEGIN { printf "%.3f", a * 0.001 + b * 0.01 }')
echo "새로 과금될 쪽: r-1-mini $mini_missing쪽, r-1 $r1_missing쪽 (예상 \$$cost, 목록 가격 기준)"

if [[ "$mini_missing" -gt 0 || "$r1_missing" -gt 0 ]]; then
  if [[ "$assume_yes" != "--yes" ]]; then
    read -r -p "유료 호출을 진행할까요? [y/N] " answer
    [[ "$answer" == "y" || "$answer" == "Y" ]] || { echo "중단했습니다."; exit 1; }
  fi
fi

"${eval_cli[@]}" collect "${common[@]}" --model r-1-mini
"${eval_cli[@]}" collect "${common[@]}" --model r-1
"${eval_cli[@]}" score "${common[@]}"
"${eval_cli[@]}" render "${common[@]}"
"${eval_cli[@]}" report "${common[@]}"

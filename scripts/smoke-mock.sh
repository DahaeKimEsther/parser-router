#!/usr/bin/env bash
# 떠 있는 모의 서버를 처음부터 끝까지 한 번 건드려 본다: 3쪽 빈 PDF 올리기 → 비용 추정 → 작업 시작 → finished까지 기다리기
# → 결과 확인 → 작업·업로드 지우기. 단계마다 PASS/FAIL을 찍고, 하나라도 실패하면 종료 코드 1이다.
# 모의 서버 전용이다. 먼저 GET /api/parsers의 engine을 보고, mock이 아니면 업로드 등 다른 요청은 하나도 보내지 않고 멈춘다(종료 코드 3).
# 접속 코드는 환경 변수 PARSER_ROUTER_ACCESS_CODE 또는 .env에서 읽는다(화면에 찍지 않는다).
#
# 사용: scripts/dev-mock.sh 로 모의 서버를 띄운 뒤  scripts/smoke-mock.sh [주소]      주소 기본값 http://localhost:8001
set -euo pipefail

cd "$(dirname "$0")/.."
source scripts/lib-env.sh

base=http://localhost:8001
for arg in "$@"; do
  base=$arg
done

code=$(env_value PARSER_ROUTER_ACCESS_CODE)
if [[ -z "$code" ]]; then
  echo "접속 코드가 없습니다. PARSER_ROUTER_ACCESS_CODE 환경 변수로 주거나 .env에 적으세요." >&2
  exit 2
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export SMOKE_BASE=$base SMOKE_CODE=$code SMOKE_TMP=$tmp
uv run python - <<'PY'
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from pypdf import PdfWriter

BASE, CODE, TMP = os.environ["SMOKE_BASE"].rstrip("/"), os.environ["SMOKE_CODE"], Path(os.environ["SMOKE_TMP"])
failed = False


def call(method, path, body=None, headers=None):
    """(상태, 본문 바이트). 접속 코드는 헤더로만 보낸다."""
    request = urllib.request.Request(BASE + path, data=body, method=method, headers={"X-Access-Code": CODE, **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def step(name, check):
    """check()가 (통과 여부, 설명)을 돌려준다. 예외도 실패로 센다."""
    global failed
    try:
        ok, note = check()
    except Exception as error:  # noqa: BLE001 - 어떤 오류든 이 단계의 실패로 보여 준다
        ok, note = False, type(error).__name__
    failed = failed or not ok
    print(f"{'PASS' if ok else 'FAIL'} | {name} | {note}")
    return ok


state = {}


def parsers():
    """모의 서버인지 먼저 확인한다. mock이 아니면 다른 요청을 하나도 보내지 않고 멈춘다."""
    status, body = call("GET", "/api/parsers")
    if status == 401:
        return False, "401: 접속 코드가 틀렸습니다"
    if status != 200:
        return False, str(status)
    engine = json.loads(body).get("engine")
    if engine != "mock":
        print(f"FAIL | 1 /api/parsers | engine={engine!r}: 모의 서버(mock)가 아니라 멈춥니다. 요청은 이것 하나만 보냈습니다. scripts/dev-mock.sh로 띄운 서버(기본 http://localhost:8001)에 쓰세요.")
        sys.exit(3)
    return True, "engine=mock"


def upload():
    writer = PdfWriter()
    for _ in range(3):
        writer.add_blank_page(200, 200)
    path = TMP / "smoke.pdf"
    with path.open("wb") as file:
        writer.write(file)
    boundary = "smokeboundary"
    head = f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="smoke.pdf"\r\nContent-Type: application/pdf\r\n\r\n'
    body = head.encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    status, raw = call("POST", "/api/uploads", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    if status == 200:
        state["upload"] = json.loads(raw)["upload_id"]
    return status == 200, str(status)


def job_input():
    return {
        "upload_id": state["upload"], "pages": [{"file": "smoke.pdf", "page": n} for n in (1, 2, 3)],
        "cheap": "r-1-mini", "expensive": "r-1",
    }


def post_json(path, data):
    return call("POST", path, json.dumps(data).encode(), {"Content-Type": "application/json"})


def estimate():
    status, raw = post_json("/api/estimate", job_input())
    if status == 200:
        state["total"] = json.loads(raw)["total_usd_approx"]
    return status == 200, f"{status}, 약 ${state.get('total')}"


def start():
    body = {**job_input(), "tolerance": 0.02, "max_iterations": 3, "accepted_estimate_usd": state["total"] * 2 + 0.01}
    status, raw = post_json("/api/jobs", body)
    if status == 202:
        state["job"] = json.loads(raw)["job_id"]
    return status == 202, str(status)


def wait():
    deadline = time.time() + 60
    status_name = ""
    while time.time() < deadline:
        _, raw = call("GET", f"/api/jobs/{state['job']}")
        status_name = json.loads(raw)["status"]
        if status_name in ("finished", "failed", "stopped"):
            break
        time.sleep(0.5)
    return status_name == "finished", status_name


def result():
    status, raw = call("GET", f"/api/jobs/{state['job']}/result")
    data = json.loads(raw) if status == 200 else {}
    return status == 200 and data.get("pages") == 3 and "found" in data, f"{status}, pages={data.get('pages')}, found={data.get('found')}"


def delete_job():
    status, _ = call("DELETE", f"/api/jobs/{state['job']}")
    return status == 204, str(status)


def delete_upload():
    status, _ = call("DELETE", f"/api/uploads/{state['upload']}")
    return status == 204, str(status)


if step("1 /api/parsers (접속 코드, 모의 서버 확인)", parsers) and step("2 3쪽 PDF 올리기", upload) and step("3 비용 추정", estimate) \
        and step("4 작업 시작", start) and step("5 finished까지 기다리기", wait):
    step("6 결과 확인", result)
if "job" in state:
    step("7 작업 지우기", delete_job)
if "upload" in state:
    step("8 업로드 지우기", delete_upload)
print("실패한 단계가 있습니다." if failed else "모두 통과했습니다.")
sys.exit(1 if failed else 0)
PY

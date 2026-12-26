import io
import threading
import time

from pypdf import PdfWriter

CODE = "test-access-code"
KEYS = {"REDUCTO_API_KEY": "rk-test-REDUCTO-0123456789abcdef", "LLAMA_CLOUD_API_KEY": "llx-test-LLAMA-0123456789abcdef"}
JEV_KEY = "jev-test-JEV-0123456789abcdef"
ANTHROPIC_KEY = "sk-ant-test-ANTHROPIC-0123456789"
ALL_SECRETS = [*KEYS.values(), JEV_KEY, ANTHROPIC_KEY]
# 서버가 환경 변수/.env에서 읽는 키(Settings.keys). 요청에는 키를 담지 않는다
SERVER_KEYS = {**KEYS, "JEV_API_KEY": JEV_KEY, "ANTHROPIC_API_KEY": ANTHROPIC_KEY}


def pdf_bytes(pages: int = 3) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(200, 200)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class Gate:
    """가짜 엔진의 쉬는 시간을 시험이 쥔다. 열기 전에는 쪽 하나를 처리하다 멈춰 있다."""

    def __init__(self):
        self.event = threading.Event()
        self.entered = threading.Semaphore(0)

    def sleep(self, seconds: float) -> None:
        self.entered.release()
        assert self.event.wait(10), "시험이 게이트를 열지 않았다"

    def open(self) -> None:
        self.event.set()


def upload(client, name="report.pdf", pages=4):
    response = client.post("/api/uploads", files=[("files", (name, pdf_bytes(pages), "application/pdf"))])
    assert response.status_code == 200, response.text
    return response.json()["upload_id"]


def pages_of(name="report.pdf", numbers=(1, 2, 3)):
    return [{"file": name, "page": number} for number in numbers]


def job_body(upload_id, **changes):
    body = {
        "upload_id": upload_id,
        "pages": pages_of(),
        "cheap": "r-1-mini",
        "expensive": "r-1",
        "tolerance": 0.02,
        "max_iterations": 3,
        "accepted_estimate_usd": 1.0,
    }
    return {**body, **changes}


def start_job(client, **changes):
    upload_id = changes.pop("upload_id", None) or upload(client)
    response = client.post("/api/jobs", json=job_body(upload_id, **changes))
    assert response.status_code == 202, response.text
    return response.json()["job_id"]


def wait_status(client, job_id, *statuses, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/api/jobs/{job_id}").json()
        if body["status"] in statuses:
            return body
        time.sleep(0.01)
    raise AssertionError(f"{statuses}가 되지 않았다: {body['status']}")


class ManualSubmitter:
    """작업을 받아 두기만 한다. 시험이 `run_all`로 돌릴 때까지 작업은 queued로 남는다."""

    def __init__(self):
        self.pending = []

    def submit(self, fn) -> None:
        self.pending.append(fn)

    def run_all(self) -> None:
        pending, self.pending = self.pending, []
        for fn in pending:
            fn()

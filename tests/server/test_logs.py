import io
import logging
import logging.config
import re
import sys
import time

import pytest
from fastapi.testclient import TestClient
from server_helpers import (
    ALL_SECRETS,
    CODE,
    KEYS,
    pages_of,
    pdf_bytes,
    start_job,
    wait_status,
)

from parser_router.server import logs
from parser_router.server.app import create_app
from parser_router.server.config import Settings
from parser_router.server.engine import Secrets
from parser_router.server.mock_runner import MockRunner
from parser_router.server.runner import ThreadSubmitter

LINE = re.compile(
    r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} - (INFO|WARNING|ERROR) - \S+ - job=(\S+) - \[test_logs\.py : \w+\(\) : \d+\] - .*$"
)


@pytest.fixture
def captured():
    """루트 로거의 핸들러를 우리 핸들러(출력만 메모리로)로 바꿔 쓴다."""
    root = logging.getLogger()
    saved, level = root.handlers[:], root.level
    handler = logs.make_handler()
    stream = io.StringIO()
    handler.stream = stream
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    yield stream
    root.handlers[:] = saved
    root.setLevel(level)


@pytest.fixture
def server_timezone(monkeypatch):
    def use(name: str) -> None:
        monkeypatch.setenv("TZ", name)
        time.tzset()

    yield use
    monkeypatch.undo()
    time.tzset()


def record_at(timestamp: float) -> logging.LogRecord:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "메시지", None, None)
    record.created, record.msecs, record.job = timestamp, 0, "-"
    return record


@pytest.mark.parametrize("zone", ["UTC", "America/New_York", "Asia/Seoul", "Pacific/Auckland"])
def test_로그_시각은_서버_시간대와_상관없이_KST다(server_timezone, zone):
    server_timezone(zone)
    # 2026-12-19 00:00:00 UTC = 같은 날 09:00:00 KST
    line = logs.make_handler().format(record_at(1797638400))
    assert line.startswith("2026-12-19 09:00:00,000 - ")


def test_로그_한_줄의_형식(captured):
    with logs.job_context("j_" + "ab12cd34" + "0" * 24):
        logs.logger.info("작업 시작: 쪽 %d개", 3)
    line = captured.getvalue().strip()
    assert LINE.match(line), line
    assert " - MainThread - job=ab12cd34 - [test_logs.py : test_로그_한_줄의_형식() : " in line
    assert line.endswith(" - 작업 시작: 쪽 3개")


def test_작업_밖의_줄은_job이_하이픈이다(captured):
    logs.logger.info("서버")
    assert " - job=- - " in captured.getvalue()


def test_로그_핸들러는_표준_출력_하나뿐이고_파일_핸들러가_없다():
    root = logging.getLogger()
    saved, level = root.handlers[:], root.level
    try:
        logs.setup_logging()
        assert len(root.handlers) == 1
        assert type(root.handlers[0]) is logging.StreamHandler and root.handlers[0].stream is sys.stdout
    finally:
        root.handlers[:] = saved
        root.setLevel(level)
    config_handlers = logs.UVICORN_LOG_CONFIG["handlers"]
    assert list(config_handlers) == ["stdout"] and config_handlers["stdout"]["stream"] == "ext://sys.stdout"


@pytest.mark.parametrize(
    "text",
    ["rk-live-0123456789abcdef", "sk-ant-api03-0123456789abcdef", "Authorization: Bearer abc.def", "0123456789abcdef0123456789abcdef"],
)
def test_키_모양_글은_가린다(captured, text):
    logs.logger.info("호출 %s 끝", text)
    out = captured.getvalue()
    assert "***" in out and text.split()[-1] not in out


def test_번호_전체는_앞_8자만_남긴다(captured):
    logs.logger.info('"GET /api/jobs/j_%s/pages HTTP/1.1" 200', "ab12cd34ef56ab12cd34ef56ab12cd34")
    out = captured.getvalue()
    assert "j_ab12cd34…" in out and "ef56ab12" not in out


def test_uvicorn_로그도_같은_형식을_따른다(capsys):
    root = logging.getLogger()
    saved, level = root.handlers[:], root.level
    try:
        logging.config.dictConfig(logs.UVICORN_LOG_CONFIG)
        logging.getLogger("uvicorn.access").info('127.0.0.1 - "GET /api/jobs/j_%s HTTP/1.1" 200', "ab12cd34ef56ab12cd34ef56ab12cd34")
    finally:
        root.handlers[:] = saved
        root.setLevel(level)
    out = capsys.readouterr().out
    assert re.match(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} - INFO - MainThread - job=- - \[\w+\.py : \w+\(\) : \d+\] - ", out), out
    assert "j_ab12cd34…" in out and "ef56ab12" not in out


def test_Secrets는_글로_찍어도_값이_나오지_않는다():
    secrets = Secrets(dict(KEYS), "jev-secret-value", "sk-ant-secret-value")
    assert "secret" not in repr(secrets) and "secret" not in f"{secrets}" and "REDUCTO" not in repr(secrets)


def test_작업을_돌려도_로그에_키와_접속_코드와_파일_이름과_번호_전체가_남지_않는다(captured, tmp_path):
    secret_name = "비밀-계약서-원본.pdf"
    engine = MockRunner(page_delay=0, sleep=lambda seconds: None)
    app = create_app(Settings(CODE, tmp_path), engine, ThreadSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        files = [("files", (secret_name, pdf_bytes(4), "application/pdf"))]
        upload_id = client.post("/api/uploads", files=files).json()["upload_id"]
        job_ids = [start_job(client, upload_id=upload_id, pages=pages_of(secret_name))]
        wait_status(client, job_ids[0], "finished")
        # 실패한 작업: 오류 글에 키와 파일 이름과 서버 경로가 들어 있어도 로그에는 남지 않는다
        engine.fail_at_page = 2
        engine.fail_message = f"{KEYS['REDUCTO_API_KEY']} {secret_name} {tmp_path}/uploads/x/f0.pdf"
        job_ids.append(start_job(client, upload_id=upload_id, pages=pages_of(secret_name, (2, 3, 4))))
        failed = wait_status(client, job_ids[1], "failed")
        client.post(f"/api/jobs/{job_ids[1]}/stop")  # 이미 끝난 작업 → 409
        client.delete(f"/api/jobs/{job_ids[0]}")
    out = captured.getvalue()
    assert out, "로그가 비어 있다"
    for secret in [*ALL_SECRETS, CODE, secret_name, "비밀", str(tmp_path), *job_ids]:
        assert secret not in out, f"로그에 {secret!r}이 남았다"
    for job_id in job_ids:
        assert f"job={job_id[2:10]} - " in out  # 작업 번호 앞 8자는 줄마다 붙는다
    assert secret_name in failed["error"]  # 사용자에게 보이는 오류 글에는 올린 이름이 남는다

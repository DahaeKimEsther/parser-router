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

from parser_router.errors import RouterError, describe_error
from parser_router.server import logs
from parser_router.server.app import create_app
from parser_router.server.config import Settings
from parser_router.server.engine import Secrets
from parser_router.server.errors import install_error_handlers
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
    config_handlers = logs.uvicorn_log_config()["handlers"]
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
        logging.config.dictConfig(logs.uvicorn_log_config())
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


# ---- 실패 위치 ----

class BrokenEngine:
    """검색을 시작하자마자 정해 둔 오류를 낸다. 원인 글에 파일 이름이 들어 있다."""

    kind = "mock"

    def __init__(self, error):
        self.error = error

    def estimate(self, samples, cheap, expensive):
        from parser_router.sampling import Estimate

        return Estimate(1, 0.01, 0.02, 0.0)

    def search(self, request, secrets, on_progress, should_stop):
        raise self.error


def run_failing_job(tmp_path, error):
    app = create_app(Settings(CODE, tmp_path), BrokenEngine(error), ThreadSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        job_id = start_job(client)
        wait_status(client, job_id, "failed")


def test_예상_못_한_오류는_종류와_위치만_남기고_원인_글과_traceback은_남기지_않는다(captured, tmp_path):
    run_failing_job(tmp_path, KeyError("비밀-계약서.pdf"))
    out = captured.getvalue()
    assert re.search(r"- ERROR - .*작업 실패: KeyError \(runner\.py : _run\(\) : \d+\)", out), out  # 가장 안쪽 우리 코드
    assert "비밀" not in out and "Traceback" not in out


def test_RouterError_실패도_ERROR로_위치만_남긴다(captured, tmp_path):
    run_failing_job(tmp_path, RouterError("비밀-계약서.pdf 3쪽: 키 sk-abcdefgh12345678 거절"))
    lines = [line for line in captured.getvalue().splitlines() if "작업 실패" in line]
    assert len(lines) == 1 and " - ERROR - " in lines[0]
    assert re.search(r"작업 실패: RouterError \(runner\.py : _run\(\) : \d+\)", lines[0])
    assert "비밀" not in lines[0] and "sk-" not in lines[0]


def test_위치는_라이브러리가_아니라_우리_코드의_가장_안쪽을_가리킨다(tmp_path):
    from parser_router import sampling

    broken = tmp_path / "page.json"
    broken.write_text("비밀 내용 {", encoding="utf-8")
    with pytest.raises(ValueError) as caught:  # 가장 안쪽은 json 라이브러리다
        sampling._read_json(broken)
    described = describe_error(caught.value)
    assert re.fullmatch(r"JSONDecodeError \(sampling\.py : _read_json\(\) : \d+\)", described), described


def test_처리하지_못한_오류도_종류와_위치만_남긴다(captured):
    from fastapi import FastAPI

    app = FastAPI()

    @app.get("/boom")
    def boom():
        raise KeyError("비밀-계약서.pdf")

    install_error_handlers(app)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/boom").status_code == 500
    out = captured.getvalue()
    assert re.search(r"처리하지 못한 오류: KeyError \(test_logs\.py : boom\(\) : \d+\)", out) and "비밀" not in out


# ---- LOG_LEVEL ----

@pytest.fixture
def restore_logging():
    root = logging.getLogger()
    saved, level = root.handlers[:], root.level
    yield root
    root.handlers[:] = saved
    root.setLevel(level)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("DEBUG", logging.DEBUG), ("info", logging.INFO), (" Warning ", logging.WARNING), ("error", logging.ERROR), ("", logging.INFO), (None, logging.INFO)],
)
def test_LOG_LEVEL을_받는다(monkeypatch, restore_logging, capsys, value, expected):
    if value is None:
        monkeypatch.delenv("LOG_LEVEL", raising=False)
    else:
        monkeypatch.setenv("LOG_LEVEL", value)
    logs.setup_logging()
    assert restore_logging.level == expected
    assert "알 수 없어" not in capsys.readouterr().out  # 비었거나 없는 것은 경고하지 않는다


def test_모르는_LOG_LEVEL은_INFO로_쓰고_경고_한_줄을_남긴다(monkeypatch, restore_logging, capsys):
    monkeypatch.setenv("LOG_LEVEL", "verbose-비밀")
    logs.setup_logging()
    out = capsys.readouterr().out
    assert restore_logging.level == logging.INFO
    assert out.count("LOG_LEVEL 값을 알 수 없어 INFO로 씁니다") == 1 and " - WARNING - " in out
    assert "verbose" not in out and "비밀" not in out  # 값은 찍지 않는다


def test_uvicorn_설정을_적용한_뒤에도_LOG_LEVEL이_유지된다(monkeypatch, restore_logging):
    monkeypatch.setenv("LOG_LEVEL", "error")
    logs.setup_logging()
    logging.config.dictConfig(logs.uvicorn_log_config())  # uvicorn.run이 뒤에 하는 일
    assert restore_logging.level == logging.ERROR
    monkeypatch.setenv("LOG_LEVEL", "nonsense")
    logging.config.dictConfig(logs.uvicorn_log_config())
    assert restore_logging.level == logging.INFO


def test_두_진입점_모두_uvicorn에_같은_LOG_LEVEL을_넘긴다(tmp_path, monkeypatch):
    import parser_router.server.__main__ as real_entry
    import parser_router.server.mock_server as mock_entry

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PARSER_ROUTER_ACCESS_CODE", CODE)
    monkeypatch.setenv("PARSER_ROUTER_DATA_DIR", str(tmp_path / "real"))
    monkeypatch.setenv("LOG_LEVEL", "warning")
    passed = []
    for entry in (real_entry, mock_entry):
        monkeypatch.setattr(entry, "setup_logging", lambda: None)
        monkeypatch.setattr(entry.uvicorn, "run", lambda app, passed=passed, **kwargs: passed.append(kwargs))
        entry.main()
    assert [kwargs["log_config"]["root"]["level"] for kwargs in passed] == ["WARNING", "WARNING"]


def test_다시_던진_RouterError는_처음_난_위치를_찍고_원인_글은_남기지_않는다(tmp_path):
    from parser_router.sampling import collect_samples

    with pytest.raises(RouterError) as caught:
        try:
            collect_samples([], "r-1", "r-1", [], {}, "", tmp_path, lambda estimate: True)  # sampling.py에서 난 RouterError
        except RouterError as inner:
            raise RouterError("비밀-계약서.pdf 3쪽: " + str(inner)) from inner  # 쪽 처리 쪽이 하는 다시 던지기
    described = describe_error(caught.value)
    assert re.fullmatch(r"RouterError \(sampling\.py : collect_samples\(\) : \d+\)", described), described
    assert "비밀" not in described


def test_RouterError가_아닌_원인은_따라가지_않는다():
    with pytest.raises(RouterError) as caught:
        try:
            raise ValueError("비밀-계약서.pdf")
        except ValueError as inner:
            raise RouterError("실패") from inner
    described = describe_error(caught.value)
    assert re.fullmatch(r"RouterError \(test_logs\.py : test_\w+\(\) : \d+\)", described), described
    assert "비밀" not in described


# ---- 쪽별 로그 ----

SECRET_NAME = "비밀-계약서-원본.pdf"


def run_mock_job(tmp_path, numbers, *, engine=None, fail_then_resume=False, iterations=1):
    """모의 엔진으로 작업 하나를 돌리고 (업로드 번호, 작업 번호, 끝난 작업 본문, 로그 글)을 돌려준다."""
    engine = engine or MockRunner(page_delay=0, sleep=lambda seconds: None)
    app = create_app(Settings(CODE, tmp_path), engine, ThreadSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        files = [("files", (SECRET_NAME, pdf_bytes(6), "application/pdf"))]
        upload_id = client.post("/api/uploads", files=files).json()["upload_id"]
        job_id = start_job(client, upload_id=upload_id, pages=pages_of(SECRET_NAME, numbers), max_iterations=iterations)
        if fail_then_resume:
            wait_status(client, job_id, "failed")
            engine.fail_at_page = None
            assert client.post(f"/api/jobs/{job_id}/resume", json={"accepted_estimate_usd": 1.0}).status_code == 202
            time.sleep(0.05)
        body = wait_status(client, job_id, "finished")
    return upload_id, job_id, body


def test_업로드_번호는_업로드_저장과_작업_접수에서_같고_전체_번호는_없다(captured, tmp_path):
    upload_id, job_id, _ = run_mock_job(tmp_path, (1, 2))
    out = captured.getvalue()
    tag = f"u_{upload_id[2:10]}"
    saved = [line for line in out.splitlines() if "업로드 저장" in line]
    accepted = [line for line in out.splitlines() if "작업 접수" in line]
    assert len(saved) == 1 and f"업로드 저장: {tag} 파일 1개" in saved[0]
    assert len(accepted) == 1 and f"작업 접수: {tag} 쪽 2개, r-1-mini → r-1" in accepted[0]
    assert upload_id not in out and upload_id[2:] not in out and job_id not in out


def test_쪽_완료_줄은_저장_파일과_실제_쪽_번호와_시간과_비용을_남긴다(captured, tmp_path):
    logging.getLogger().setLevel(logging.DEBUG)  # 쪽 완료는 DEBUG다
    _, job_id, body = run_mock_job(tmp_path, (3, 5))  # 순번 1, 2는 실제 3쪽, 5쪽이다
    lines = [line for line in captured.getvalue().splitlines() if "쪽 완료" in line]
    costs = [event["cost_usd"] for event in body["events"] if event["type"] == "page_done"]
    assert len(lines) == 2
    for line, page, cost in zip(lines, (3, 5), costs, strict=True):
        assert re.search(rf" - DEBUG - .* - job={job_id[2:10]} - \[runner\.py : log_page_done\(\) : \d+\] - 쪽 완료: f0 {page}쪽, \d+\.\d초, \${cost:.4f}$", line), line
    out = captured.getvalue()
    assert SECRET_NAME not in out and "비밀" not in out


def test_저장본을_쓴_쪽은_저장본_사용으로_구분한다(captured, tmp_path):
    logging.getLogger().setLevel(logging.DEBUG)
    engine = MockRunner(page_delay=0, sleep=lambda seconds: None)
    engine.fail_at_page = 2  # 1쪽을 저장한 뒤 실패하고, 이어하면 1쪽은 저장본이다
    run_mock_job(tmp_path, (1, 2), engine=engine, fail_then_resume=True)
    lines = [line for line in captured.getvalue().splitlines() if "쪽 완료" in line]
    assert any(line.endswith("쪽 완료: f0 1쪽, 저장본 사용") for line in lines[1:]), lines
    assert any(re.search(r"쪽 완료: f0 1쪽, \d+\.\d초, \$\d\.\d{4}$", line) for line in lines[:1]), lines


def test_여러_쪽이_실패하면_각각_남기고_원인_글과_파일_이름은_남기지_않는다(captured, tmp_path):
    from parser_router.sampling import SamplePage, collect_samples

    pdf = tmp_path / "f0.pdf"
    pdf.write_bytes(pdf_bytes(3))

    def parse(name, page_pdf, key, *, on_job, job_id):
        raise RouterError(f"{SECRET_NAME} {key} 시간 초과")

    def ask(markdown, figures, questions, key):
        raise AssertionError("부르지 않는다")

    with logs.job_context("j_0123abcd" + "0" * 22), pytest.raises(RouterError):
        collect_samples([SamplePage(pdf, 1), SamplePage(pdf, 2), SamplePage(pdf, 3)], "r-1-mini", "r-1", [], KEYS, "jev-key",
                        tmp_path / "store", lambda estimate: True, parse=parse, ask=ask)
    lines = [line for line in captured.getvalue().splitlines() if "쪽 실패" in line]
    assert sorted(re.search(r"쪽 실패: f0 (\d)쪽", line).group(1) for line in lines) == ["1", "2", "3"], lines
    for line in lines:
        assert " - ERROR - " in line and "job=0123abcd" in line
        assert re.search(r"쪽 실패: f0 \d쪽, RouterError \(\w+\.py : \w+\(\) : \d+\)$", line), line
    out = captured.getvalue()
    assert "비밀" not in out and "시간 초과" not in out and KEYS["REDUCTO_API_KEY"] not in out


# ---- 반복 조회 접속 로그 줄이기 ----

@pytest.fixture(autouse=True)
def clean_access_filters():
    yield
    logging.getLogger("uvicorn.access").filters.clear()


def access_lines(monkeypatch, capsys, restore_logging, requests, level=None):
    """uvicorn 설정을 적용한 뒤 접속 로그를 남기고, 찍힌 줄 글을 돌려준다."""
    if level:
        monkeypatch.setenv("LOG_LEVEL", level)
    logs.setup_logging()
    logging.config.dictConfig(logs.uvicorn_log_config())  # uvicorn.run이 뒤에 하는 일
    access = logging.getLogger("uvicorn.access")
    for method, path, status in requests:
        access.info('%s - "%s %s HTTP/%s" %d', "127.0.0.1:5000", method, path, "1.1", status)
    return capsys.readouterr().out


POLLS = [("GET", "/api/me", 200), ("GET", "/api/jobs", 200), ("GET", "/api/jobs/j_0123abcd0123abcd0123abcd0123abcd", 200),
         ("GET", "/api/jobs?x=1", 200), ("GET", "/api/jobs/j_0123abcd0123abcd0123abcd0123abcd?after=7", 200)]
KEPT = [("GET", "/api/me", 401), ("GET", "/api/jobs", 500), ("GET", "/api/jobs/j_0123abcd0123abcd0123abcd0123abcd", 404),
        ("GET", "/api/jobs/j_0123abcd0123abcd0123abcd0123abcd/result", 200), ("GET", "/api/jobs/j_0123abcd0123abcd0123abcd0123abcd/pages", 200),
        ("GET", "/api/parsers", 200), ("POST", "/api/jobs", 202), ("DELETE", "/api/jobs/j_0123abcd0123abcd0123abcd0123abcd", 204)]


def test_성공한_반복_조회는_접속_로그를_찍지_않고_나머지는_찍는다(monkeypatch, capsys, restore_logging):
    out = access_lines(monkeypatch, capsys, restore_logging, [*POLLS, *KEPT])
    lines = out.splitlines()
    assert len(lines) == len(KEPT), out
    for line, (method, path, status) in zip(lines, KEPT, strict=True):  # 실패와 다른 주소, POST·DELETE는 모두 그대로 찍힌다
        assert f'"{method} ' in line and line.endswith(f"HTTP/1.1\" {status}"), line
    assert any("/result HTTP" in line for line in lines) and any("/pages HTTP" in line for line in lines)


def test_LOG_LEVEL이_DEBUG이면_반복_조회도_모두_찍는다(monkeypatch, capsys, restore_logging):
    out = access_lines(monkeypatch, capsys, restore_logging, POLLS, level="DEBUG")
    assert len(out.splitlines()) == len(POLLS)


def test_접속_로그_인자의_모양이_예상과_다르면_그냥_찍는다(monkeypatch, capsys, restore_logging):
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    logs.setup_logging()
    logging.config.dictConfig(logs.uvicorn_log_config())
    access = logging.getLogger("uvicorn.access")
    access.info("GET /api/me 직접 쓴 글")  # 인자가 없다
    access.info("%s %s", "GET", "/api/me")  # 인자가 둘이다
    access.info('%s - "%s %s HTTP/%s" %s', "c", "GET", "/api/me", "1.1", "200")  # 상태가 글이다
    assert len(capsys.readouterr().out.splitlines()) == 3


# ---- 반복 요약 ----

class FakeClock:
    """runner가 쓰는 time.monotonic을 시험이 정한 값으로 바꾼다."""

    now = 0.0

    def monotonic(self):
        return self.now


class ScriptedEngine:
    """정해 둔 이벤트를 정해 둔 시각에 낸다. 한 항목은 (시각, 이벤트)다."""

    kind = "mock"

    def __init__(self, clock, script):
        self.clock, self.script = clock, script

    def estimate(self, samples, cheap, expensive):
        from parser_router.sampling import Estimate

        return Estimate(3, 0.01, 0.02, 0.0)

    def search(self, request, secrets, on_progress, should_stop):
        for at, event in self.script:
            self.clock.now = at
            on_progress(event)
        return {"found": False}


def done(page, cost, parsers=True):
    return {"type": "page_done", "page": page, "pages": 3, "cost_usd": cost, "parser_usd": {"r-1": cost} if parsers else {}, "jev_usd": 0.0}


def start(page):
    return {"type": "page_start", "page": page, "pages": 3}


def summaries(out):
    return [line.split(" - ", 5)[-1] for line in out.splitlines() if "번째 확인 끝" in line]


def run_scripted(monkeypatch, tmp_path, script):
    from parser_router.server import runner

    clock = FakeClock()
    monkeypatch.setattr(runner, "time", clock)
    app = create_app(Settings(CODE, tmp_path), ScriptedEngine(clock, script), ThreadSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        job_id = start_job(client)
        return wait_status(client, job_id, "finished")


def test_반복_요약은_첫_쪽_시작부터_마지막_쪽_완료까지의_시간과_비용_합계다(monkeypatch, captured, tmp_path):
    iteration = {"type": "iteration_start", "iteration": 1, "max_iterations": 3, "questions": 5}
    # 세 쪽을 동시에 시작해 4초, 6초에 두 쪽이 끝나고, 저장본인 쪽은 8초에 끝난다
    script = [(0.0, iteration), (0.0, start(1)), (0.0, start(2)), (0.0, start(3)),
              (4.0, done(1, 0.01)), (6.0, done(2, 0.02)), (8.0, done(3, 0.0, parsers=False)),
              (8.0, {"type": "iteration_done", "iteration": 1, "savings": None})]
    body = run_scripted(monkeypatch, tmp_path, script)
    # 쪽을 동시에 처리하므로 시간은 쪽 시간의 합(4+6+8)이 아니라 첫 시작(0초)부터 마지막 완료(8초)까지다
    assert summaries(captured.getvalue()) == ["1번째 확인 끝: 쪽 3개(저장본 1개), 8.0초, $0.0300"]
    assert [event["type"] for event in body["events"]].count("page_done") == 3  # 이벤트는 그대로 저장된다


def test_반복마다_값을_새로_세고_모두_저장본이면_그렇게_적는다(monkeypatch, captured, tmp_path):
    def iteration(number, kind="iteration_start"):
        return {"type": kind, "iteration": number, "max_iterations": 3, "questions": 5, "savings": None}

    script = [(0.0, iteration(1)), (0.0, start(1)), (3.0, done(1, 0.01)), (3.0, start(2)), (9.0, done(2, 0.02)),
              (9.0, start(3)), (10.0, done(3, 0.03)), (10.0, iteration(1, "iteration_done")),
              (20.0, iteration(2)), (20.0, start(1)), (20.0, done(1, 0.0, parsers=False)), (20.0, start(2)), (20.0, done(2, 0.0, parsers=False)),
              (20.0, start(3)), (20.0, done(3, 0.0, parsers=False)), (20.0, iteration(2, "iteration_done"))]
    run_scripted(monkeypatch, tmp_path, script)
    # 1번째: 첫 시작 0초부터 마지막 완료 10초까지, 비용 합계 $0.0600. 2번째는 다시 센다
    assert summaries(captured.getvalue()) == [
        "1번째 확인 끝: 쪽 3개, 10.0초, $0.0600",
        "2번째 확인 끝: 쪽 3개, 모두 저장본 사용",
    ]


def test_모의_엔진은_반복마다_요약_한_줄만_INFO로_남기고_쪽_완료는_DEBUG에서만_찍힌다(captured, tmp_path):
    run_mock_job(tmp_path, (1, 2, 3), iterations=2)
    out = captured.getvalue()
    assert "쪽 완료" not in out  # INFO에서는 안 찍힌다
    lines = summaries(out)
    assert len(lines) == 2 and lines[0].startswith("1번째 확인 끝: 쪽 3개, ") and lines[1].startswith("2번째 확인 끝: 쪽 3개, ")
    assert re.fullmatch(r"\d번째 확인 끝: 쪽 3개, \d+\.\d초, \$\d\.\d{4}", lines[0])
    assert SECRET_NAME not in out


def test_LOG_LEVEL이_WARNING이어도_요약의_값은_그대로_센다(monkeypatch, captured, tmp_path):
    logging.getLogger().setLevel(logging.WARNING)  # 요약도 안 찍히지만 작업은 멀쩡히 끝난다
    iteration = {"type": "iteration_start", "iteration": 1, "max_iterations": 3, "questions": 5}
    script = [(0.0, iteration), (0.0, start(1)), (2.0, done(1, 0.01)), (2.0, {"type": "iteration_done", "iteration": 1, "savings": None})]
    body = run_scripted(monkeypatch, tmp_path, script)
    assert summaries(captured.getvalue()) == [] and body["status"] == "finished"


def test_끝_줄은_규칙을_찾았는지_못_찾았는지_적는다(captured, tmp_path):
    run_mock_job(tmp_path / "found", (1, 2))
    run_mock_job(tmp_path / "missing", (1, 2), engine=MockRunner(page_delay=0, sleep=lambda seconds: None, found=False))
    ends = [line.split(" - ", 5)[-1] for line in captured.getvalue().splitlines() if "작업 끝남" in line]
    assert ends == ["작업 끝남: 규칙 찾음", "작업 끝남: 규칙 못 찾음"]
    assert "found=" not in captured.getvalue()

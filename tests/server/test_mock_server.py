"""모의 서버(`python -m parser_router.server.mock_server`). 키 없이 돌고, 요금·차감이 없고, 진짜 서버의 폴더와 섞이지 않는다."""

import pytest
from fastapi.testclient import TestClient
from server_helpers import CODE, start_job, wait_status

import parser_router.server.mock_server as entry
from parser_router.server.config import DATA_DIR_ENV, DEFAULT_DATA_DIR, MOCK_DATA_DIR


@pytest.fixture
def served(tmp_path, monkeypatch):
    """모의 서버를 uvicorn 없이 만들어 앱을 돌려준다. 키 환경 변수와 진짜 저장 폴더 환경 변수를 일부러 둔다."""
    monkeypatch.chdir(tmp_path)  # data/server-mock이 임시 폴더 안에 생긴다
    monkeypatch.setenv("PARSER_ROUTER_ACCESS_CODE", CODE)
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "real-data"))
    for name in ("REDUCTO_API_KEY", "LLAMA_CLOUD_API_KEY", "JEV_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, f"must-not-be-read-{name}")
    captured = []
    monkeypatch.setattr(entry, "setup_logging", lambda: None)
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, **kwargs: captured.append((app, kwargs)))
    entry.main()
    return captured[0]


def test_모의_서버는_mock_엔진이고_키를_읽지_않는다(served):
    app, _ = served
    services = app.state.services
    assert services.engine.kind == "mock"
    assert dict(services.settings.keys) == {}  # 환경 변수에 키가 있어도 읽지 않는다


def test_모의_서버는_진짜_폴더와_다른_폴더를_쓴다(served, tmp_path):
    app, _ = served
    assert MOCK_DATA_DIR != DEFAULT_DATA_DIR
    assert app.state.services.settings.data_dir.as_posix() == MOCK_DATA_DIR
    assert (tmp_path / MOCK_DATA_DIR / "app.db").is_file()
    assert not (tmp_path / "real-data").exists()  # PARSER_ROUTER_DATA_DIR은 쓰지 않는다
    assert not (tmp_path / DEFAULT_DATA_DIR).exists()


def test_모의_서버는_기본_포트_8001이고_이_컴퓨터에서만_받는다(served):
    _, kwargs = served
    assert kwargs["port"] == 8001 and kwargs["host"] == "127.0.0.1"


def test_모의_서버는_키_없이_작업이_끝나고_요금도_차감도_없다(served):
    app, _ = served
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        assert client.get("/api/parsers").json()["engine"] == "mock"
        job_id = start_job(client)  # 서버에 키가 없어도 503이 아니다
        assert wait_status(client, job_id, "finished")["status"] == "finished"
        me = client.get("/api/me").json()
        assert me["spent_usd"] == 0 and me["remaining_usd"] == me["limit_usd"]
        app.state.services.db.set_limit("default", 0.0)  # 한도가 0이어도 막지 않는다
        assert wait_status(client, start_job(client), "finished")["status"] == "finished"


def test_접속_코드가_없으면_모의_서버도_뜨지_않는다(monkeypatch):
    monkeypatch.delenv("PARSER_ROUTER_ACCESS_CODE", raising=False)
    with pytest.raises(RuntimeError):
        entry.mock_settings()

import pytest
from fastapi.testclient import TestClient
from server_helpers import CODE, SERVER_KEYS, Gate

from parser_router.server.app import create_app
from parser_router.server.config import Settings
from parser_router.server.mock_runner import MockRunner
from parser_router.server.runner import ThreadSubmitter


@pytest.fixture
def gate():
    gate = Gate()
    yield gate
    gate.open()  # 시험이 실패해도 작업 스레드가 남지 않게 한다


@pytest.fixture
def engine():
    return MockRunner(page_delay=0, sleep=lambda seconds: None)


@pytest.fixture
def client(tmp_path, engine):
    app = create_app(Settings(CODE, tmp_path, keys=SERVER_KEYS), engine, ThreadSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        yield client

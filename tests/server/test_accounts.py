"""접속 코드마다 계정이 따로다. 자기 업로드와 작업만 보이고, 남의 것은 있는지도 알려 주지 않는다(404)."""

import pytest
from fastapi.testclient import TestClient
from server_helpers import (
    CODE,
    SERVER_KEYS,
    job_body,
    pages_of,
    start_job,
    upload,
    wait_status,
)
from test_api import error_of
from test_real_engine import Fakes

from parser_router.server.app import create_app
from parser_router.server.config import Settings
from parser_router.server.engine import RealEngine
from parser_router.server.mock_runner import MockRunner
from parser_router.server.runner import ThreadSubmitter

OTHER = "other-access-code"


@pytest.fixture
def two(tmp_path):
    """같은 서버, 다른 코드 두 사람. 모의 실행기."""
    app = create_app(Settings(CODE, tmp_path, keys=SERVER_KEYS), MockRunner(page_delay=0, sleep=lambda s: None), ThreadSubmitter())
    app.state.services.db.add_user("other", OTHER)
    with TestClient(app, headers={"X-Access-Code": CODE}) as mine, TestClient(app, headers={"X-Access-Code": OTHER}) as other:
        yield mine, other


def test_모르는_코드는_401이다(two):
    mine, _ = two
    for headers in ({"X-Access-Code": "nope"}, {}):
        assert mine.get("/api/me", headers=headers or {"X-Access-Code": ""}).status_code == 401


def test_남의_업로드는_추정_작업_시작_삭제_모두_404(two):
    mine, other = two
    upload_id = upload(mine)
    estimate = {"upload_id": upload_id, "pages": pages_of(), "cheap": "r-1-mini", "expensive": "r-1"}
    error_of(other.post("/api/estimate", json=estimate), 404, "not_found")
    error_of(other.post("/api/jobs", json=job_body(upload_id)), 404, "not_found")
    error_of(other.delete(f"/api/uploads/{upload_id}"), 404, "not_found")
    assert mine.post("/api/estimate", json=estimate).status_code == 200  # 내 것은 그대로 쓸 수 있다
    assert other.get("/api/jobs").json() == {"jobs": []}  # 요청이 거절돼 작업이 만들어지지 않았다


def test_남의_작업은_모든_요청이_404이고_목록에_안_보인다(two):
    mine, other = two
    job_id = start_job(mine)
    wait_status(mine, job_id, "finished")
    page_id = mine.get(f"/api/jobs/{job_id}/pages").json()["pages"][0]["page_id"]
    for method, path, body in [
        ("get", f"/api/jobs/{job_id}", None),
        ("post", f"/api/jobs/{job_id}/stop", None),
        ("post", f"/api/jobs/{job_id}/resume", {"accepted_estimate_usd": 1.0}),
        ("get", f"/api/jobs/{job_id}/result", None),
        ("get", f"/api/jobs/{job_id}/pages", None),
        ("get", f"/api/jobs/{job_id}/pages/{page_id}", None),
        ("get", f"/api/jobs/{job_id}/pages/{page_id}/image", None),
        ("delete", f"/api/jobs/{job_id}", None),
    ]:
        response = getattr(other, method)(path, **({"json": body} if body else {}))
        error_of(response, 404, "not_found")
    assert other.get("/api/jobs").json() == {"jobs": []}
    assert [job["job_id"] for job in mine.get("/api/jobs").json()["jobs"]] == [job_id]
    assert mine.get(f"/api/jobs/{job_id}").json()["status"] == "finished"  # 남이 지우려 해도 그대로다


def test_남의_작업_번호와_없는_번호는_같은_응답이다(two):
    mine, other = two
    job_id = start_job(mine)
    wait_status(mine, job_id, "finished")
    theirs = other.get(f"/api/jobs/{job_id}")
    missing = other.get("/api/jobs/j_" + "0" * 32)
    assert theirs.status_code == missing.status_code == 404 and theirs.json() == missing.json()


def test_계정마다_사용액과_한도가_따로다(tmp_path):
    fakes = Fakes()
    app = create_app(Settings(CODE, tmp_path, SERVER_KEYS), RealEngine(fakes.collect, fakes.generate), ThreadSubmitter())
    app.state.services.db.add_user("other", OTHER, 0.5)
    with TestClient(app, headers={"X-Access-Code": CODE}) as mine, TestClient(app, headers={"X-Access-Code": OTHER}) as other:
        wait_status(other, start_job(other), "finished")
        assert mine.get("/api/me").json()["spent_usd"] == 0
        spent = other.get("/api/me").json()
        assert spent["name"] == "other" and spent["limit_usd"] == 0.5 and spent["spent_usd"] > 0
        assert spent["remaining_usd"] == pytest.approx(0.5 - spent["spent_usd"], abs=1e-6)

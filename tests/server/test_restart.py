"""서버를 껐다 켜도(같은 데이터 폴더로 앱을 새로 만들어도) 작업과 결과가 남고, 돌던 작업은 stopped가 되어 이어할 수 있다."""

import pytest
from fastapi.testclient import TestClient
from server_helpers import (
    CODE,
    SERVER_KEYS,
    ManualSubmitter,
    job_body,
    start_job,
    upload,
    wait_status,
)
from test_real_engine import Fakes

from parser_router.server import store as states
from parser_router.server.app import create_app
from parser_router.server.config import Settings
from parser_router.server.engine import RealEngine
from parser_router.server.mock_runner import MockRunner
from parser_router.server.runner import ThreadSubmitter
from parser_router.server.store import RESTARTED, job_cost


def fake_app(data_dir, submitter=None):
    return create_app(Settings(CODE, data_dir, keys=SERVER_KEYS), MockRunner(page_delay=0, sleep=lambda s: None), submitter or ThreadSubmitter())


def open_client(app):
    return TestClient(app, headers={"X-Access-Code": CODE})


def test_끝난_작업의_결과와_목록과_업로드가_다시_켜도_남는다(tmp_path):
    with open_client(fake_app(tmp_path)) as first:
        upload_id = upload(first)
        job_id = start_job(first, upload_id=upload_id)
        before = wait_status(first, job_id, "finished")
        result = first.get(f"/api/jobs/{job_id}/result").json()
        listed = first.get("/api/jobs").json()
    with open_client(fake_app(tmp_path)) as second:
        after = second.get(f"/api/jobs/{job_id}").json()
        assert after["status"] == "finished" and after["events"] == before["events"] and after["progress"] == before["progress"]
        assert second.get(f"/api/jobs/{job_id}/result").json() == result
        assert second.get("/api/jobs").json() == listed and listed["jobs"][0]["job_id"] == job_id
        assert second.get(f"/api/jobs/{job_id}/pages").json()["pages"]
        assert second.post("/api/estimate", json={"upload_id": upload_id, "pages": job_body(upload_id)["pages"], "cheap": "r-1-mini", "expensive": "r-1"}).status_code == 200


@pytest.mark.parametrize("state", [states.QUEUED, states.RUNNING, states.STOPPING])
def test_돌던_작업은_다시_켜면_stopped이고_이어하기로_끝낼_수_있다(tmp_path, state):
    submitter = ManualSubmitter()
    with open_client(fake_app(tmp_path, submitter)) as first:
        job_id = start_job(first)  # 받아 두기만 해서 queued다
        store = first.app.state.services.store
        if state == states.RUNNING:
            store.transition(job_id, (states.QUEUED,), states.RUNNING)
        elif state == states.STOPPING:
            store.request_stop(job_id)
    with open_client(fake_app(tmp_path)) as second:
        body = second.get(f"/api/jobs/{job_id}").json()
        assert body["status"] == "stopped" and body["error"] == RESTARTED
        assert second.post(f"/api/jobs/{job_id}/resume", json={"accepted_estimate_usd": 1.0}).status_code == 202
        assert wait_status(second, job_id, "finished")["status"] == "finished"
        assert second.get(f"/api/jobs/{job_id}/result").status_code == 200


def test_끝난_작업과_실패한_작업은_다시_켜도_상태가_바뀌지_않는다(tmp_path):
    with open_client(fake_app(tmp_path)) as first:
        job_id = start_job(first)
        wait_status(first, job_id, "finished")
    with open_client(fake_app(tmp_path)) as second:
        assert second.get(f"/api/jobs/{job_id}").json()["status"] == "finished"


def test_다시_켜도_사용액과_한도가_남는다(tmp_path):
    fakes = Fakes()
    real = lambda: create_app(Settings(CODE, tmp_path, SERVER_KEYS), RealEngine(fakes.collect, fakes.generate), ThreadSubmitter())
    with open_client(real()) as first:
        first.app.state.services.db.set_limit("default", 0.5)
        wait_status(first, start_job(first), "finished")
        mine = first.get("/api/me").json()
    with open_client(real()) as second:
        assert second.get("/api/me").json() == mine and mine["limit_usd"] == 0.5 and mine["spent_usd"] > 0


def test_꺼지기_직전에_쓴_비용은_다시_켤_때_차감한다(tmp_path):
    """작업 중에 서버가 죽어 차감 못 한 비용을, 폴더 기록을 보고 다시 켤 때 더한다."""
    fakes = Fakes()
    real = lambda: create_app(Settings(CODE, tmp_path, SERVER_KEYS), RealEngine(fakes.collect, fakes.generate), ThreadSubmitter())
    with open_client(real()) as first:
        job_id = start_job(first)
        wait_status(first, job_id, "finished")
        services = first.app.state.services
        expected = job_cost(services.store.view(job_id).store_dir) + services.store.view(job_id).progress["question_gen_usd"]
        with services.db.open() as db:  # 죽은 것처럼: 돌던 채로 남고, 차감 기록이 없다
            db.execute("UPDATE jobs SET status = 'running', charged_usd = 0, progress = '{}'")
            db.execute("UPDATE users SET spent_usd = 0")
    with open_client(real()) as second:
        assert second.get(f"/api/jobs/{job_id}").json()["status"] == "stopped"
        assert second.get("/api/me").json()["spent_usd"] == pytest.approx(job_cost(second.app.state.services.store.view(job_id).store_dir), abs=1e-6)
        assert second.get("/api/me").json()["spent_usd"] > 0 and expected > 0

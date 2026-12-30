"""계정 한도(누적 사용액). real 엔진일 때만 비용을 차감하고 한도를 검사한다. 파서·Jev 호출은 모두 가짜다."""

import dataclasses
import logging
import threading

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
from test_api import error_of
from test_real_engine import Fakes

from parser_router.sampling import Estimate
from parser_router.server import runner
from parser_router.server.app import create_app
from parser_router.server.config import Settings
from parser_router.server.engine import RealEngine, SearchStopped
from parser_router.server.mock_runner import MockRunner
from parser_router.server.runner import LIMIT_REASON, ThreadSubmitter
from parser_router.server.store import job_cost

# 3쪽 작업(r-1-mini → r-1)의 추정은 $0.03401, 한 쪽은 약 $0.0113, 질문 만들기 한 번은 $0.001


@pytest.fixture
def real_app(tmp_path):
    fakes = Fakes()
    app = create_app(Settings(CODE, tmp_path, SERVER_KEYS), RealEngine(fakes.collect, fakes.generate), ThreadSubmitter())
    app.state.fakes = fakes
    return app


@pytest.fixture
def client(real_app):
    with TestClient(real_app, headers={"X-Access-Code": CODE}) as client:
        yield client


def services(client):
    return client.app.state.services


def set_limit(client, usd):
    assert services(client).db.set_limit("default", usd)


def me(client):
    return client.get("/api/me").json()


def spent_in_folder(client, job_id):
    """작업 폴더 기록에 있는 파서·Jev 비용에 질문 만들기 비용을 더한 값."""
    view = services(client).store.view(job_id)
    return job_cost(view.store_dir) + view.progress.get("question_gen_usd", 0.0)


def test_내_정보는_이름과_한도와_사용액을_알린다(client):
    assert me(client) == {"name": "default", "limit_usd": 5.0, "spent_usd": 0, "remaining_usd": 5.0}


def test_남은_한도보다_추정이_크면_시작을_거절하고_작업을_만들지_않는다(client):
    set_limit(client, 0.02)
    response = client.post("/api/jobs", json=job_body(upload(client)))
    error_of(response, 422, "limit_exceeded")
    assert "0.0200" in response.json()["error"]["message"]
    assert client.get("/api/jobs").json() == {"jobs": []}
    assert client.app.state.fakes.calls == 0  # 유료 호출이 나가지 않았다


def test_모의_실행기는_차감도_한도_검사도_하지_않는다(tmp_path):
    app = create_app(Settings(CODE, tmp_path, keys=SERVER_KEYS), MockRunner(page_delay=0, sleep=lambda s: None), ThreadSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        set_limit(client, 0.0)
        wait_status(client, start_job(client), "finished")
        assert me(client)["spent_usd"] == 0


def test_끝난_작업은_쓴_만큼_차감한다(client):
    job_id = start_job(client)
    assert wait_status(client, job_id, "finished")["status"] == "finished"
    assert me(client)["spent_usd"] == pytest.approx(spent_in_folder(client, job_id), abs=1e-6)
    assert 0.03 < me(client)["spent_usd"] < 0.04


@pytest.mark.usefixtures("sequential")
def test_도중에_한도가_모자라면_쪽_사이에서_멈추고_안내_글을_남긴다(client):
    fakes = client.app.state.fakes
    original = fakes.parse

    def parse(*args, **kwargs):
        if fakes.calls == 0:
            set_limit(client, 0.015)  # 첫 쪽을 처리하는 동안 한도가 줄었다(다른 작업의 사용 등)
        return original(*args, **kwargs)

    fakes.parse = parse
    fakes.collect = fakes.collect.__class__(fakes.collect.func, parse=parse, ask=fakes.ask)
    client.app.state.services.engine._overrides["collect"] = fakes.collect
    job_id = start_job(client)
    body = wait_status(client, job_id, "stopped")
    assert body["error"] == LIMIT_REASON and body["events"][-1]["type"] == "stopped" and body["events"][-1]["stop_reason"] == LIMIT_REASON
    assert body["progress"]["page"] == 1  # 한 쪽만 처리하고 멈췄다
    assert me(client)["spent_usd"] == pytest.approx(spent_in_folder(client, job_id), abs=1e-6) and me(client)["spent_usd"] > 0
    error_of(client.get(f"/api/jobs/{job_id}/result"), 409, "conflict")


def test_반복이_끝난_뒤_한도가_모자라면_질문_만들기_호출_전에_멈춘다(client):
    set_limit(client, 0.04)  # 추정($0.034)은 들어가지만 한 쪽($0.0113)을 더 쓸 여유가 없다
    job_id = start_job(client)
    body = wait_status(client, job_id, "stopped")
    assert body["error"] == LIMIT_REASON and body["progress"]["iteration"] == 1
    assert client.app.state.fakes.generate_keys == []  # 질문 만들기(유료)를 부르지 않았다
    assert me(client)["spent_usd"] <= 0.04


@pytest.mark.usefixtures("sequential")
def test_한도로_멈춘_작업은_여유가_없으면_이어하기를_거절하고_늘리면_이어하고_두_번_차감하지_않는다(client):
    set_limit(client, 0.04)
    job_id = start_job(client)
    wait_status(client, job_id, "stopped")
    spent_before = me(client)["spent_usd"]
    error_of(client.post(f"/api/jobs/{job_id}/resume", json={"accepted_estimate_usd": 1.0}), 422, "limit_exceeded")
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "stopped" and me(client)["spent_usd"] == spent_before
    set_limit(client, 1.0)
    assert client.post(f"/api/jobs/{job_id}/resume", json={"accepted_estimate_usd": 1.0}).status_code == 202
    wait_status(client, job_id, "finished")
    # 저장된 쪽은 다시 부르지 않았으니 처음부터 끝까지 한 번에 돌린 것과 같은 금액이다
    assert me(client)["spent_usd"] == pytest.approx(spent_in_folder(client, job_id), abs=1e-6)
    services(client).store.charge(job_id)  # 한 번 더 불러도
    assert me(client)["spent_usd"] == pytest.approx(spent_in_folder(client, job_id), abs=1e-6)


@pytest.mark.usefixtures("sequential")
def test_실패해도_받은_결과의_비용은_차감한다(client):
    client.app.state.fakes.fail_on_call = 3  # 첫 쪽(파서 2번)은 끝나고 둘째 쪽 첫 호출에서 실패
    job_id = start_job(client)
    wait_status(client, job_id, "failed")
    assert me(client)["spent_usd"] == pytest.approx(spent_in_folder(client, job_id), abs=1e-6)
    assert 0.011 <= me(client)["spent_usd"] < 0.025  # 둘째 쪽은 함께 부른 다른 파서의 비용까지


def test_사용자가_중단해도_쓴_만큼_차감한다(client):
    fakes = client.app.state.fakes
    store = services(client).store
    original = fakes.parse

    def parse(*args, **kwargs):
        if fakes.calls == 2:  # 둘째 쪽을 부르기 직전에 사용자가 중단을 누른다
            store.request_stop(job_id)
        return original(*args, **kwargs)

    job_id = None
    fakes.collect = fakes.collect.__class__(fakes.collect.func, parse=parse, ask=fakes.ask)
    services(client).engine._overrides["collect"] = fakes.collect
    job_id = start_job(client)
    wait_status(client, job_id, "stopped")
    assert me(client)["spent_usd"] == pytest.approx(spent_in_folder(client, job_id), abs=1e-6) and me(client)["spent_usd"] > 0


def test_작업을_지워도_사용액은_그대로다(client):
    job_id = start_job(client)
    wait_status(client, job_id, "finished")
    spent = me(client)["spent_usd"]
    assert client.delete(f"/api/jobs/{job_id}").status_code == 204
    assert me(client)["spent_usd"] == spent and spent > 0


def test_도는_작업이_잡아_둔_금액만큼_다른_시작도_줄어든다(tmp_path):
    submitter = ManualSubmitter()
    app = create_app(Settings(CODE, tmp_path, SERVER_KEYS), RealEngine(), submitter)
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        set_limit(client, 0.05)  # 추정 하나($0.034)는 들어가지만 둘은 안 들어간다
        first = start_job(client)
        assert client.get(f"/api/jobs/{first}").json()["status"] == "queued"
        error_of(client.post("/api/jobs", json=job_body(upload(client))), 422, "limit_exceeded")
        assert len(client.get("/api/jobs").json()["jobs"]) == 1
        assert me(client)["spent_usd"] == 0  # 잡아 둔 금액은 사용액이 아니다


def test_한도를_확인하지_못하면_멈춘다(client, monkeypatch, caplog):
    caplog.set_level(logging.ERROR)
    db = services(client).db
    real_user = db.user
    calls = []

    def broken(user_id):
        calls.append(1)
        if len(calls) > 1:  # 시작 검사는 통과시키고, 작업 중 확인에서 실패한다
            raise RuntimeError("database is locked")
        return real_user(user_id)

    monkeypatch.setattr(db, "user", broken)
    job_id = start_job(client)
    body = wait_status(client, job_id, "stopped")
    assert body["error"] == LIMIT_REASON and body["progress"]["page"] == 1
    assert "한도 확인 실패" in caplog.text


class HoldingEngine:
    """작업마다 쪽 하나를 처리 중(page_start)으로 두고, 둘이 모두 처리 중일 때 should_stop을 한 번씩 묻는다."""

    kind = "real"

    def __init__(self):
        self.barrier = threading.Barrier(2, timeout=5)
        self.answers = []

    def estimate(self, samples, cheap, expensive):
        return Estimate(1, 0.01, 0.02, 0.0)  # 한 쪽 $0.03

    def search(self, request, secrets, on_progress, should_stop):
        on_progress({"type": "page_start", "page": 1, "pages": 1})
        self.barrier.wait()  # 두 작업 모두 한 쪽씩 처리 중이다
        stop = should_stop()
        self.answers.append(stop)
        self.barrier.wait()
        on_progress({"type": "page_done", "page": 1, "pages": 1, "cost_usd": 0.0})
        if stop:
            raise SearchStopped
        return {"found": False}


def test_한도_검사는_같은_계정의_다른_작업이_처리_중인_쪽도_센다(tmp_path):
    engine = HoldingEngine()
    app = create_app(Settings(CODE, tmp_path, SERVER_KEYS), engine, ThreadSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        set_limit(client, 0.07)  # 시작 검사(2 × $0.03)는 들어가고, 쪽 3개($0.09)는 안 들어간다
        first, second = start_job(client), start_job(client)
        for job_id in (first, second):
            assert wait_status(client, job_id, "stopped")["error"] == LIMIT_REASON
    assert engine.answers == [True, True]  # 자기 쪽만 세면 2개($0.06)라 둘 다 통과한다
    assert runner._slots == {}  # 끝난 작업의 자리는 남지 않는다


def test_중복_이어하기의_두_번째_요청은_예약액을_덮어쓰지_않는다(tmp_path):
    app = create_app(Settings(CODE, tmp_path, SERVER_KEYS), RealEngine(), ManualSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        store = services(client).store
        job_id = start_job(client)
        assert store.transition(job_id, ("queued",), "stopped")
        assert client.post(f"/api/jobs/{job_id}/resume", json={"accepted_estimate_usd": 1.0}).status_code == 202
        store.reserve(job_id, 0.5)  # 첫 요청이 잡은 값을 알아볼 수 있게 바꿔 둔다
        real_view = store.view
        # 두 요청이 모두 상태 검사를 지난 뒤 전환에서 갈리는 경우: 두 번째는 멈춘 작업으로 본다
        store.view = lambda *args, **kwargs: dataclasses.replace(real_view(*args, **kwargs), status="stopped")
        error_of(client.post(f"/api/jobs/{job_id}/resume", json={"accepted_estimate_usd": 1.0}), 409, "conflict")
        store.view = real_view
        assert store.reserved_usd(real_view(job_id).user_id) == pytest.approx(0.5)  # 첫 요청이 잡은 값 그대로


class OnePageEngine:
    kind = "real"

    def estimate(self, samples, cheap, expensive):
        return Estimate(1, 0.01, 0.02, 0.0)

    def search(self, request, secrets, on_progress, should_stop):
        on_progress({"type": "page_start", "page": 1, "pages": 1})
        on_progress({"type": "page_done", "page": 1, "pages": 1, "cost_usd": 0.0})
        return {"found": False}


def run_one_page_job(tmp_path, charge_error=None):
    """차감(store.charge)을 부를 때마다 (표에 이 작업이 있는지, 잡은 쪽 수)를 적어 돌려준다."""
    app = create_app(Settings(CODE, tmp_path, SERVER_KEYS), OnePageEngine(), ThreadSubmitter())
    held = []
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        store = services(client).store
        real_charge = store.charge

        def charge(job_id, *args):
            mine = runner._slots.get(1, {})
            held.append((job_id in mine, mine.get(job_id, 0)))
            if charge_error and len(held) == 3:  # page_start, page_done 뒤에 이어 작업 끝의 차감
                raise charge_error
            real_charge(job_id, *args)

        store.charge = charge
        job_id = start_job(client)
        wait_status(client, job_id, "finished", "failed")
    return held


def test_쪽_자리는_차감이_끝난_뒤에_푼다(tmp_path):
    held = run_one_page_job(tmp_path)
    # page_start 때 1쪽, page_done의 차감 때도 아직 1쪽, 작업 끝의 차감 때는 쪽은 풀렸지만 작업 몫은 아직 표에 있다
    assert held == [(True, 1), (True, 1), (True, 0)]
    assert runner._slots == {}


def test_작업_끝의_차감이_실패해도_자리는_반드시_뺀다(tmp_path):
    held = run_one_page_job(tmp_path, charge_error=RuntimeError("database is locked"))
    assert held == [(True, 1), (True, 1), (True, 0)]
    assert runner._slots == {}

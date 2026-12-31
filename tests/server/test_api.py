import json

import pytest
from fastapi.testclient import TestClient
from server_helpers import (
    ALL_SECRETS,
    ANTHROPIC_KEY,
    CODE,
    JEV_KEY,
    KEYS,
    SERVER_KEYS,
    job_body,
    pages_of,
    pdf_bytes,
    start_job,
    upload,
    wait_status,
)

import parser_router.server.app as app_module
from parser_router.server.app import create_app
from parser_router.server.config import MAX_CONCURRENT_JOBS, Settings
from parser_router.server.engine import RealEngine
from parser_router.server.mock_runner import MockRunner
from parser_router.server.runner import ThreadSubmitter


def error_of(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"} and body["error"]["code"] == code and body["error"]["message"]


# --- 접속 코드 ---


def test_접속_코드가_없거나_틀리면_401(client):
    for headers in ({"X-Access-Code": ""}, {"X-Access-Code": "wrong-code"}):
        error_of(client.get("/api/parsers", headers=headers), 401, "unauthorized")
    client.headers.pop("X-Access-Code")
    error_of(client.get("/api/parsers"), 401, "unauthorized")
    assert client.get("/api/parsers", headers={"X-Access-Code": CODE}).status_code == 200


def test_접속_코드_검사가_본문_검사보다_먼저다(client):
    client.headers.pop("X-Access-Code")
    error_of(client.post("/api/jobs", json={"tolerance": 99}), 401, "unauthorized")


# --- 1. 파서 목록 ---


def test_파서_목록(client):
    body = client.get("/api/parsers").json()
    assert {p["name"] for p in body["parsers"]} == {"r-1-mini", "r-1", "llamaparse-agentic-plus"}
    mini = next(p for p in body["parsers"] if p["name"] == "r-1-mini")
    assert mini == {"name": "r-1-mini", "key_name": "REDUCTO_API_KEY", "cost_per_page": 0.001}
    assert "jev_key_name" not in body and "anthropic_key_name" not in body  # 사용자가 키를 넣지 않는다


# --- 2. 업로드 ---


def test_업로드는_쪽_수를_알려_준다(client):
    response = client.post("/api/uploads", files=[("files", ("a.pdf", pdf_bytes(3), "application/pdf")), ("files", ("b.pdf", pdf_bytes(5), "application/pdf"))])
    assert response.status_code == 200
    body = response.json()
    assert body["upload_id"].startswith("u_") and len(body["upload_id"]) >= 34  # 128비트 이상
    assert body["files"] == [{"name": "a.pdf", "pages": 3}, {"name": "b.pdf", "pages": 5}]


def test_PDF가_아니면_400(client):
    error_of(client.post("/api/uploads", files=[("files", ("a.pdf", b"not a pdf", "application/pdf"))]), 400, "bad_request")


def test_파일이_없으면_400(client):
    error_of(client.post("/api/uploads"), 400, "bad_request")


def test_같은_이름의_파일이_둘이면_400(client):
    files = [("files", ("a.pdf", pdf_bytes(), "application/pdf"))] * 2
    error_of(client.post("/api/uploads", files=files), 400, "bad_request")


def test_파일이_크면_413(client, monkeypatch):
    monkeypatch.setattr(app_module, "MAX_UPLOAD_BYTES", 100)
    error_of(client.post("/api/uploads", files=[("files", ("a.pdf", pdf_bytes(), "application/pdf"))]), 413, "too_large")


def test_업로드_지우기(client):
    upload_id = upload(client)
    assert client.delete(f"/api/uploads/{upload_id}").status_code == 204
    error_of(client.delete(f"/api/uploads/{upload_id}"), 404, "not_found")


def test_작업이_쓰는_업로드는_상태와_상관없이_지울_수_없다(client, engine, gate):
    engine.sleep = gate.sleep
    upload_id = upload(client)
    job_id = start_job(client, upload_id=upload_id)
    gate.entered.acquire(timeout=5)
    error_of(client.delete(f"/api/uploads/{upload_id}"), 409, "conflict")  # 도는 중
    gate.open()
    wait_status(client, job_id, "finished")
    error_of(client.delete(f"/api/uploads/{upload_id}"), 409, "conflict")  # 끝났어도 쪽 그림과 이어하기가 이 PDF를 쓴다
    assert client.get(f"/api/jobs/{job_id}/pages").json()["pages"]  # PDF가 그대로 있다
    assert client.delete(f"/api/jobs/{job_id}").status_code == 204
    assert client.delete(f"/api/uploads/{upload_id}").status_code == 204  # 작업을 지운 뒤에야 지운다


def test_실패하거나_멈춘_작업이_쓰는_업로드도_지울_수_없고_다른_작업이_남아도_거절한다(client, engine):
    engine.fail_at_page = 2
    upload_id = upload(client)
    failed = start_job(client, upload_id=upload_id)
    wait_status(client, failed, "failed")
    engine.fail_at_page = None
    other = start_job(client, upload_id=upload_id)  # 같은 업로드로 만든 두 번째 작업
    wait_status(client, other, "finished")
    error_of(client.delete(f"/api/uploads/{upload_id}"), 409, "conflict")
    assert client.delete(f"/api/jobs/{failed}").status_code == 204
    error_of(client.delete(f"/api/uploads/{upload_id}"), 409, "conflict")  # 아직 하나 남았다
    assert client.delete(f"/api/jobs/{other}").status_code == 204
    assert client.delete(f"/api/uploads/{upload_id}").status_code == 204


def test_경로를_벗어나는_업로드_번호는_404(client, tmp_path):
    secret = tmp_path / "uploads" / "meta.json"  # 업로드 폴더 바깥을 가리켜도 읽히면 안 된다
    secret.parent.mkdir(parents=True, exist_ok=True)
    secret.write_text("[]", encoding="utf-8")
    services = client.app.state.services
    for bad in ("u_..", "u_../..", "u_" + "0" * 31, "u_" + "G" * 32, "x_" + "0" * 32, "u_" + "0" * 32 + "/"):
        with pytest.raises(app_module.ApiError) as raised:
            services.uploads.files(bad)
        assert raised.value.status == 404
        with pytest.raises(app_module.ApiError):
            services.uploads.delete(bad)
    body = {"upload_id": "u_../..", "pages": pages_of(), "cheap": "r-1-mini", "expensive": "r-1"}
    error_of(client.post("/api/estimate", json=body), 404, "not_found")
    assert secret.exists()


def test_깨진_PDF를_올리면_업로드_폴더에_아무것도_남지_않는다(client, tmp_path):
    good = ("files", ("good.pdf", pdf_bytes(), "application/pdf"))
    broken = ("files", ("broken.pdf", b"%PDF-not-really", "application/pdf"))
    error_of(client.post("/api/uploads", files=[good, broken]), 400, "bad_request")
    folder = tmp_path / "uploads"
    assert not folder.exists() or list(folder.iterdir()) == []


def test_업로드_확인_뒤_지워지면_작업을_만들지_않는다(client, engine):
    upload_id = upload(client)
    services = client.app.state.services
    real_estimate = engine.estimate

    def estimate_then_delete(*args):
        result = real_estimate(*args)
        services.uploads.delete(upload_id)  # 검사와 등록 사이에 다른 요청이 지운 경우
        return result

    engine.estimate = estimate_then_delete
    error_of(client.post("/api/jobs", json=job_body(upload_id)), 404, "not_found")
    assert services.store.all_ids() == []


# --- 3. 비용 추정 ---


def test_비용_추정(client):
    upload_id = upload(client)
    body = {"upload_id": upload_id, "pages": pages_of(numbers=(1, 3)), "cheap": "r-1-mini", "expensive": "r-1"}
    estimate = client.post("/api/estimate", json=body).json()
    assert estimate["pages"] == 2
    assert estimate["cheap_usd"] == pytest.approx(0.002)
    assert estimate["expensive_usd"] == pytest.approx(0.02)
    assert estimate["total_usd_approx"] == pytest.approx(0.022 + estimate["jev_usd_approx"], abs=1e-6)
    assert "대략값" in estimate["note"]


@pytest.mark.parametrize(
    ("changes", "status", "code"),
    [
        ({"pages": pages_of(numbers=(1,))}, 400, "bad_request"),  # 최소 2쪽
        ({"pages": pages_of(numbers=(1, 1))}, 400, "bad_request"),  # 같은 쪽 두 번
        ({"pages": pages_of(numbers=(1, 99))}, 400, "bad_request"),  # 없는 쪽
        ({"pages": [{"file": "x.pdf", "page": 1}, {"file": "x.pdf", "page": 2}]}, 400, "bad_request"),  # 없는 파일
        ({"cheap": "r-1"}, 400, "bad_request"),  # 같은 파서
        ({"cheap": "없는-파서"}, 400, "bad_request"),
        ({"upload_id": "u_없음"}, 404, "not_found"),
    ],
)
def test_비용_추정_오류(client, changes, status, code):
    body = {"upload_id": upload(client), "pages": pages_of(), "cheap": "r-1-mini", "expensive": "r-1", **changes}
    error_of(client.post("/api/estimate", json=body), status, code)


def test_샘플이_400쪽을_넘으면_413(client):
    response = client.post("/api/uploads", files=[("files", ("big.pdf", pdf_bytes(401), "application/pdf"))])
    body = {"upload_id": response.json()["upload_id"], "pages": pages_of("big.pdf", range(1, 402)), "cheap": "r-1-mini", "expensive": "r-1"}
    error_of(client.post("/api/estimate", json=body), 413, "too_large")
    body["pages"] = body["pages"][:400]
    assert client.post("/api/estimate", json=body).status_code == 200


# --- 4. 규칙 찾기 시작 ---


def test_작업_시작은_202와_긴_번호를_돌려준다(client, engine, gate):
    engine.sleep = gate.sleep
    response = client.post("/api/jobs", json=job_body(upload(client)))
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued" and body["job_id"].startswith("j_") and len(body["job_id"]) >= 34
    assert JEV_KEY not in response.text


@pytest.mark.parametrize(
    "changes",
    [{"tolerance": 1.5}, {"tolerance": -0.1}, {"max_iterations": 0}, {"max_iterations": 4}, {"accepted_estimate_usd": "많이"}],
)
def test_작업_시작의_값이_틀리면_400(client, changes):
    response = client.post("/api/jobs", json=job_body(upload(client), **changes))
    error_of(response, 400, "bad_request")


def _real_client(tmp_path, keys):
    app = create_app(Settings(CODE, tmp_path, keys), RealEngine(), ThreadSubmitter())
    return TestClient(app, headers={"X-Access-Code": CODE})


def test_서버에_키가_없으면_real은_503이고_이름은_로그에만(tmp_path, caplog):
    keys = {"REDUCTO_API_KEY": KEYS["REDUCTO_API_KEY"], "JEV_API_KEY": JEV_KEY}  # LlamaParse 키가 없다
    with _real_client(tmp_path, keys) as client:
        response = client.post("/api/jobs", json=job_body(upload(client), cheap="r-1-mini", expensive="llamaparse-agentic-plus"))
        error_of(response, 503, "server_keys_missing")
        assert "LLAMA_CLOUD_API_KEY" not in response.text and KEYS["REDUCTO_API_KEY"] not in response.text
        assert "LLAMA_CLOUD_API_KEY" in caplog.text and KEYS["REDUCTO_API_KEY"] not in caplog.text
        assert client.get("/api/jobs").json() == {"jobs": []}  # 작업이 만들어지지 않았다


def test_요청에_담긴_키는_무시하고_서버_키만_쓴다(tmp_path):
    seen = []

    class Spy(MockRunner):
        def search(self, request, secrets, on_progress, should_stop):
            seen.append(secrets)
            return super().search(request, secrets, on_progress, should_stop)

    app = create_app(Settings(CODE, tmp_path, keys=SERVER_KEYS), Spy(page_delay=0, sleep=lambda s: None), ThreadSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        body = job_body(upload(client), keys={"REDUCTO_API_KEY": "rk-from-request"}, jev_key="jev-from-request", anthropic_key="ant-from-request")
        job_id = client.post("/api/jobs", json=body).json()["job_id"]
        wait_status(client, job_id, "finished")
    assert seen[0].jev_key == JEV_KEY and seen[0].anthropic_key == ANTHROPIC_KEY and seen[0].keys["REDUCTO_API_KEY"] == KEYS["REDUCTO_API_KEY"]


def test_검증_오류_응답은_입력_값을_되돌려_주지_않는다(client):
    response = client.post("/api/jobs", json=job_body(upload(client), tolerance=5))
    error_of(response, 400, "bad_request")
    assert all(secret not in response.text for secret in ALL_SECRETS)
    assert "tolerance" in response.json()["error"]["message"]


def test_확인한_금액보다_추정이_커지면_422(client, engine):
    upload_id = upload(client)
    body = {"upload_id": upload_id, "pages": pages_of(), "cheap": "r-1-mini", "expensive": "r-1"}
    total = client.post("/api/estimate", json=body).json()["total_usd_approx"]
    engine.estimate_scale = 2.0  # 확인한 뒤 추정이 커졌다
    error_of(client.post("/api/jobs", json=job_body(upload_id, accepted_estimate_usd=total)), 422, "estimate_changed")
    engine.estimate_scale = 1.0
    assert client.post("/api/jobs", json=job_body(upload_id, accepted_estimate_usd=total)).status_code == 202


# --- 5. 진행 상황, 8. 결과 ---


def test_진행_이벤트와_결과(client):
    job_id = start_job(client)
    body = wait_status(client, job_id, "finished")
    types = [event["type"] for event in body["events"]]
    assert [event["n"] for event in body["events"]] == list(range(1, len(types) + 1))
    for expected in ("iteration_start", "page_start", "page_done", "iteration_done", "questions_generating", "questions_added"):
        assert expected in types
    assert body["progress"]["page"] == 3 and body["progress"]["pages"] == 3
    assert body["progress"]["iteration"] == 2 and body["progress"]["max_iterations"] == 3
    assert body["progress"]["spent_usd"] > 0
    assert body["next_after"] == len(types)

    result = client.get(f"/api/jobs/{job_id}/result").json()
    assert result["found"] is True and result["rules"] and result["note"] == "샘플에서 잰 값이라 다른 문서에서는 다를 수 있습니다."
    assert result["pages"] == 3 and 0 < result["savings"] < 1


def test_after보다_새_이벤트만_돌려준다(client):
    job_id = start_job(client)
    full = wait_status(client, job_id, "finished")
    part = client.get(f"/api/jobs/{job_id}", params={"after": 5}).json()
    assert [e["n"] for e in part["events"]] == list(range(6, full["next_after"] + 1))
    last = client.get(f"/api/jobs/{job_id}", params={"after": full["next_after"]}).json()
    assert last["events"] == [] and last["next_after"] == full["next_after"]
    error_of(client.get(f"/api/jobs/{job_id}", params={"after": -1}), 400, "bad_request")


def test_끝나기_전에_결과를_보면_409(client, engine, gate):
    engine.sleep = gate.sleep
    job_id = start_job(client)
    gate.entered.acquire(timeout=5)
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "running"
    error_of(client.get(f"/api/jobs/{job_id}/result"), 409, "conflict")


def test_규칙을_못_찾아도_정상_응답(client, engine):
    engine.found = False
    job_id = start_job(client)
    wait_status(client, job_id, "finished")
    result = client.get(f"/api/jobs/{job_id}/result")
    assert result.status_code == 200 and result.json()["found"] is False and result.json()["reason"]


def test_엔진_오류는_failed와_error_글로_남고_키와_경로가_없다(client, engine, tmp_path):
    engine.fail_at_page = 2
    engine.fail_message = f"외부 오류 {KEYS['REDUCTO_API_KEY']} {tmp_path}/uploads/x/f0.pdf"
    job_id = start_job(client)
    body = wait_status(client, job_id, "failed")
    assert body["error"] and KEYS["REDUCTO_API_KEY"] not in body["error"] and str(tmp_path) not in body["error"]
    assert "report.pdf" in body["error"]  # 저장용 이름(f0.pdf)은 올릴 때의 이름으로 바꿔 보인다
    error_of(client.get(f"/api/jobs/{job_id}/result"), 409, "conflict")


def test_작업과_업로드_번호는_작업마다_다르다(client):
    ids = {start_job(client) for _ in range(3)}
    assert len(ids) == 3


# --- 6. 중단, 7. 이어하기 ---


def test_중단하면_stopping_뒤_stopped가_되고_저장된_것은_남는다(client, engine, gate):
    engine.sleep = gate.sleep
    job_id = start_job(client)
    gate.entered.acquire(timeout=5)
    response = client.post(f"/api/jobs/{job_id}/stop")
    assert response.status_code == 200 and response.json() == {"status": "stopping"}
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "stopping"
    gate.open()
    body = wait_status(client, job_id, "stopped")
    assert body["events"][-1]["type"] == "stopped" and body["events"][-1]["stop_reason"]
    assert body["progress"]["page"] == 1  # 지금 쪽을 끝내고 멈췄다
    assert len(client.get(f"/api/jobs/{job_id}/pages").json()["pages"]) == 1
    error_of(client.get(f"/api/jobs/{job_id}/result"), 409, "conflict")
    error_of(client.post(f"/api/jobs/{job_id}/stop"), 409, "conflict")  # 이미 멈춘 작업


def test_끝난_작업을_중단하면_409(client):
    job_id = start_job(client)
    wait_status(client, job_id, "finished")
    error_of(client.post(f"/api/jobs/{job_id}/stop"), 409, "conflict")


def resume_body(**changes):
    return {"accepted_estimate_usd": 1.0, **changes}


def test_중단한_작업을_이어하면_저장된_쪽은_건너뛴다(client, engine, gate):
    engine.sleep = gate.sleep
    job_id = start_job(client)
    gate.entered.acquire(timeout=5)
    client.post(f"/api/jobs/{job_id}/stop")
    gate.open()
    stopped = wait_status(client, job_id, "stopped")

    engine.sleep = lambda seconds: None
    response = client.post(f"/api/jobs/{job_id}/resume", json=resume_body())
    assert response.status_code == 202 and response.json() == {"job_id": job_id, "status": "queued"}
    finished = wait_status(client, job_id, "finished")
    after = [e for e in finished["events"] if e["n"] > stopped["next_after"]]
    first_pass = [e for e in after if e["type"] == "page_done"][:3]
    assert [e["cost_usd"] > 0 for e in first_pass] == [False, True, True]  # 1쪽은 저장돼 있어 비용 0
    assert first_pass[0]["parser_usd"] == {} and first_pass[0]["jev_usd"] == 0
    for event in first_pass[1:]:  # 모의 이벤트도 실제와 같은 모양: 합계 = 파서별 합 + Jev
        assert len(event["parser_usd"]) == 2 and event["jev_usd"] > 0
        assert event["cost_usd"] == pytest.approx(sum(event["parser_usd"].values()) + event["jev_usd"], abs=1e-6)
    assert finished["events"][0]["n"] == 1 and finished["next_after"] > stopped["next_after"]  # 이벤트 번호가 이어진다
    assert client.get(f"/api/jobs/{job_id}/result").json()["found"] is True


def test_실패한_작업도_이어할_수_있다(client, engine):
    engine.fail_at_page = 2
    job_id = start_job(client)
    wait_status(client, job_id, "failed")
    engine.fail_at_page = None
    assert client.post(f"/api/jobs/{job_id}/resume", json=resume_body()).status_code == 202
    body = wait_status(client, job_id, "finished")
    assert "error" not in body


def test_끝났거나_도는_작업은_이어할_수_없다(client, engine, gate):
    engine.sleep = gate.sleep
    job_id = start_job(client)
    gate.entered.acquire(timeout=5)
    error_of(client.post(f"/api/jobs/{job_id}/resume", json=resume_body()), 409, "conflict")
    gate.open()
    wait_status(client, job_id, "finished")
    error_of(client.post(f"/api/jobs/{job_id}/resume", json=resume_body()), 409, "conflict")


def test_이어하기도_키와_확인_금액을_다시_검사한다(client, engine):
    engine.fail_at_page = 2
    job_id = start_job(client)
    wait_status(client, job_id, "failed")
    engine.fail_at_page = None
    error_of(client.post(f"/api/jobs/{job_id}/resume", json=resume_body(accepted_estimate_usd=0)), 422, "estimate_changed")
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "failed"  # 거절돼도 상태는 그대로


# --- 동시 처리와 대기열 ---


def test_동시_작업_상한을_넘으면_queued로_기다린다(client, engine, gate):
    engine.sleep = gate.sleep
    ids = [start_job(client) for _ in range(MAX_CONCURRENT_JOBS + 1)]
    for _ in range(MAX_CONCURRENT_JOBS):
        gate.entered.acquire(timeout=5)
    statuses = [client.get(f"/api/jobs/{job_id}").json()["status"] for job_id in ids]
    assert sorted(statuses) == ["queued"] + ["running"] * MAX_CONCURRENT_JOBS
    gate.open()
    for job_id in ids:
        wait_status(client, job_id, "finished")


def test_대기_중인_작업을_중단하면_엔진을_부르지_않고_멈춘다(client, engine, gate):
    engine.sleep = gate.sleep
    ids = [start_job(client) for _ in range(MAX_CONCURRENT_JOBS + 1)]
    for _ in range(MAX_CONCURRENT_JOBS):
        gate.entered.acquire(timeout=5)
    queued = next(job_id for job_id in ids if client.get(f"/api/jobs/{job_id}").json()["status"] == "queued")
    assert client.post(f"/api/jobs/{queued}/stop").json() == {"status": "stopping"}
    gate.open()
    body = wait_status(client, queued, "stopped")
    assert body["events"] == []
    for job_id in ids:
        if job_id != queued:
            wait_status(client, job_id, "finished")


def test_같은_업로드의_작업_둘은_저장_폴더가_다르고_서로_섞이지_않는다(client):
    upload_id = upload(client)
    first = start_job(client, upload_id=upload_id, pages=pages_of(numbers=(1, 2)))
    second = start_job(client, upload_id=upload_id, pages=pages_of(numbers=(3, 4)))
    wait_status(client, first, "finished")
    wait_status(client, second, "finished")
    services = client.app.state.services
    assert services.store.view(first).store_dir != services.store.view(second).store_dir
    assert [p["page"] for p in client.get(f"/api/jobs/{first}/pages").json()["pages"]] == [1, 2]
    assert [p["page"] for p in client.get(f"/api/jobs/{second}/pages").json()["pages"]] == [3, 4]


def test_작업_목록에_끝난_쪽_수와_반복_번호가_온다(client):
    job_id = start_job(client)
    body = wait_status(client, job_id, "finished")
    (listed,) = client.get("/api/jobs").json()["jobs"]
    assert listed["progress"] == {"page": body["progress"]["page"], "iteration": body["progress"]["iteration"]}
    assert listed["progress"]["page"] == listed["pages"]


# --- 9. 쪽 목록·상세·이미지 ---


def test_쪽_목록과_상세(client):
    job_id = start_job(client, tolerance=0.01)
    wait_status(client, job_id, "finished")
    pages = client.get(f"/api/jobs/{job_id}/pages").json()["pages"]
    assert [(p["file"], p["page"]) for p in pages] == [("report.pdf", 1), ("report.pdf", 2), ("report.pdf", 3)]
    first = pages[0]
    assert set(first) == {"page_id", "file", "page", "difference", "probabilities", "sent", "missed", "has_boxes"}
    assert "report" not in first["page_id"]  # 사용자 파일 이름이 번호에 들어가지 않는다
    # 가짜 엔진: 홀수 쪽은 has_table 확률이 높아 보낸다. 짝수 쪽은 싼 파서 글이 달라 차이가 있다.
    assert [p["sent"] for p in pages] == [True, False, True]
    assert [p["missed"] for p in pages] == [False, True, False]
    assert pages[1]["difference"] > 0.01 and pages[0]["difference"] == 0
    assert all(p["has_boxes"] for p in pages)

    detail = client.get(f"/api/jobs/{job_id}/pages/{pages[1]['page_id']}").json()
    assert detail["page_id"] == pages[1]["page_id"] and detail["difference"] == pages[1]["difference"]
    assert detail["cheap"]["parser"] == "r-1-mini" and detail["expensive"]["parser"] == "r-1"
    assert detail["cheap"]["markdown"] != detail["expensive"]["markdown"]
    assert detail["cheap"]["boxes"][0]["label"] != detail["expensive"]["boxes"][0]["label"]
    assert set(detail["cheap"]["boxes"][0]) == {"label", "x", "y", "w", "h", "confidence"}
    assert detail["image_url"] == f"/api/jobs/{job_id}/pages/{pages[1]['page_id']}/image"


def test_규칙이_없으면_모든_쪽이_보내지_않은_것이다(client, engine):
    engine.found = False
    job_id = start_job(client, tolerance=0.01)
    wait_status(client, job_id, "finished")
    pages = client.get(f"/api/jobs/{job_id}/pages").json()["pages"]
    assert pages and not any(p["sent"] for p in pages)


def test_쪽_이미지(client):
    job_id = start_job(client)
    wait_status(client, job_id, "finished")
    page_id = client.get(f"/api/jobs/{job_id}/pages").json()["pages"][0]["page_id"]
    response = client.get(f"/api/jobs/{job_id}/pages/{page_id}/image")
    assert response.status_code == 200 and response.headers["content-type"] == "image/png" and response.content.startswith(b"\x89PNG")


@pytest.mark.parametrize("page_id", ["없는-쪽", "f9-00000000-p1", "..%2F..%2Fuploads", "f0-1a2b3c4d-p1/../../x"])
def test_모르는_쪽은_404(client, page_id):
    job_id = start_job(client)
    wait_status(client, job_id, "finished")
    error_of(client.get(f"/api/jobs/{job_id}/pages/{page_id}"), 404, "not_found")
    error_of(client.get(f"/api/jobs/{job_id}/pages/{page_id}/image"), 404, "not_found")


def test_모르는_작업은_모든_요청에서_404(client):
    unknown = "j_" + "0" * 32
    for method, path in [
        ("get", ""), ("post", "/stop"), ("get", "/result"), ("get", "/pages"), ("get", "/pages/p"), ("get", "/pages/p/image"), ("delete", ""),
    ]:
        error_of(getattr(client, method)(f"/api/jobs/{unknown}{path}"), 404, "not_found")
    error_of(client.post(f"/api/jobs/{unknown}/resume", json=resume_body()), 404, "not_found")


# --- 10. 지우기 ---


def test_작업_지우기(client, engine, gate):
    engine.sleep = gate.sleep
    job_id = start_job(client)
    gate.entered.acquire(timeout=5)
    error_of(client.delete(f"/api/jobs/{job_id}"), 409, "conflict")  # 도는 중
    gate.open()
    wait_status(client, job_id, "finished")
    store_dir = client.app.state.services.store.view(job_id).store_dir
    assert store_dir.is_dir()
    assert client.delete(f"/api/jobs/{job_id}").status_code == 204
    assert not store_dir.exists()
    error_of(client.get(f"/api/jobs/{job_id}"), 404, "not_found")


def test_도는_작업은_원자적으로_지워지지_않고_멈춘_작업은_지워진다(client, engine, gate):
    engine.sleep = gate.sleep
    job_id = start_job(client)
    gate.entered.acquire(timeout=5)
    store = client.app.state.services.store
    assert store.delete_if_not_active(job_id) is False
    assert store.view(job_id).status in ("queued", "running")  # 그대로 남아 있다
    gate.open()
    wait_status(client, job_id, "finished")
    assert store.delete_if_not_active(job_id) is True
    with pytest.raises(app_module.JobNotFound):
        store.view(job_id)


def test_지워진_작업을_이어하려_하면_404(client, engine, gate):
    engine.sleep = gate.sleep
    job_id = start_job(client)
    gate.entered.acquire(timeout=5)
    client.post(f"/api/jobs/{job_id}/stop")
    gate.open()
    wait_status(client, job_id, "stopped")
    store = client.app.state.services.store
    real_transition = store.transition

    def delete_then_transition(*args, **kwargs):
        assert client.delete(f"/api/jobs/{job_id}").status_code == 204  # 상태 확인과 전환 사이에 삭제가 끼어든 경우
        return real_transition(*args, **kwargs)

    store.transition = delete_then_transition
    body = {"keys": dict(KEYS), "jev_key": JEV_KEY, "accepted_estimate_usd": 1.0}
    error_of(client.post(f"/api/jobs/{job_id}/resume", json=body), 404, "not_found")


def test_이어하기_확인_뒤_업로드가_지워지면_409(client, engine, gate):
    engine.sleep = gate.sleep
    upload_id = upload(client)
    job_id = start_job(client, upload_id=upload_id)
    gate.entered.acquire(timeout=5)
    client.post(f"/api/jobs/{job_id}/stop")
    gate.open()
    wait_status(client, job_id, "stopped")
    services = client.app.state.services
    real_estimate = engine.estimate

    def estimate_then_delete(*args):
        result = real_estimate(*args)
        services.uploads.delete(upload_id)  # 검사와 전환 사이에 업로드가 지워진 경우
        return result

    engine.estimate = estimate_then_delete
    body = {"keys": dict(KEYS), "jev_key": JEV_KEY, "accepted_estimate_usd": 1.0}
    error_of(client.post(f"/api/jobs/{job_id}/resume", json=body), 409, "conflict")
    assert services.store.view(job_id).status == "stopped"  # 큐에 들어가지 않았다


def test_진행_응답에_작업_설정이_있고_키와_파일_이름은_없다(client):
    upload_id = upload(client, name="secret-name.pdf")
    job_id = start_job(client, upload_id=upload_id, pages=pages_of("secret-name.pdf"), tolerance=0.05, max_iterations=2)
    body = wait_status(client, job_id, "finished")
    assert (body["upload_id"], body["cheap"], body["expensive"], body["tolerance"], body["max_iterations"]) == (upload_id, "r-1-mini", "r-1", 0.05, 2)
    text = json.dumps(body)
    assert not any(secret in text for secret in ALL_SECRETS) and "secret-name" not in text and CODE not in text


# --- 키 ---


def test_어떤_응답에도_키가_없다(client):
    job_id = start_job(client)
    wait_status(client, job_id, "finished")
    page_id = client.get(f"/api/jobs/{job_id}/pages").json()["pages"][0]["page_id"]
    paths = ["", "/result", "/pages", f"/pages/{page_id}"]
    text = "".join(client.get(f"/api/jobs/{job_id}{path}").text for path in paths)
    assert all(secret not in text for secret in ALL_SECRETS)
    store_state = json.dumps(repr(client.app.state.services.store.view(job_id)), ensure_ascii=False)
    assert all(secret not in store_state for secret in ALL_SECRETS)


def test_파서_목록은_엔진_종류를_알린다_시험용_client는_mock(client):
    assert client.get("/api/parsers").json()["engine"] == "mock"

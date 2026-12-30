"""RealEngine 시험. 가짜 parse/ask/generate를 끼워 유료 API를 부르지 않는다."""

import logging
from functools import partial
from unittest.mock import patch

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
    start_job,
    upload,
    wait_status,
)

from parser_router.errors import RouterError
from parser_router.jev import Answers
from parser_router.question_loop import Generated
from parser_router.questions import Question
from parser_router.reducto import ParsedPage
from parser_router.sampling import collect_samples
from parser_router.server.app import create_app
from parser_router.server.config import Settings
from parser_router.server.engine import (
    RealEngine,
    SearchRequest,
    SearchSpec,
    SearchStopped,
    Secrets,
)
from parser_router.server.mock_runner import MockRunner
from parser_router.server.runner import ThreadSubmitter


class Fakes:
    """쪽 1은 두 파서가 같고 나머지는 싼 파서만 짧다. 확률은 항상 높아(0.9) 질문이 모든 쪽을 비싼 파서로 보낸다."""

    def __init__(self, fail_on_call=None, error_text="시간 초과"):
        self.parse_keys, self.ask_keys, self.generate_keys, self.fail_on_call, self.error_text = [], [], [], fail_on_call, error_text
        self.calls = 0
        self.collect = partial(collect_samples, parse=self.parse, ask=self.ask)

    def parse(self, name, page_pdf, key, *, on_job, job_id):
        self.calls += 1
        self.parse_keys.append(key)
        if self.fail_on_call == self.calls:
            raise RouterError(f"{self.error_text} {key}")
        return ParsedPage("a b c d" if name == "r-1" or page_pdf == b"page1" else "w")

    def ask(self, markdown, figures, questions, key):
        self.ask_keys.append(key)
        return Answers({q.id: 0.9 for q in questions}, 0.0001)

    def generate(self, missed, existing, api_key):
        self.generate_keys.append(api_key)
        return Generated([Question(f"q_gen{len(self.generate_keys)}", "i", "t", "f")], 0.001)


def make_request(tmp_path, pages=3, max_iterations=3, tolerance=0.1):
    from parser_router.sampling import SamplePage
    from parser_router.server.engine import PageRef

    samples = []
    for index in range(pages):
        pdf = tmp_path / f"f{index}.pdf"
        pdf.write_bytes(b"%PDF-" + bytes([index]))
        samples.append(SamplePage(pdf, 1))
    spec = SearchSpec(tuple(PageRef(f"f{i}.pdf", 1) for i in range(pages)), "r-1-mini", "r-1", tolerance, max_iterations, None)
    return SearchRequest(spec, tuple(samples), tmp_path / "store")


SECRETS = Secrets(dict(KEYS), JEV_KEY, ANTHROPIC_KEY)


@pytest.fixture(autouse=True)
def fake_extract_page():
    with patch("parser_router.sampling.extract_page", lambda pdf, number: b"page" + pdf.stem[1:].encode()):
        yield


def run(engine, request, should_stop=lambda: False, secrets=SECRETS):
    events = []
    result = engine.search(request, secrets, events.append, should_stop)
    return result, events


def test_이벤트를_그대로_전달하고_결과는_result_json_모양(tmp_path):
    fakes = Fakes()
    result, events = run(RealEngine(fakes.collect, fakes.generate), make_request(tmp_path))
    types = [event["type"] for event in events]
    assert types[:2] == ["iteration_start", "page_start"] and "page_done" in types and "iteration_done" in types
    assert set(result) == {
        "found", "rules", "reason", "pages", "sent", "mean_difference", "cost_cheap_only", "cost_expensive_only", "cost_with_rule",
        "savings", "iterations", "questions_added", "added_questions", "stop_reason", "jev_usd", "question_gen_usd", "tolerance",
        "cheap", "expensive", "note", "closest",
    }
    assert result["pages"] == 3 and result["cheap"] == "r-1-mini" and result["expensive"] == "r-1"
    assert not (tmp_path / "store" / "result.json").exists()  # 작업 폴더에 result.json을 두지 않는다


def test_키는_엔진_함수_인자로_넘어간다(tmp_path):
    fakes = Fakes()
    run(RealEngine(fakes.collect, fakes.generate), make_request(tmp_path))
    assert set(fakes.parse_keys) == {KEYS["REDUCTO_API_KEY"]} and set(fakes.ask_keys) == {JEV_KEY}
    assert fakes.generate_keys and set(fakes.generate_keys) == {ANTHROPIC_KEY}


def test_중단하면_SearchStopped이고_결과를_만들지_않는다(tmp_path):
    fakes = Fakes()
    request = make_request(tmp_path)
    events = []
    with pytest.raises(SearchStopped):
        RealEngine(fakes.collect, fakes.generate).search(request, SECRETS, events.append, lambda: True)
    assert events[-1]["type"] == "stopped"
    assert not (request.store_dir / "result.json").exists()


@pytest.mark.usefixtures("sequential")
def test_이어하면_저장된_쪽은_다시_부르지_않는다(tmp_path):
    fakes = Fakes()
    request = make_request(tmp_path, max_iterations=1)
    with pytest.raises(SearchStopped):
        RealEngine(fakes.collect, fakes.generate).search(request, SECRETS, lambda event: None, lambda: True)
    assert fakes.calls == 2  # 첫 쪽(파서 2번)만
    result, events = run(RealEngine(fakes.collect, fakes.generate), request)
    page_costs = [event["cost_usd"] for event in events if event["type"] == "page_done"]
    assert page_costs[0] == 0 and page_costs[1] > 0  # 첫 쪽은 저장본을 건너뛴다
    assert fakes.calls == 6 and result["pages"] == 3  # 나머지 두 쪽만 새로 불렀다


def test_RouterError는_그대로_올라온다(tmp_path):
    fakes = Fakes(fail_on_call=1)
    with pytest.raises(RouterError):
        run(RealEngine(fakes.collect, fakes.generate), make_request(tmp_path))


def test_질문_만들기_오류의_키는_결과에서_가려진다(tmp_path):
    fakes = Fakes()

    def failing_generate(missed, existing, api_key):
        raise RouterError(f"요청 실패 {api_key}")

    result, _ = run(RealEngine(fakes.collect, failing_generate), make_request(tmp_path))
    assert ANTHROPIC_KEY not in str(result) and "***" in result["stop_reason"]


def test_키가_든_오류_글은_임시_파일에_쓰기_전에_가려진다(tmp_path, monkeypatch):
    from parser_router import question_loop

    saved = []
    real_save = question_loop.save_result

    def spy(result, folder):
        saved.append((result.stop_reason, result.rule.reason if result.rule else ""))
        return real_save(result, folder)

    monkeypatch.setattr(question_loop, "save_result", spy)
    fakes = Fakes()

    def failing_generate(missed, existing, api_key):
        raise RouterError(f"요청 실패 {api_key} {JEV_KEY}")

    run(RealEngine(fakes.collect, failing_generate), make_request(tmp_path))
    assert saved and not any(secret in text for texts in saved for text in texts for secret in ALL_SECRETS)
    assert "***" in saved[0][0]


# --- 서버 전체(요청 → 작업 → 상태) ---


@pytest.fixture
def real_client(tmp_path):
    fakes = Fakes()
    app = create_app(Settings(CODE, tmp_path, SERVER_KEYS), RealEngine(fakes.collect, fakes.generate), ThreadSubmitter())
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        client.fakes = fakes
        yield client


def test_서버를_거쳐_끝나고_비용이_쌓이며_키가_어디에도_없다(real_client, caplog):
    caplog.set_level(logging.DEBUG)
    job_id = start_job(real_client)
    body = wait_status(real_client, job_id, "finished", "failed")
    assert body["status"] == "finished", body
    assert body["progress"]["spent_usd"] > 0
    page_done = [event for event in body["events"] if event["type"] == "page_done"]
    assert body["progress"]["spent_usd"] == pytest.approx(sum(event["cost_usd"] for event in page_done), abs=1e-5)
    everything = str(body) + str(real_client.get(f"/api/jobs/{job_id}/result").json()) + caplog.text
    assert not any(secret in everything for secret in ALL_SECRETS)


def test_서버를_거친_엔진_오류는_failed와_안전한_메시지(real_client):
    real_client.fakes.fail_on_call = 1
    job_id = start_job(real_client)
    body = wait_status(real_client, job_id, "failed")
    assert not any(secret in body["error"] for secret in ALL_SECRETS) and "f0.pdf" not in body["error"]
    assert "***" in body["error"]


def test_서버를_거친_중단은_stopped이고_결과가_없다(real_client):
    store = real_client.app.state.services.store
    job_id = start_job(real_client)
    store.request_stop(job_id)  # 시작 직후 중단 표시
    wait_status(real_client, job_id, "stopped")
    assert real_client.get(f"/api/jobs/{job_id}/result").status_code == 409


# --- 엔진은 기본이 항상 real ---


def test_기본_서버는_항상_real_엔진이고_PARSER_ROUTER_ENGINE은_없다(tmp_path, monkeypatch):
    assert isinstance(create_app(Settings(CODE, tmp_path)).state.services.engine, RealEngine)
    monkeypatch.setenv("PARSER_ROUTER_ACCESS_CODE", CODE)
    monkeypatch.setenv("PARSER_ROUTER_ENGINE", "fake")  # 옛 설정이 남아 있어도 모의로 바뀌지 않는다
    settings = Settings.from_env()
    assert not hasattr(settings, "engine")
    assert isinstance(create_app(Settings(CODE, tmp_path / "x")).state.services.engine, RealEngine)


def test_python_m_parser_router_server는_real_엔진으로_뜬다(tmp_path, monkeypatch):
    import parser_router.server.__main__ as entry

    served = []
    monkeypatch.setattr(entry, "setup_logging", lambda: None)
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, **kwargs: served.append((app, kwargs)))
    monkeypatch.setenv("PARSER_ROUTER_ACCESS_CODE", CODE)
    monkeypatch.setenv("PARSER_ROUTER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PARSER_ROUTER_ENGINE", "fake")
    entry.main()
    app = served[0][0]
    assert app.state.services.engine.kind == "real" and (tmp_path / "app.db").is_file()


def test_파서_목록의_engine은_설정이_아니라_주입된_엔진을_따른다(tmp_path):
    cases = [(Settings(CODE, tmp_path / "a"), MockRunner(), "mock"), (Settings(CODE, tmp_path / "b"), RealEngine(), "real"), (Settings(CODE, tmp_path / "c"), None, "real")]
    for settings, engine, expected in cases:
        with TestClient(create_app(settings, engine), headers={"X-Access-Code": CODE}) as c:
            assert c.get("/api/parsers").json()["engine"] == expected


# --- 질문 만들기 키(ANTHROPIC_API_KEY) ---


def _app_without_anthropic_key(tmp_path):
    fakes = Fakes()
    keys = {name: value for name, value in SERVER_KEYS.items() if name != "ANTHROPIC_API_KEY"}
    app = create_app(Settings(CODE, tmp_path, keys), RealEngine(fakes.collect, fakes.generate), ThreadSubmitter())
    return app, fakes, keys


def test_질문_만들기_키가_없으면_반복이_둘_이상인_작업은_파서를_부르기_전에_거절한다(tmp_path, caplog):
    app, fakes, _ = _app_without_anthropic_key(tmp_path)
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        upload_id = upload(client)
        for iterations in (2, 3):
            response = client.post("/api/jobs", json=job_body(upload_id, max_iterations=iterations))
            assert response.status_code == 503 and response.json()["error"]["code"] == "server_keys_missing"
            assert "ANTHROPIC_API_KEY" not in response.text
        assert "ANTHROPIC_API_KEY" in caplog.text
        assert client.get("/api/jobs").json() == {"jobs": []} and fakes.calls == 0  # 작업도 유료 호출도 없다
        assert client.get("/api/me").json()["spent_usd"] == 0


def test_질문_만들기_키가_없어도_반복_1번이면_접수한다(tmp_path):
    app, _, _ = _app_without_anthropic_key(tmp_path)
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        job_id = start_job(client, max_iterations=1)
        assert wait_status(client, job_id, "finished", "stopped", "failed")["status"] == "finished"


def test_이어하기도_질문_만들기_키가_없으면_거절하고_상태는_그대로다(tmp_path):
    app, fakes, keys = _app_without_anthropic_key(tmp_path)
    keys["ANTHROPIC_API_KEY"] = ANTHROPIC_KEY  # 처음에는 있었다
    with TestClient(app, headers={"X-Access-Code": CODE}) as client:
        fakes.fail_on_call = 3
        job_id = start_job(client)
        wait_status(client, job_id, "failed")
        spent, calls = client.get("/api/me").json()["spent_usd"], fakes.calls
        del keys["ANTHROPIC_API_KEY"]  # 그 뒤 서버 설정에서 빠졌다
        fakes.fail_on_call = None
        response = client.post(f"/api/jobs/{job_id}/resume", json={"accepted_estimate_usd": 1.0})
        assert response.status_code == 503 and "ANTHROPIC_API_KEY" not in response.text
        assert client.get(f"/api/jobs/{job_id}").json()["status"] == "failed"
        assert fakes.calls == calls and client.get("/api/me").json()["spent_usd"] == spent

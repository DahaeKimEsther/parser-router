import io
import json
import urllib.error
from functools import partial
from unittest.mock import patch

import pytest

from parser_router.errors import RouterError
from parser_router.jev import Answers
from parser_router.question_loop import (
    Generated,
    MissedPage,
    claude_cost,
    generate_questions,
    save_result,
    search_rule,
)
from parser_router.questions import Question
from parser_router.reducto import ParsedPage
from parser_router.sampling import SamplePage, collect_samples

ANTHROPIC_KEY = "secret-anthropic"
KEYS = {"REDUCTO_API_KEY": "secret-reducto"}
JEV_KEY = "secret-jev"
CHEAP, EXPENSIVE = "r-1-mini", "r-1"
BASE = Question("q_base", "Base?", "t", "f")
NEW = Question("q_new", "New?", "t", "f")
SECRETS = (ANTHROPIC_KEY, *KEYS.values(), JEV_KEY)


# ---- generate_questions ----

def reply(text, stop_reason="end_turn", extra_blocks=(), input_tokens=1000, output_tokens=200):
    content = [*extra_blocks, {"type": "text", "text": text}]
    return {"content": content, "stop_reason": stop_reason, "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens}}


def opener_of(requests, body):
    def opener(request, timeout):
        requests.append(request)
        return io.BytesIO(json.dumps(body).encode())

    return opener


MISSED = [MissedPage("p0", "cheap " * 2000, "expensive text", 0.9), MissedPage("p1", "c", "e", 0.2)]
GOOD = json.dumps({"questions": [{"id": "has_colored_panels", "instructions": "Is it a panel?", "true": "Panels.", "false": "No panels."}]})


def test_generate_parses_text_block_ignoring_thinking_and_prices_usage():
    requests = []
    body = reply(GOOD, extra_blocks=[{"type": "thinking", "thinking": "음..."}])
    generated = generate_questions(MISSED, [BASE], ANTHROPIC_KEY, opener=opener_of(requests, body))

    assert generated.questions == [Question("has_colored_panels", "Is it a panel?", "Panels.", "No panels.")]
    assert generated.cost_usd == pytest.approx(1000 * 0.10 / 1e6 + 200 * 0.50 / 1e6)
    (request,) = requests
    assert request.full_url == "https://api.anthropic.com/v1/messages"
    assert request.get_header("X-api-key") == ANTHROPIC_KEY and request.get_header("Anthropic-version") == "2023-06-01"
    payload = json.loads(request.data)
    assert payload["model"] == "claude-haiku-5-5" and payload["output_config"] == {"effort": "low"}
    assert not {"temperature", "top_p", "top_k"} & set(payload)
    assert ANTHROPIC_KEY not in request.data.decode()
    prompt = payload["messages"][0]["content"]
    assert "q_base" in prompt and "Base?" in prompt
    assert "cheap " * 2000 not in prompt  # 쪽당 글을 잘라서 보낸다


def test_generate_accepts_json_in_a_code_fence():
    body = reply(f"```json\n{GOOD}\n```")
    assert len(generate_questions(MISSED, [], ANTHROPIC_KEY, opener=opener_of([], body)).questions) == 1


def test_claude_cost_uses_long_prompt_price_over_100k_tokens():
    assert claude_cost(100_000, 1000) == pytest.approx(0.01 + 0.0005)
    assert claude_cost(100_001, 1000) == pytest.approx(100_001 * 0.5e-6 + 1000 * 2.5e-6)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (reply("거절", stop_reason="refusal"), "refusal"),
        (reply(GOOD, stop_reason="max_tokens"), "max_tokens"),
        (reply("이건 JSON이 아니다"), "형식이 틀립니다"),
        (reply(json.dumps({"questions": "x"})), "형식이 틀립니다"),
        (reply(json.dumps({"questions": [{"id": "a"}]})), "형식이 틀립니다"),
        (reply(json.dumps({"questions": [{"id": "Bad Id", "instructions": "i", "true": "t", "false": "f"}]})), "snake_case"),
        (reply(json.dumps({"questions": [{"id": "q_base", "instructions": "i", "true": "t", "false": "f"}]})), "이미 있는"),
        ({"content": []}, "응답 형식"),
    ],
)
def test_generate_bad_replies_are_router_errors(body, message):
    with pytest.raises(RouterError, match=message) as caught:
        generate_questions(MISSED, [BASE], ANTHROPIC_KEY, opener=opener_of([], body))
    assert ANTHROPIC_KEY not in str(caught.value)


def test_generate_http_error_and_missing_key():
    def opener(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "no", {}, io.BytesIO(b"bad key"))

    with pytest.raises(RouterError, match="HTTP 401") as caught:
        generate_questions(MISSED, [], ANTHROPIC_KEY, opener=opener)
    assert ANTHROPIC_KEY not in str(caught.value)
    with pytest.raises(RouterError, match="ANTHROPIC_API_KEY"):
        generate_questions(MISSED, [], "")


# ---- search_rule ----

class World:
    """쪽 0, 1만 싼 파서가 다르다. 확률은 질문 id로 정한다: catching에 든 질문만 그 쪽들에서 높다."""

    def __init__(self, tmp_path, catching=(), ask_cost=0.0001, generated=()):
        self.catching, self.ask_cost, self.generated = set(catching), ask_cost, list(generated)
        self.pdfs = []
        for index in range(4):
            pdf = tmp_path / f"d{index}.pdf"
            pdf.write_bytes(b"%PDF-" + bytes([index]))
            self.pdfs.append(pdf)
        self.pages = [SamplePage(pdf, 1) for pdf in self.pdfs]
        self.store = tmp_path / "store"
        self.generate_calls, self.ask_calls = [], 0
        self.collect = partial(collect_samples, parse=self.parse, ask=self.ask)

    def parse(self, name, page_pdf, key, *, on_job, job_id):
        differs = page_pdf in (b"p0", b"p1") and name == CHEAP
        return ParsedPage("w x y z" if differs else "a b c d")

    def ask(self, markdown, figures, questions, key):
        self.ask_calls += 1
        differs = markdown.startswith("w")
        return Answers({q.id: 0.9 if differs and q.id in self.catching else 0.1 for q in questions}, self.ask_cost)

    def generate(self, missed, existing, api_key):
        self.generate_calls.append(([m.id for m in missed], [q.id for q in existing], api_key))
        if not self.generated:
            return Generated([Question(f"q_gen{len(self.generate_calls)}", "i", "t", "f")], 0.001)
        return self.generated.pop(0)

    def run(self, **kwargs):
        defaults = {"confirm": lambda e: True, "collect": self.collect, "generate": self.generate}
        with patch("parser_router.sampling.extract_page", lambda pdf, number: b"p" + pdf.stem[1:].encode()):
            return search_rule(
                self.pages, CHEAP, EXPENSIVE, 0, KEYS, JEV_KEY, self.store, [BASE], ANTHROPIC_KEY, **{**defaults, **kwargs}
            )


def test_found_in_first_iteration_stops_without_generating(tmp_path):
    world = World(tmp_path, catching={"q_base"})
    result = world.run()
    assert result.found and result.iterations == 1 and result.questions_added == 0
    assert result.stop_reason == "찾았습니다" and world.generate_calls == []
    assert [r.question for r in result.rule.rules] == ["q_base"] and result.added_questions == []
    assert result.savings == pytest.approx(result.rule.savings) and "다른 문서" in result.note


def test_adds_a_question_and_finds_in_second_iteration_asking_only_the_new_question(tmp_path):
    world = World(tmp_path, catching={"q_new"}, generated=[Generated([NEW], 0.002)])
    result = world.run()
    assert result.found and result.iterations == 2 and result.questions_added == 1
    assert [r.question for r in result.rule.rules] == ["q_new"] and result.added_questions == [NEW]
    (missed_ids, existing_ids, key) = world.generate_calls[0]
    assert len(missed_ids) == 2 and existing_ids == ["q_base"] and key == ANTHROPIC_KEY  # 놓친 쪽은 싼 파서가 다른 두 쪽
    assert world.ask_calls == 4 + 4  # 둘째 반복은 새 질문만 다시 묻는다(쪽마다 한 번)
    assert result.question_gen_usd == pytest.approx(0.002)
    assert result.jev_usd == pytest.approx(4 * 0.0001 * 2)


def test_ten_iterations_without_finding_returns_best_so_far(tmp_path):
    world = World(tmp_path)
    result = world.run()
    assert not result.found and result.iterations == 10 and result.questions_added == 9
    assert len(world.generate_calls) == 9 and "최대 반복 횟수(10번)" in result.stop_reason
    assert result.rule is not None and not result.rule.found


def test_no_new_question_stops(tmp_path):
    world = World(tmp_path, generated=[Generated([], 0.001)])
    result = world.run()
    assert result.iterations == 1 and "새 질문이 나오지 않았습니다" in result.stop_reason and not result.found
    assert result.question_gen_usd == pytest.approx(0.001)


def test_jev_cost_limit_stops(tmp_path):
    world = World(tmp_path, ask_cost=0.01)
    result = world.run(max_jev_usd=0.03)
    assert result.iterations == 1 and "Jev 비용 한도" in result.stop_reason and world.generate_calls == []
    assert result.jev_usd == pytest.approx(0.04)


def test_declined_confirmation_stops_before_any_call(tmp_path):
    world = World(tmp_path)
    result = world.run(confirm=lambda estimate: False)
    assert result.rule is None and result.iterations == 0 and "확인" in result.stop_reason
    assert world.ask_calls == 0 and not result.found and result.savings is None


def test_declining_in_a_later_iteration_returns_the_first_result(tmp_path):
    world = World(tmp_path)
    answers = iter([True, False])
    result = world.run(confirm=lambda estimate: next(answers))
    assert result.iterations == 1 and result.rule is not None and "확인" in result.stop_reason


def test_question_generation_error_returns_best_so_far_without_the_key(tmp_path):
    world = World(tmp_path)

    def failing(missed, existing, api_key):
        raise RouterError("질문 만들기 요청 실패(HTTP 500): 서버 오류")

    result = world.run(generate=failing)
    assert result.iterations == 1 and result.rule is not None
    assert "질문 만들기 오류" in result.stop_reason and "HTTP 500" in result.stop_reason


def test_too_few_pages_stops_with_reason(tmp_path):
    world = World(tmp_path)
    world.pages = world.pages[:1]
    result = world.run()
    assert "쪽 수가 부족합니다" in result.stop_reason and world.generate_calls == []


def test_saved_result_has_the_documented_fields_and_no_keys(tmp_path):
    world = World(tmp_path, catching={"q_new"}, generated=[Generated([NEW], 0.002)])
    result = world.run()
    path = save_result(result, world.store)
    text = path.read_text(encoding="utf-8")
    assert path.name == "result.json" and not any(secret in text for secret in SECRETS)
    data = json.loads(text)
    assert data["found"] is True and data["rules"] == [{"question": "q_new", "threshold": 0.3, "parser": EXPENSIVE}]
    assert data["added_questions"] == [{"id": "q_new", "instructions": "New?", "true": "t", "false": "f"}]
    assert {"iterations", "questions_added", "stop_reason", "jev_usd", "question_gen_usd", "savings", "note", "pages", "sent"} <= set(data)
    for file in world.store.iterdir():
        assert not any(secret in file.read_text(encoding="utf-8") for secret in SECRETS)


def test_declined_result_can_be_saved(tmp_path):
    world = World(tmp_path)
    data = json.loads(save_result(world.run(confirm=lambda e: False), world.store).read_text(encoding="utf-8"))
    assert data["found"] is False and data["rules"] == [] and data["savings"] is None and data["pages"] == 0


@pytest.mark.parametrize("count", [0, -1, 11])
def test_iteration_count_outside_1_to_10_is_error_before_any_call(tmp_path, count):
    world = World(tmp_path)

    def never(*args, **kwargs):
        raise AssertionError("호출하면 안 된다")

    with pytest.raises(RouterError, match=f"반복 횟수는 1~10 사이여야 합니다: {count}"):
        world.run(max_iterations=count, collect=never, generate=never)


def test_ten_iterations_is_allowed(tmp_path):
    assert World(tmp_path, catching={"q_base"}).run(max_iterations=10).found


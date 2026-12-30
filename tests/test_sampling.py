import json

import pytest

from parser_router.errors import RouterError
from parser_router.jev import Answers
from parser_router.questions import BY_ID, Question
from parser_router.reducto import Box, ParsedPage
from parser_router.sampling import SamplePage, collect_samples, estimate_cost
from samples import samples

KEYS = {"REDUCTO_API_KEY": "secret-reducto", "LLAMA_CLOUD_API_KEY": "secret-llama"}
JEV_KEY = "secret-jev"
QUESTIONS = (BY_ID["has_table"], BY_ID["has_merged_cells"])


class Fakes:
    def __init__(self, fail_on=None):
        self.parse_calls, self.ask_calls, self.fail_on = [], [], fail_on

    def parse(self, name, page_pdf, key, *, on_job, job_id):
        self.parse_calls.append((name, key, job_id))
        if self.fail_on == (name, len(self.parse_calls)):
            raise RouterError("시간 초과")
        return ParsedPage(f"# {name}", ("그림",), (Box(name, 0.1, 0.2, 0.3, 0.4, None),))

    def ask(self, markdown, figures, questions, key):
        self.ask_calls.append(([q.id for q in questions], markdown, tuple(figures), key))
        return Answers({q.id: 0.8 for q in questions}, 0.0001)


def collect(pages, store, fakes, questions=QUESTIONS, cheap="r-1-mini", expensive="r-1", confirm=lambda estimate: True):
    return collect_samples(
        pages, cheap, expensive, questions, KEYS, JEV_KEY, store, confirm, parse=fakes.parse, ask=fakes.ask
    )


def pages_of(count):
    return [SamplePage(source, 1) for source in samples(count)]


def test_estimate_is_exact_for_parsers_and_labeled_approximate_for_jev():
    estimate = estimate_cost([SamplePage(None, 1)] * 10, "r-1-mini", "llamaparse-agentic-plus")
    assert estimate.cheap_usd == pytest.approx(10 * 0.001)
    assert estimate.expensive_usd == pytest.approx(10 * 0.0375)
    assert estimate.parsers_usd == pytest.approx(0.385)
    assert 0 < estimate.jev_usd_approx < 0.01
    assert estimate.pages == 10


def test_declined_confirmation_calls_nothing(tmp_path):
    fakes, seen = Fakes(), []
    assert collect(pages_of(2), tmp_path / "store", fakes, confirm=lambda estimate: seen.append(estimate) and False) == []
    assert fakes.parse_calls == [] and fakes.ask_calls == []
    assert len(seen) == 1 and seen[0].pages == 2
    assert not (tmp_path / "store").exists()


def test_files_are_saved_per_page(tmp_path):
    fakes = Fakes()
    (result,) = collect(pages_of(1), tmp_path / "store", fakes)
    base = result.path.with_suffix("")
    assert result.path.name.endswith("-p1.json") and len(result.path.stem.rsplit("-", 2)[-2]) == 8
    assert base.with_name(base.name + ".r-1-mini.md").read_text(encoding="utf-8") == "# r-1-mini"
    assert base.with_name(base.name + ".r-1.md").read_text(encoding="utf-8") == "# r-1"
    record = json.loads(result.path.read_text(encoding="utf-8"))
    assert record["parses"]["r-1"]["cost_usd"] == 0.01 and record["figures"] == ["그림"]
    assert record["jev"]["answers"]["has_table"] == {"probability": 0.8, "digest": BY_ID["has_table"].digest()}
    assert record["jev"]["cost_usd"] == pytest.approx(0.0001)
    assert result.cost_usd == pytest.approx(0.001 + 0.01 + 0.0001)
    # Jev는 싼 파서의 글과 그림 설명으로 묻는다.
    assert fakes.ask_calls == [(["has_table", "has_merged_cells"], "# r-1-mini", ("그림",), JEV_KEY)]
    assert sorted(call[:2] for call in fakes.parse_calls) == [("r-1", "secret-reducto"), ("r-1-mini", "secret-reducto")]


def test_rerun_calls_neither_parser_nor_jev(tmp_path):
    store = tmp_path / "store"
    collect(pages_of(2), store, Fakes())
    fakes = Fakes()
    results = collect(pages_of(2), store, fakes)
    assert fakes.parse_calls == [] and fakes.ask_calls == []
    assert [result.cost_usd for result in results] == [0.0, 0.0]


def test_changed_or_new_question_asks_only_that_question(tmp_path):
    store = tmp_path / "store"
    collect(pages_of(1), store, Fakes())
    changed = Question("has_merged_cells", "다른 질문", "t", "f")
    fakes = Fakes()
    (result,) = collect(pages_of(1), store, fakes, questions=(BY_ID["has_table"], changed, BY_ID["has_chart"]))
    assert fakes.parse_calls == []
    assert [call[0] for call in fakes.ask_calls] == [["has_merged_cells", "has_chart"]]
    assert result.cost_usd == pytest.approx(0.0001)
    record = json.loads(result.path.read_text(encoding="utf-8"))
    assert record["jev"]["answers"]["has_merged_cells"]["digest"] == changed.digest()
    assert record["jev"]["answers"]["has_table"]["digest"] == BY_ID["has_table"].digest()
    assert record["jev"]["cost_usd"] == pytest.approx(0.0002)


@pytest.mark.usefixtures("sequential")
def test_failure_keeps_earlier_pages_and_rerun_does_only_the_rest(tmp_path):
    store = tmp_path / "store"
    failing = Fakes()

    def parse(name, page_pdf, key, **kwargs):
        parsed = failing.parse(name, page_pdf, key, **kwargs)
        if name == "r-1-mini" and [call[0] for call in failing.parse_calls].count(name) == 2:  # 둘째 쪽의 싼 파서
            raise RouterError("시간 초과")
        return parsed

    with pytest.raises(RouterError, match="1쪽: 시간 초과"):
        collect_samples(pages_of(3), "r-1-mini", "r-1", QUESTIONS, KEYS, JEV_KEY, store, lambda e: True, parse=parse, ask=failing.ask)
    assert len(list(store.glob("*.r-1-mini.md"))) == 1
    fakes = Fakes()
    results = collect(pages_of(3), store, fakes)
    assert len(results) == 3
    # 둘째 쪽의 비싼 파서는 함께 불러 저장됐으므로, 둘째 쪽의 싼 파서와 셋째 쪽만 부른다
    assert sorted(call[0] for call in fakes.parse_calls) == ["r-1", "r-1-mini", "r-1-mini"]
    assert results[0].cost_usd == 0.0


def test_llamaparse_job_id_is_saved_first_and_rerun_resumes_it(tmp_path):
    store = tmp_path / "store"
    seen = []

    def parse(name, page_pdf, key, *, on_job, job_id):
        if name == "r-1-mini":
            return ParsedPage("# mini")
        seen.append(job_id)
        if job_id is None:
            on_job("job-1")
            raise RouterError("시간 초과")
        return ParsedPage("# llama")

    def run():
        return collect_samples(
            pages_of(1), "r-1-mini", "llamaparse-agentic-plus", QUESTIONS, KEYS, JEV_KEY, store, lambda e: True,
            parse=parse, ask=Fakes().ask,
        )

    with pytest.raises(RouterError, match="시간 초과"):
        run()
    (job,) = store.glob("*.job.json")
    assert json.loads(job.read_text(encoding="utf-8")) == {"job_id": "job-1"}
    (result,) = run()
    assert seen == [None, "job-1"]
    assert not list(store.glob("*.job.json"))
    assert result.path.with_suffix("").with_name(result.path.stem + ".llamaparse-agentic-plus.md").read_text(encoding="utf-8") == "# llama"


def test_keys_are_never_written_and_missing_keys_fail_before_any_call(tmp_path):
    store = tmp_path / "store"
    collect(pages_of(1), store, Fakes())
    for path in store.iterdir():
        text = path.read_text(encoding="utf-8")
        assert not any(secret in text for secret in (*KEYS.values(), JEV_KEY))

    fakes = Fakes()
    with pytest.raises(RouterError, match="LLAMA_CLOUD_API_KEY, JEV_API_KEY") as caught:
        collect_samples(pages_of(1), "r-1-mini", "llamaparse-agentic-plus", QUESTIONS, {"REDUCTO_API_KEY": "x"}, "", tmp_path / "other",
                        lambda e: True, parse=fakes.parse, ask=fakes.ask)
    assert fakes.parse_calls == [] and "secret" not in str(caught.value)


def test_same_cheap_and_expensive_parser_is_error(tmp_path):
    with pytest.raises(RouterError, match="같습니다"):
        collect(pages_of(1), tmp_path / "store", Fakes(), cheap="r-1", expensive="r-1")


def test_boxes_are_saved_per_parser(tmp_path):
    (result,) = collect(pages_of(1), tmp_path / "store", Fakes())
    parses = json.loads(result.path.read_text(encoding="utf-8"))["parses"]
    assert parses["r-1-mini"]["boxes"] == [{"label": "r-1-mini", "x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4, "confidence": None}]
    assert parses["r-1"]["boxes"][0]["label"] == "r-1"

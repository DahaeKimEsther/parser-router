import json
import subprocess
from pathlib import Path

import pytest
from pypdf import PdfWriter

from parser_router.errors import RouterError
from parser_router.eval.collect import collect_charts, from_public
from parser_router.eval.report import build_report, write_report
from parser_router.eval.score import read_scores, score_model
from parser_router.eval.store import load, save
from parser_router.eval.strategies import aggregate, page_strategies
from parser_router.jev import ChartJudgement


def _fixture(tmp_path):
    data = tmp_path / "layout"
    data.mkdir()
    first = data / "one.pdf"
    second = data / "two.pdf"
    first.write_bytes(b"pdf-one")
    second.write_bytes(b"pdf-two")
    for source in (first, second):
        (data / f"{source.stem}.test.json").write_text(json.dumps({"tags": ["easy"], "test_rules": [
            {"canonical_class": "Text", "bbox": [0, 0, 1, 1], "attributes": {}},
            {"canonical_class": "Text", "bbox": [0, 0, 1, 1], "attributes": {"grade": "none"}},
            {"canonical_class": "Text", "bbox": [0, 0, 1, 1], "attributes": {}, "granularity": "line"},
        ]}), encoding="utf-8")
    samples = tmp_path / "samples.txt"
    samples.write_text("one\n", encoding="utf-8")
    return data, samples, first, second


def test_store_round_trip_and_no_overwrite(tmp_path):
    _data, _, source, _ = _fixture(tmp_path)
    assert save(tmp_path / "cache", "r-1-mini", source, 1, "body", 1.2, 0.001, "api")
    assert not save(tmp_path / "cache", "r-1-mini", source, 1, "changed", 2, 0.001, "api")
    saved = load(tmp_path / "cache", "r-1-mini", source)
    assert saved["md"] == "body"
    assert saved["origin"] == "api"
    assert saved["raw"] is None


def test_public_collection_skips_outside_sample_and_existing(tmp_path):
    data, samples, first, second = _fixture(tmp_path)
    cache = tmp_path / "cache"
    public = tmp_path / "public.jsonl"
    entries = []
    for doc in ("one", "two"):
        entries.append({"request": {"example_id": f"layout/{doc}"}, "output": {"markdown": doc}, "latency_in_ms": 1250, "raw_output": {"cost_usd": 0.002}})
    public.write_text("\n".join(json.dumps(entry) for entry in entries), encoding="utf-8")
    assert from_public(public, "r-1-mini", data, samples, cache) == 1
    assert from_public(public, "r-1-mini", data, samples, cache) == 0
    saved = load(cache, "r-1-mini", first)
    assert saved["seconds"] == 1.25
    assert saved["raw"]["request"]["example_id"] == "layout/one"
    assert load(cache, "r-1-mini", second) is None


def test_score_reads_csv_and_stores_scores(tmp_path):
    data, samples, source, _ = _fixture(tmp_path)
    cache = tmp_path / "cache"
    raw = {"request": {"example_id": "layout/one"}, "output": {"markdown": "ok"}}
    save(cache, "r-1-mini", source, 1, "ok", 1, 0.001, "public", raw)

    def fake_runner(command, check, env):
        assert check and env["PYTHONUTF8"] == "1"
        report_dir = Path(command[command.index("--report_dir") + 1])
        report_dir.mkdir()
        (report_dir / "_evaluation_results.csv").write_text("example_id,layout_grounding_pass_rate\nlayout/one,0.75\n", encoding="utf-8")

    assert score_model("r-1-mini", data, samples, cache, runner=fake_runner) == {"one": 0.75}
    assert json.loads((cache / "scores/samples/r-1-mini.json").read_text()) == {"one": 0.75}
    csv_path = tmp_path / "scores.csv"
    csv_path.write_text("example_id,layout_grounding_pass_rate\nlayout/one,0.5\n", encoding="utf-8")
    assert read_scores(csv_path) == {"one": 0.5}


def test_strategy_costs_tolerance_and_missing_scores():
    results = {
        "r-1-mini": {"md": "body", "cost_usd": 0.001, "score": 0.7},
        "r-1": {"cost_usd": 0.01, "score": 0.8},
    }
    assert page_strategies(results)["routed"]["cost_usd"] == 0.001
    assert page_strategies(results, tolerance=0.11)["oracle"]["model"] == "r-1-mini"
    assert page_strategies(results)["oracle"]["model"] == "r-1"
    assert aggregate([{"results": {"r-1-mini": {"score": 0.7}, "r-1": {"score": None}}}])["r-1-only"]["score"] is None


def test_routed_strategy_sums_both_costs_and_counts_r1():
    results = {
        "r-1-mini": {"md": '<table><td colspan="2">1</td></table>', "cost_usd": 0.001, "score": 0.7},
        "r-1": {"cost_usd": 0.01, "score": 0.8},
    }
    aggregate_result = aggregate([{"results": results}])["routed"]
    assert aggregate_result["cost_usd"] == 0.011
    assert aggregate_result["counts"] == {"r-1": 1}


def test_failed_rescore_removes_old_score_and_report_uses_null(tmp_path):
    data, samples, source, _ = _fixture(tmp_path)
    cache = tmp_path / "cache"
    save(cache, "r-1-mini", source, 1, "mini", 1, 0.001, "public", {"raw": True})
    save(cache, "r-1", source, 1, "r1", 1, 0.01, "public", {"raw": True})
    score_dir = cache / "scores/samples"
    score_dir.mkdir(parents=True)
    for model in ("r-1-mini", "r-1"):
        (score_dir / f"{model}.json").write_text('{"one":0.8}', encoding="utf-8")
    assert build_report(data, samples, cache, tmp_path / "out")[0]["scored_pages"] == 1

    def failed_runner(command, check, env):
        raise subprocess.CalledProcessError(1, command)

    with pytest.raises(RouterError, match="채점 실행 실패"):
        score_model("r-1", data, samples, cache, runner=failed_runner)
    assert not (score_dir / "r-1.json").exists()
    summary, pages = build_report(data, samples, cache, tmp_path / "out")
    assert summary["scored_pages"] == 0
    assert pages[0]["results"]["r-1"]["score"] is None


def test_score_missing_csv_raises_router_error(tmp_path):
    data, samples, _source, _ = _fixture(tmp_path)

    def no_csv_runner(command, check, env):
        (Path(command[command.index("--report_dir") + 1])).mkdir()

    with pytest.raises(RouterError, match="결과 CSV가 없습니다"):
        score_model("r-1-mini", data, samples, tmp_path / "cache", runner=no_csv_runner)


def test_report_keys_and_ground_truth_filter(tmp_path):
    data, samples, source, _ = _fixture(tmp_path)
    cache = tmp_path / "cache"
    save(cache, "r-1-mini", source, 1, "body", 1, 0.001, "public", {"raw": True})
    save(cache, "r-1", source, 1, "body2", 2, 0.01, "public", {"raw": True})
    score_dir = cache / "scores/samples"
    score_dir.mkdir(parents=True)
    for model in ("r-1-mini", "r-1"):
        (score_dir / f"{model}.json").write_text('{"one":0.8}', encoding="utf-8")
    summary, pages = build_report(data, samples, cache, tmp_path / "out")
    assert set(summary) == {
        "generated_at", "metric", "dataset", "run_id", "dataset_id", "dataset_source", "pages_list", "gt_note",
        "pages", "scored_pages", "oracle_tolerance", "strategies",
    }
    assert summary["run_id"] == "samples"
    assert summary["pages_list"]["path"].endswith("samples.txt")
    assert len(pages[0]["gt"]) == 1
    assert pages[0]["routed"]["reasons"] == ["no_table"]
    assert pages[0]["title"] is None
    summary_path, pages_path = write_report(data, samples, cache, tmp_path / "written")
    assert summary_path == tmp_path / "written/runs/samples/summary.json"
    assert json.loads(summary_path.read_text(encoding="utf-8"))["pages"] == 1
    assert json.loads(pages_path.read_text(encoding="utf-8"))[0]["id"] == "one-p1"
    runs = json.loads((tmp_path / "written/runs.json").read_text(encoding="utf-8"))["runs"]
    assert [run["path"] for run in runs] == ["runs/samples"]



def test_report_title_from_ground_truth_metadata(tmp_path):
    data, samples, _first, _second = _fixture(tmp_path)
    test_path = data / "one.test.json"
    test = json.loads(test_path.read_text(encoding="utf-8"))
    test["metadata"] = {"original_filename": "IBM-i-s5445349.pdf", "page_no": 122}
    test_path.write_text(json.dumps(test), encoding="utf-8")
    _, pages = build_report(data, samples, tmp_path / "cache", tmp_path / "out")
    assert pages[0]["title"] == "IBM-i-s5445349.pdf · 원본 122쪽"
    test["metadata"] = {"original_filename": "only-name.pdf"}
    test_path.write_text(json.dumps(test), encoding="utf-8")
    _, pages = build_report(data, samples, tmp_path / "cache", tmp_path / "out")
    assert pages[0]["title"] == "only-name.pdf"


def test_report_boxes_from_raw_in_reading_order(tmp_path):
    data, samples, source, _ = _fixture(tmp_path)
    cache = tmp_path / "cache"
    items = [
        {"value": "아래", "bbox": {"label": "Text", "x": 0.1, "y": 0.5, "w": 0.2, "h": 0.05}},
        {"value": "위", "bbox": {"label": "Title", "x": 0.1, "y": 0.1, "w": 0.3, "h": 0.04}},
    ]
    save(cache, "r-1-mini", source, 1, "body", 1, 0.001, "api", {"output": {"layout_pages": [{"items": items}]}})
    save(cache, "r-1", source, 1, "body2", 2, 0.01, "api")  # raw.json 없음
    _, pages = build_report(data, samples, cache, tmp_path / "out")
    assert pages[0]["results"]["r-1-mini"]["boxes"] == [
        {"label": "Text", "bbox": [0.1, 0.5, 0.2, 0.05], "text": "아래"},
        {"label": "Title", "bbox": [0.1, 0.1, 0.3, 0.04], "text": "위"},
    ]
    assert "boxes" not in pages[0]["results"]["r-1"]
    # 상자가 없는 raw도 키를 뺀다.
    save(cache, "r-1", source, 1, "body2", 2, 0.01, "api", {"output": {"markdown": "body2"}}, force=True)
    _, pages = build_report(data, samples, cache, tmp_path / "out")
    assert "boxes" not in pages[0]["results"]["r-1"]


def _chart_cache(tmp_path):
    """one.pdf, two.pdf 모두 그림이 있는 mini 저장본과 두 모델의 점수."""
    data, samples, first, second = _fixture(tmp_path)
    samples.write_text("one\ntwo\n", encoding="utf-8")
    # 쪽 자르기(extract_page)가 읽을 수 있게 진짜 PDF로 바꾼다.
    for width, source in ((100, first), (200, second)):
        writer = PdfWriter()
        writer.add_blank_page(width=width, height=100)
        writer.write(source)
    cache = tmp_path / "cache"
    raw = {"raw_output": {"result": {"chunks": [{"blocks": [{"type": "Figure", "content": "막대 그래프"}]}]}}}
    for source in (first, second):
        save(cache, "r-1-mini", source, 1, "본문", 1, 0.001, "api", raw)
        save(cache, "r-1", source, 1, "본문", 1, 0.01, "api")
    score_dir = cache / "scores/samples"
    score_dir.mkdir(parents=True)
    for model in ("r-1-mini", "r-1"):
        (score_dir / f"{model}.json").write_text('{"one":0.8,"two":0.6}', encoding="utf-8")
    return data, samples, cache


def _judge_first_only():
    answers = iter([ChartJudgement(True, 0.9, 0.00001), ChartJudgement(False, 0.1, 0.00001)])
    return lambda markdown, figures, key: next(answers)


def never_called(*args):
    raise AssertionError("호출하면 안 된다")


def test_collect_charts_asks_before_calls_and_does_not_repeat(tmp_path):
    data, samples, cache = _chart_cache(tmp_path)
    messages = []

    def yes(message):
        messages.append(message)
        return True

    counts = collect_charts(data, samples, cache, "j", "l", yes, judge=_judge_first_only(), chart_parser=lambda pdf, key, **kwargs: "차트 결과")
    assert counts == (2, 1)
    assert "2쪽을 Jev로" in messages[0] and "최대 2쪽, $0.07" in messages[0]
    assert "글자 수로 어림한 추정치" in messages[0]
    assert "1쪽을 LlamaParse로" in messages[1] and "$0.04" in messages[1]
    assert collect_charts(data, samples, cache, "j", "l", never_called, judge=never_called, chart_parser=never_called) == (0, 0)


def test_collect_charts_declined_calls_nothing(tmp_path):
    data, samples, cache = _chart_cache(tmp_path)
    assert collect_charts(data, samples, cache, "j", "l", lambda m: False, judge=never_called, chart_parser=never_called) == (0, 0)


def test_report_includes_llamaparse_result_without_inventing_score(tmp_path):
    data, samples, cache = _chart_cache(tmp_path)
    before, _ = build_report(data, samples, cache, tmp_path / "out")
    collect_charts(data, samples, cache, "j", "l", lambda m: True, judge=_judge_first_only(), chart_parser=lambda pdf, key, **kwargs: "차트 결과")
    summary, pages = build_report(data, samples, cache, tmp_path / "out")
    chart, photo = pages
    result = chart["results"]["llamaparse-agentic-plus"]
    assert (result["md"], result["cost_usd"], result["score"], result["origin"]) == ("차트 결과", 0.0375, None, "api")
    assert "boxes" not in result
    assert chart["routed"]["model"] == "llamaparse-agentic-plus"
    assert chart["routed"]["reasons"] == ["chart"]
    assert chart["routed"]["score"] is None
    assert chart["routed"]["cost_usd"] == pytest.approx(0.03851)
    assert "llamaparse-agentic-plus" not in photo["results"]
    assert photo["routed"]["cost_usd"] == pytest.approx(0.00101)
    routed = summary["strategies"][2]
    assert routed["score"] is None
    assert routed["counts"] == {"r-1-mini": 1, "llamaparse-agentic-plus": 1}
    assert routed["cost_usd"] == pytest.approx(0.03952)
    assert summary["scored_pages"] == 2
    # 다른 전략은 LlamaParse를 모으기 전과 같다.
    assert [s for s in summary["strategies"] if s["name"] != "routed"] == [s for s in before["strategies"] if s["name"] != "routed"]


def test_chart_page_without_llamaparse_result_omits_key(tmp_path):
    data, samples, cache = _chart_cache(tmp_path)
    answers = iter([True, False])  # 판정은 하고 파싱은 거절
    collect_charts(data, samples, cache, "j", "l", lambda m: next(answers), judge=_judge_first_only(), chart_parser=never_called)
    _, pages = build_report(data, samples, cache, tmp_path / "out")
    assert pages[0]["routed"]["model"] == "llamaparse-agentic-plus"
    assert "llamaparse-agentic-plus" not in pages[0]["results"]


def test_unfinished_llamaparse_job_is_resumed_not_recreated(tmp_path):
    data, samples, cache = _chart_cache(tmp_path)
    created, messages = [], []

    def times_out(pdf, key, on_job, job_id, on_result):
        assert job_id is None
        created.append("job-1")
        on_job("job-1")
        raise RouterError("시간 초과")

    with pytest.raises(RouterError, match="작업 ID를 저장했습니다"):
        collect_charts(data, samples, cache, "j", "l", lambda m: True, judge=_judge_first_only(), chart_parser=times_out)

    def resumes(pdf, key, on_job, job_id, on_result):
        assert job_id == "job-1"
        return "차트 결과"

    def yes(message):
        messages.append(message)
        return True

    assert collect_charts(data, samples, cache, "j", "l", yes, judge=never_called, chart_parser=resumes) == (0, 1)
    assert created == ["job-1"]
    assert "$0.00" in messages[0] and "새 작업을 만들지 않습니다" in messages[0]
    assert not list(cache.glob("**/*.job.json"))


def test_collected_llamaparse_boxes_are_saved_and_reported(tmp_path):
    data, samples, cache = _chart_cache(tmp_path)

    def box(label):
        return {"x": 61.2, "y": 79.2, "w": 306.0, "h": 396.0, "label": label, "confidence": 1.0, "start_index": 0, "end_index": 2}

    response = {
        "job": {"status": "COMPLETED"},
        "markdown": {"pages": [{"markdown": "차트 결과"}]},
        "items": {"pages": [{"page_number": 1, "page_width": 612.0, "page_height": 792.0, "items": [
            {"type": "list", "md": "- 묶음", "bbox": [box("list")], "items": [{"type": "text", "md": "본문", "value": "본문", "bbox": [box("text")]}]},
            {"type": "table", "md": "|표|", "bbox": [box("chart")]},
        ]}]},
    }

    def parser(pdf, key, on_job, job_id, on_result):
        on_result(response)
        return "차트 결과"

    collect_charts(data, samples, cache, "j", "l", lambda m: True, judge=_judge_first_only(), chart_parser=parser)
    _, pages = build_report(data, samples, cache, tmp_path / "out")
    result = pages[0]["results"]["llamaparse-agentic-plus"]
    assert [(item["label"], item["text"]) for item in result["boxes"]] == [("Text", "본문"), ("Picture", "|표|")]
    assert result["boxes"][0]["bbox"] == pytest.approx([0.1, 0.1, 0.5, 0.5])


def test_llamaparse_response_without_boxes_is_kept_but_not_scored(tmp_path):
    data, samples, cache = _chart_cache(tmp_path)
    response = {"job": {"status": "COMPLETED"}, "markdown": {"pages": [{"markdown": "차트 결과"}]}}

    def parser(pdf, key, on_job, job_id, on_result):
        on_result(response)
        return "차트 결과"

    collect_charts(data, samples, cache, "j", "l", lambda m: True, judge=_judge_first_only(), chart_parser=parser)
    _, pages = build_report(data, samples, cache, tmp_path / "out")
    assert "boxes" not in pages[0]["results"]["llamaparse-agentic-plus"]
    saved = load(cache, "llamaparse-agentic-plus", data / f"{pages[0]['doc']}.pdf")
    assert saved["raw"] == {"raw_output": response}

    def runner(command, check, env):
        assert not list(Path(command[3]).glob("**/*.result.json"))
        report_dir = Path(command[command.index("--report_dir") + 1])
        report_dir.mkdir()
        (report_dir / "_evaluation_results.csv").write_text("example_id,layout_grounding_pass_rate\n", encoding="utf-8")

    with pytest.raises(RouterError, match="하나도"):
        score_model("llamaparse-agentic-plus", data, samples, cache, runner=runner)


def test_llamaparse_box_without_label_uses_item_type(tmp_path):
    data, samples, cache = _chart_cache(tmp_path)

    def box():
        return {"x": 61.2, "y": 79.2, "w": 306.0, "h": 396.0}

    response = {
        "job": {"status": "COMPLETED"},
        "markdown": {"pages": [{"markdown": "차트 결과"}]},
        "items": {"pages": [{"page_number": 1, "page_width": 612.0, "page_height": 792.0, "items": [
            {"type": "heading", "md": "# 제목", "value": "제목", "bbox": [box()]},
            {"type": "table", "md": "|표|", "bbox": [box()]},
            {"type": "link", "md": "[a](b)", "bbox": [box()]},
        ]}]},
    }

    def parser(pdf, key, on_job, job_id, on_result):
        on_result(response)
        return "차트 결과"

    collect_charts(data, samples, cache, "j", "l", lambda m: True, judge=_judge_first_only(), chart_parser=parser)
    _, pages = build_report(data, samples, cache, tmp_path / "out")
    boxes = pages[0]["results"]["llamaparse-agentic-plus"]["boxes"]
    assert [item["label"] for item in boxes] == ["Section-header", "Table", "Text"]
    saved = load(cache, "llamaparse-agentic-plus", data / f"{pages[0]['doc']}.pdf")
    segments = [item["layout_segments"][0]["label"] for item in saved["raw"]["output"]["layout_pages"][0]["items"]]
    assert segments == ["heading", "table", "text"]


def test_failed_raw_write_leaves_page_uncached(tmp_path, monkeypatch):
    _data, _, source, _ = _fixture(tmp_path)
    cache = tmp_path / "cache"
    write_text = Path.write_text

    def fail_on_raw(path, *args, **kwargs):
        if path.name.endswith(".raw.json"):
            raise OSError("디스크 가득 참")
        return write_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", fail_on_raw)
    with pytest.raises(OSError):
        save(cache, "llamaparse-agentic-plus", source, 1, "body", 1, 0.0375, "api", {"raw_output": {}})
    assert load(cache, "llamaparse-agentic-plus", source) is None


def test_empty_scores_are_an_error_not_an_empty_file(tmp_path):
    data, samples, source, _ = _fixture(tmp_path)
    cache = tmp_path / "cache"
    save(cache, "r-1", source, 1, "r1", 1, 0.01, "public", {"output": {}})
    target = cache / "scores/samples/r-1.json"
    target.parent.mkdir(parents=True)
    target.write_text('{"one":0.8}', encoding="utf-8")

    def runner(command, check, env):
        report_dir = Path(command[command.index("--report_dir") + 1])
        report_dir.mkdir()
        (report_dir / "_evaluation_results.csv").write_text("example_id,layout_grounding_pass_rate\nlayout/one,\n", encoding="utf-8")

    with pytest.raises(RouterError, match="llama-cloud"):
        score_model("r-1", data, samples, cache, runner=runner)
    assert not target.exists()

import json
import subprocess
from pathlib import Path

import pytest

from parser_router.errors import RouterError
from parser_router.eval.collect import from_public
from parser_router.eval.report import build_report, write_report
from parser_router.eval.score import read_scores, score_model
from parser_router.eval.store import load, save
from parser_router.eval.strategies import aggregate, page_strategies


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
        "r-1-mini": {"md": "| a |\n|---|\n| 1 |", "cost_usd": 0.001, "score": 0.7},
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

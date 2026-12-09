import json
from pathlib import Path

import pytest

from parser_router.errors import RouterError
from parser_router.eval import cli
from parser_router.eval.datasets import DATASETS, PARSEBENCH, get_dataset, run_id
from parser_router.eval.doclaynet import (
    frame_mismatch,
    has_text,
    prepare,
    row_to_test_case,
)
from parser_router.eval.report import update_runs_index
from parser_router.eval.sampling import next_sample, read_list, sample_files

ROOT = Path(__file__).resolve().parents[2]


def _row(page_hash, cells=None, category=10):
    return {
        "metadata": {"coco_width": 1025, "coco_height": 1025, "original_width": 612.0, "original_height": 792.0, "page_hash": page_hash, "doc_category": "manuals", "original_filename": "a.pdf", "page_no": 3, "collection": "c"},
        "bboxes": [[102.5, 205.0, 512.5, 102.5], [0, 0, 1025, 1025]],
        "category_id": [category, 7],
        "pdf_cells": [cells if cells is not None else [{"text": "Hello"}, {"text": " world "}], [{"text": "inside picture"}]],
        "pdf": f"%PDF-{page_hash}".encode(),
    }


def test_parsebench_defaults_unchanged():
    assert get_dataset("parsebench-layout") is PARSEBENCH
    assert PARSEBENCH.data_dir == Path("../parser-assess/data/parsebench-2/data_parsebench-2/layout")
    assert run_id(PARSEBENCH.default_samples) == "parsebench-layout-514"
    assert (ROOT / PARSEBENCH.default_samples).is_file()
    assert set(DATASETS) == {"parsebench-layout", "doclaynet-test"}
    with pytest.raises(RouterError, match="모르는 데이터셋"):
        get_dataset("omnidocbench")


def test_doclaynet_row_conversion():
    case = row_to_test_case(_row("abc"))
    text, picture = case["test_rules"]
    assert text["bbox"] == [0.1, 0.2, 0.5, 0.1]
    assert text["canonical_class"] == "Text"
    assert text["content"] == {"type": "text", "text": "Hello world"}
    assert picture["canonical_class"] == "Picture"
    assert picture["attributes"] == {"grade": "box"}
    assert picture["content"] is None
    assert case["tags"] == ["manuals"]
    assert has_text(case)
    assert row_to_test_case(_row("abc", category=8))["test_rules"][0]["attributes"] == {"title_level": "section-header"}


def test_doclaynet_prepare_excludes_overlap_and_counts_no_text(tmp_path):
    data = tmp_path / "doclaynet/layout"
    rows = [_row("keep"), _row("overlap"), _row("blank", cells=[])]
    sizes = {b"%PDF-keep": (612.0, 792.0), b"%PDF-blank": (792.0, 612.0)}
    manifest = prepare(tmp_path / "raw", data, {"doclaynet__overlap"}, rows=rows, page_size=sizes.__getitem__)
    assert manifest["rows"] == 3
    assert manifest["written"] == 2
    assert manifest["excluded_parsebench_overlap"] == ["doclaynet__overlap"]
    assert manifest["no_text_pages"] == ["doclaynet__blank"]
    assert manifest["frame_mismatch_pages"] == [{"doc": "doclaynet__blank", "pdf_size": [792.0, 612.0], "original_size": [612.0, 792.0]}]
    assert (data / "doclaynet__blank.pdf").exists()  # 어긋나도 빼지 않고 표시만 한다
    assert (data / "doclaynet__keep.pdf").read_bytes() == b"%PDF-keep"
    assert not (data / "doclaynet__overlap.pdf").exists()
    assert json.loads((tmp_path / "doclaynet/manifest.json").read_text(encoding="utf-8"))["written"] == 2


def _cropped_rotated_pdf() -> bytes:
    """MediaBox 612×792, CropBox 500×700, /Rotate 90 → 화면 페이지는 700×500."""
    import io

    from pypdf import PdfWriter
    from pypdf.generic import RectangleObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    page.cropbox = RectangleObject([50, 40, 550, 740])
    page.rotate(90)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_frame_check_uses_visible_page_with_cropbox_and_rotation():
    pytest.importorskip("pypdfium2")
    pdf = _cropped_rotated_pdf()
    meta = {"page_hash": "x", "original_width": 700.0, "original_height": 500.0}
    assert frame_mismatch(pdf, meta) is None
    wrong = frame_mismatch(pdf, {**meta, "original_width": 612.0, "original_height": 792.0})
    assert wrong == {"doc": "doclaynet__x", "pdf_size": [700.0, 500.0], "original_size": [612.0, 792.0]}


def _docs(data, names):
    data.mkdir(parents=True, exist_ok=True)
    for name in names:
        (data / f"{name}.pdf").write_bytes(name.encode())
        (data / f"{name}.test.json").write_text("{}", encoding="utf-8")


def test_samples_do_not_overlap_and_follow_fixed_order(tmp_path):
    data = tmp_path / "layout"
    _docs(data, [f"doclaynet__{index:03d}" for index in range(30)])
    samples = tmp_path / "samples"
    first = next_sample("doclaynet-test", data, samples, 10, exclude={"doclaynet__000"})
    second = next_sample("doclaynet-test", data, samples, 10, exclude={"doclaynet__000"})
    third = next_sample("doclaynet-test", data, samples, 5, exclude={"doclaynet__000"})
    assert [path.name for path in (first, second, third)] == ["doclaynet-test-10.txt", "doclaynet-test-10-2.txt", "doclaynet-test-5.txt"]
    lists = [set(read_list(path)) for path in sample_files(samples, "doclaynet-test")]
    assert sum(len(items) for items in lists) == len(set().union(*lists)) == 25
    assert "doclaynet__000" not in set().union(*lists)
    # 같은 시드면 처음부터 다시 만들어도 같은 첫 표본이 나온다.
    again = next_sample("doclaynet-test", data, tmp_path / "other", 10, exclude={"doclaynet__000"})
    assert read_list(again) == read_list(first)
    with pytest.raises(RouterError, match="남은 쪽"):
        next_sample("doclaynet-test", data, samples, 10, exclude={"doclaynet__000"})


def test_repository_samples_do_not_overlap():
    """커밋된 DocLayNet 목록끼리, 그리고 ParseBench 목록과 겹치지 않는다."""
    parsebench = set(read_list(ROOT / PARSEBENCH.default_samples))
    lists = [set(read_list(path)) for path in sample_files(ROOT / "samples", "doclaynet-test")]
    union = set().union(*lists) if lists else set()
    assert sum(len(items) for items in lists) == len(union)
    assert not union & parsebench


def test_runs_index_upserts_and_sorts(tmp_path):
    def summary(identifier, pages):
        return {"run_id": identifier, "pages": pages, "scored_pages": pages, "generated_at": "t"}

    update_runs_index(tmp_path, summary("parsebench-layout-514", 514), PARSEBENCH)
    update_runs_index(tmp_path, summary("doclaynet-test-100", 100), get_dataset("doclaynet-test"))
    update_runs_index(tmp_path, summary("doclaynet-test-100-2", 100), get_dataset("doclaynet-test"))
    update_runs_index(tmp_path, summary("doclaynet-test-100", 100), get_dataset("doclaynet-test"))
    runs = json.loads((tmp_path / "runs.json").read_text(encoding="utf-8"))["runs"]
    assert [run["id"] for run in runs] == ["doclaynet-test-100", "doclaynet-test-100-2", "parsebench-layout-514"]
    assert runs[0]["label"] == "DocLayNet test 100쪽"
    assert runs[1]["label"] == "DocLayNet test 100쪽 (doclaynet-test-100-2)"
    assert runs[2]["path"] == "runs/parsebench-layout-514"


def test_cli_requires_samples_for_doclaynet(capsys):
    assert cli.main(["report", "--dataset", "doclaynet-test"]) == 2
    assert "--samples" in capsys.readouterr().err

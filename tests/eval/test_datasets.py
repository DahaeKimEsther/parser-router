import json
from pathlib import Path

import pytest

from parser_router.errors import RouterError
from parser_router.eval.datasets import (
    DATASETS,
    PARSEBENCH,
    Dataset,
    get_dataset,
    run_id,
)
from parser_router.eval.report import update_runs_index

ROOT = Path(__file__).resolve().parents[2]


def test_parsebench_defaults_unchanged():
    assert get_dataset("parsebench-layout") is PARSEBENCH
    assert PARSEBENCH.data_dir == Path("../parser-assess/data/parsebench-2/data_parsebench-2/layout")
    assert run_id(PARSEBENCH.default_samples) == "parsebench-layout-514"
    assert (ROOT / PARSEBENCH.default_samples).is_file()
    assert set(DATASETS) == {"parsebench-layout"}
    with pytest.raises(RouterError, match="모르는 데이터셋"):
        get_dataset("omnidocbench")


def test_runs_index_upserts_and_sorts(tmp_path):
    def summary(identifier, pages):
        return {"run_id": identifier, "pages": pages, "scored_pages": pages, "generated_at": "t"}

    other = Dataset(id="other-set", label="Other", data_dir=Path("x"), source={}, gt_note="")
    update_runs_index(tmp_path, summary("parsebench-layout-514", 514), PARSEBENCH)
    update_runs_index(tmp_path, summary("other-set-100", 100), other)
    update_runs_index(tmp_path, summary("other-set-100-2", 100), other)
    update_runs_index(tmp_path, summary("other-set-100", 100), other)
    runs = json.loads((tmp_path / "runs.json").read_text(encoding="utf-8"))["runs"]
    assert [run["id"] for run in runs] == ["other-set-100", "other-set-100-2", "parsebench-layout-514"]
    assert runs[0]["label"] == "Other 100쪽"
    assert runs[1]["label"] == "Other 100쪽 (other-set-100-2)"
    assert runs[2]["path"] == "runs/parsebench-layout-514"

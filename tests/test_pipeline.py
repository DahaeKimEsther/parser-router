import json
import shutil

import pytest

from parser_router import cli
from parser_router.errors import RouterError
from parser_router.pipeline import run
from samples import samples


def fake_parser(page_pdf, model, api_key):
    return f"# {model} {len(page_pdf)}"


def never_called(*args):
    raise AssertionError("업로드하면 안 된다")


def test_run_writes_markdown_and_record(tmp_path):
    (source,) = samples(1)
    md = run(source, 1, tmp_path / "out", "key", parser=fake_parser)

    assert md.name.startswith(f"{source.stem}-") and md.name.endswith("-p1.md")
    assert md.read_text(encoding="utf-8") == f"# r-1-mini {source.stat().st_size}"
    record = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert set(record) == {"page", "model", "reasons", "decide_seconds", "parse_seconds", "runs", "cost_usd"}
    assert record["model"] == "r-1-mini"
    assert record["page"] == 1
    assert record["reasons"] == ["no_table"]
    assert record["cost_usd"] == 0.001
    assert record["runs"]["r-1-mini"]["cost_usd"] == 0.001


def test_same_name_different_content_does_not_overwrite(tmp_path):
    first, second = samples(2)
    outputs = []
    for folder, source in (("a", first), ("b", second)):
        (tmp_path / folder).mkdir()
        shutil.copy(source, tmp_path / folder / "same.pdf")
        outputs.append(run(tmp_path / folder / "same.pdf", 1, tmp_path / "out", "key", parser=fake_parser))
    assert outputs[0] != outputs[1]
    assert all(path.is_file() for path in outputs)


def test_unwritable_output_fails_before_upload(tmp_path):
    (source,) = samples(1)
    blocked = tmp_path / "out"
    blocked.write_text("폴더가 아니라 파일", encoding="utf-8")
    with pytest.raises(RouterError, match="출력 폴더"):
        run(source, 1, blocked, "key", parser=never_called)


def test_page_out_of_range_fails_before_upload(tmp_path):
    (source,) = samples(1)
    with pytest.raises(RouterError, match="전체 1쪽"):
        run(source, 2, tmp_path / "out", "key", parser=never_called)


@pytest.mark.parametrize(("name", "content", "message"), [("none.pdf", None, "파일"), ("secret.txt", b"KEY=abc", "PDF")])
def test_bad_input_fails_before_upload(tmp_path, name, content, message):
    path = tmp_path / name
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(RouterError, match=message):
        run(path, 1, tmp_path / "out", "key", parser=never_called)


def test_cli_without_api_key(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("REDUCTO_API_KEY", raising=False)
    assert cli.main(["any.pdf", "--page", "1"]) == 2
    assert "REDUCTO_API_KEY" in capsys.readouterr().err


@pytest.mark.parametrize("line", ["REDUCTO_API_KEY=abc", 'REDUCTO_API_KEY="abc"', "﻿REDUCTO_API_KEY=abc"])
def test_api_key_from_dotenv(tmp_path, monkeypatch, line):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("REDUCTO_API_KEY", raising=False)
    (tmp_path / ".env").write_text(line + "\n", encoding="utf-8")
    assert cli.load_api_key() == "abc"


TABLE = "| a |\n|---|\n| 1 |"


def table_parser(calls, r1_error=None):
    def parser(page_pdf, model, api_key):
        calls.append(model)
        if model == "r-1" and r1_error:
            raise r1_error
        return f"{model}\n{TABLE}"

    return parser


def test_table_page_is_parsed_again_with_r1(tmp_path):
    (source,) = samples(1)
    calls = []
    md = run(source, 1, tmp_path / "out", "key", parser=table_parser(calls))

    assert calls == ["r-1-mini", "r-1"]
    assert md.read_text(encoding="utf-8").startswith("r-1\n")
    assert md.with_name(f"{md.stem}.r-1-mini.md").read_text(encoding="utf-8").startswith("r-1-mini\n")
    record = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert (record["model"], record["reasons"]) == ("r-1", ["table"])
    assert record["cost_usd"] == 0.011
    assert set(record["runs"]) == {"r-1-mini", "r-1"}


def test_mini_result_is_kept_when_r1_fails(tmp_path):
    (source,) = samples(1)
    parser = table_parser([], r1_error=RouterError("r-1 실패"))
    with pytest.raises(RouterError, match="r-1-mini 결과는 저장"):
        run(source, 1, tmp_path / "out", "key", parser=parser)

    (md,) = (path for path in (tmp_path / "out").glob("*.md") if ".r-1-mini.md" not in path.name)
    assert md.read_text(encoding="utf-8").startswith("r-1-mini\n")
    record = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert record["model"] == "r-1-mini"
    assert record["reasons"] == ["table"]

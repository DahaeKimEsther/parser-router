import json
import shutil
from pathlib import Path

import pytest

from parser_router import cli
from parser_router.errors import RouterError
from parser_router.eval import cli as eval_cli
from parser_router.jev import ChartJudgement
from parser_router.pipeline import run, run_parser
from parser_router.reducto import Box, ParsedPage
from samples import samples


def fake_parser(page_pdf, model, api_key):
    return ParsedPage(f"# {model} {len(page_pdf)}")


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


def test_dotenv_not_utf8_is_router_error_without_key_value(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("REDUCTO_API_KEY", raising=False)
    (tmp_path / ".env").write_text("REDUCTO_API_KEY=fake-secret-value\n", encoding="utf-16")
    with pytest.raises(RouterError, match="UTF-8") as error:
        cli.load_api_key()
    assert "fake-secret-value" not in str(error.value)
    assert error.value.__context__ is None and error.value.__cause__ is None


def test_load_api_keys_raises_dotenv_encoding_error_not_missing_key(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("REDUCTO_API_KEY", raising=False)
    monkeypatch.delenv("LLAMA_CLOUD_API_KEY", raising=False)
    (tmp_path / ".env").write_text("REDUCTO_API_KEY=fake-secret-value\n", encoding="utf-16")
    with pytest.raises(RouterError, match="UTF-8") as error:
        cli.load_api_keys("REDUCTO_API_KEY", "LLAMA_CLOUD_API_KEY")
    assert "fake-secret-value" not in str(error.value)
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert "가 없습니다" not in str(error.value)


def test_env_var_wins_over_broken_dotenv(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("REDUCTO_API_KEY", "from-env")
    monkeypatch.setenv("LLAMA_CLOUD_API_KEY", "llama-env")
    (tmp_path / ".env").write_text("REDUCTO_API_KEY=other\n", encoding="utf-16")
    assert cli.load_api_key() == "from-env"
    assert cli.load_api_keys("REDUCTO_API_KEY", "LLAMA_CLOUD_API_KEY") == ["from-env", "llama-env"]


TABLE = '<table><tr><td colspan="2">1</td></tr></table>'


def table_parser(calls, r1_error=None):
    def parser(page_pdf, model, api_key):
        calls.append(model)
        if model == "r-1" and r1_error:
            raise r1_error
        return ParsedPage(f"{model}\n{TABLE}")

    return parser


def test_table_page_is_parsed_again_with_r1(tmp_path):
    (source,) = samples(1)
    calls = []
    md = run(source, 1, tmp_path / "out", "key", parser=table_parser(calls))

    assert calls == ["r-1-mini", "r-1"]
    assert md.read_text(encoding="utf-8").startswith("r-1\n")
    assert md.with_name(f"{md.stem}.r-1-mini.md").read_text(encoding="utf-8").startswith("r-1-mini\n")
    record = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert (record["model"], record["reasons"]) == ("r-1", ["complex_table"])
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
    assert record["reasons"] == ["complex_table"]


def figure_parser(page_pdf, model, api_key):
    return ParsedPage("본문", ("막대 그래프",))


@pytest.mark.parametrize(("has_chart", "model", "cost"), [(True, "llamaparse-agentic-plus", 0.0385), (False, "r-1-mini", 0.001)])
def test_figure_page_is_judged_and_routed(tmp_path, has_chart, model, cost):
    (source,) = samples(1)

    def judge(markdown, figures, key):
        assert (figures, key) == (("막대 그래프",), "jev")
        return ChartJudgement(has_chart, 0.9 if has_chart else 0.1, 0.00001)

    def chart_parser(page_pdf, key, on_job, job_id):
        assert has_chart and key == "llama" and job_id is None
        on_job("job-1")
        return "차트 결과"

    md = run(source, 1, tmp_path / "out", "key", parser=figure_parser, jev_key="jev", llama_key="llama", judge=judge, chart_parser=chart_parser)

    record = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert record["model"] == model
    assert record["reasons"] == (["chart"] if has_chart else ["no_table"])
    assert record["cost_usd"] == pytest.approx(cost + 0.00001)
    assert record["judge"]["cost_usd"] == 0.00001
    assert "unfinished_job" not in record
    assert md.read_text(encoding="utf-8") == ("차트 결과" if has_chart else "본문")


def judge_fails(*args):
    raise RouterError("Jev 실패")


@pytest.mark.parametrize(
    ("markdown", "model", "reasons", "cost"),
    [("본문", "r-1-mini", ["no_table"], 0.001), (TABLE, "r-1", ["complex_table"], 0.011)],
)
def test_judge_failure_falls_back_to_table_rule(tmp_path, capsys, markdown, model, reasons, cost):
    (source,) = samples(1)

    def parser(page_pdf, requested, api_key):
        return ParsedPage(markdown, ("막대 그래프",))

    md = run(source, 1, tmp_path / "out", "key", parser=parser, judge=judge_fails, chart_parser=never_called)

    record = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert (record["model"], record["reasons"], record["cost_usd"]) == (model, reasons, cost)
    assert record["judge"]["error"] == "Jev 실패"
    assert "cost_usd" not in record["judge"]
    assert capsys.readouterr().err == "경고: Jev 판정에 실패해 차트 확인 없이 처리합니다: Jev 실패\n"


def chart_yes(markdown, figures, key):
    return ChartJudgement(True, 0.9, 0.00001)


def test_job_id_is_recorded_when_llamaparse_fails_after_upload(tmp_path):
    (source,) = samples(1)

    def chart_parser(page_pdf, key, on_job, job_id):
        on_job("job-1")
        raise RouterError("시간 초과")

    with pytest.raises(RouterError, match="r-1-mini 결과는 저장"):
        run(source, 1, tmp_path / "out", "key", parser=figure_parser, judge=chart_yes, chart_parser=chart_parser)
    (path,) = (tmp_path / "out").glob("*.json")
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["unfinished_job"] == {"model": "llamaparse-agentic-plus", "job_id": "job-1", "cost_usd": 0.0375}
    assert record["model"] == "r-1-mini"
    assert record["cost_usd"] == pytest.approx(0.00101)


def test_rerun_resumes_unfinished_llamaparse_job(tmp_path):
    (source,) = samples(1)
    out = tmp_path / "out"
    seen = []

    def times_out(page_pdf, key, on_job, job_id):
        on_job("job-1")
        raise RouterError("시간 초과")

    def resumes(page_pdf, key, on_job, job_id):
        seen.append(job_id)
        return "차트 결과"

    with pytest.raises(RouterError, match="job-1"):
        run(source, 1, out, "key", parser=figure_parser, judge=chart_yes, chart_parser=times_out)
    # 다시 실행하다 판정에 실패해 mini나 r-1로 끝나도 작업 ID는 남는다.
    for markdown in ("본문", TABLE):
        md = run(
            source, 1, out, "key",
            parser=lambda *args, markdown=markdown: ParsedPage(markdown, ("막대 그래프",)),
            judge=judge_fails, chart_parser=never_called,
        )
        assert json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))["unfinished_job"]["job_id"] == "job-1"
    md = run(source, 1, out, "key", parser=figure_parser, judge=chart_yes, chart_parser=resumes)

    assert seen == ["job-1"]
    record = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert "unfinished_job" not in record
    assert record["cost_usd"] == pytest.approx(0.001 + 0.00001 + 0.0375)


KEYS = ("REDUCTO_API_KEY", "JEV_API_KEY", "LLAMA_CLOUD_API_KEY")


@pytest.mark.parametrize("absent", [("JEV_API_KEY",), ("LLAMA_CLOUD_API_KEY",), KEYS])
def test_cli_names_missing_keys_before_any_call(tmp_path, monkeypatch, capsys, absent):
    monkeypatch.chdir(tmp_path)
    for name in KEYS:
        monkeypatch.setenv(name, "x")
    for name in absent:
        monkeypatch.delenv(name)
    monkeypatch.setattr(cli, "run", never_called)
    assert cli.main(["any.pdf", "--page", "1"]) == 2
    error = capsys.readouterr().err
    assert all((name in error) == (name in absent) for name in KEYS)


def test_cli_passes_all_keys(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in KEYS:
        monkeypatch.setenv(name, name.lower())
    seen = []
    monkeypatch.setattr(cli, "run", lambda *args, **kwargs: seen.append((args[3], kwargs)) or "out.md")
    assert cli.main(["any.pdf", "--page", "1"]) == 0
    assert seen == [("reducto_api_key", {"jev_key": "jev_api_key", "llama_key": "llama_cloud_api_key"})]


@pytest.mark.parametrize("absent", ["JEV_API_KEY", "LLAMA_CLOUD_API_KEY"])
def test_collect_charts_cli_checks_keys_before_any_call(tmp_path, monkeypatch, capsys, absent):
    monkeypatch.chdir(tmp_path)
    for name in KEYS:
        monkeypatch.setenv(name, "x")
    monkeypatch.delenv(absent)
    monkeypatch.setattr(eval_cli, "collect_charts", never_called)
    assert eval_cli.main(["collect-charts"]) == 2
    assert absent in capsys.readouterr().err


def fake_parse(page_pdf, key, *, on_job, job_id):
    return ParsedPage(f"# {key} {len(page_pdf)}", boxes=(Box("Text", 0.1, 0.2, 0.3, 0.4, 0.9),))


def test_run_parser_writes_md_and_record_under_parser_folder(tmp_path):
    (source,) = samples(1)
    md = run_parser(source, 1, tmp_path / "out", "r-1", "key", parse=fake_parse)

    assert md.parent == tmp_path / "out" / "r-1"
    assert md.name.startswith(f"{source.stem}-") and md.name.endswith("-p1.md")
    assert md.read_text(encoding="utf-8").startswith("# key ")
    record = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert set(record) == {"page", "model", "reasons", "decide_seconds", "parse_seconds", "runs", "cost_usd"}
    assert (record["model"], record["cost_usd"], list(record["runs"])) == ("r-1", 0.01, ["r-1"])
    assert record["runs"]["r-1"]["boxes"] == [{"label": "Text", "x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4, "confidence": 0.9}]
    # 기본 실행의 출력 위치는 건드리지 않는다.
    assert [path.name for path in (tmp_path / "out").iterdir()] == ["r-1"]


def test_run_parser_unknown_name_lists_available_names(tmp_path):
    (source,) = samples(1)
    with pytest.raises(RouterError, match="r-1-mini, r-1, llamaparse-agentic-plus"):
        run_parser(source, 1, tmp_path / "out", "other", "key", parse=never_called)


def test_run_parser_failure_before_upload_writes_nothing_but_folder(tmp_path):
    (source,) = samples(1)
    with pytest.raises(RouterError, match="전체 1쪽"):
        run_parser(source, 2, tmp_path / "out", "r-1", "key", parse=never_called)


def test_cli_parser_requires_only_that_parsers_key(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in KEYS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLAMA_CLOUD_API_KEY", "llama")
    monkeypatch.setattr(cli, "run", never_called)
    seen = []
    monkeypatch.setattr(cli, "run_parser", lambda *args: seen.append(args) or "out.md")
    assert cli.main(["any.pdf", "--page", "1", "--parser", "llamaparse-agentic-plus", "--out", "o"]) == 0
    assert seen == [(Path("any.pdf"), 1, Path("o"), "llamaparse-agentic-plus", "llama")]


def test_cli_parser_without_its_key_names_only_that_key(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    for name in KEYS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(cli, "run_parser", never_called)
    assert cli.main(["any.pdf", "--page", "1", "--parser", "r-1"]) == 2
    error = capsys.readouterr().err
    assert "REDUCTO_API_KEY" in error and "JEV_API_KEY" not in error and "LLAMA_CLOUD_API_KEY" not in error


def test_cli_unknown_parser_lists_names(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["any.pdf", "--page", "1", "--parser", "other"]) == 2
    assert "llamaparse-agentic-plus" in capsys.readouterr().err


def test_run_parser_records_llamaparse_job_and_rerun_resumes_it(tmp_path):
    (source,) = samples(1)
    out = tmp_path / "out"
    seen = []

    def times_out(page_pdf, key, *, on_job, job_id):
        seen.append(job_id)
        on_job("job-1")
        raise RouterError("시간 초과")

    def resumes(page_pdf, key, *, on_job, job_id):
        seen.append(job_id)
        return ParsedPage("차트 결과")

    with pytest.raises(RouterError, match="작업 job-1을 조회"):
        run_parser(source, 1, out, "llamaparse-agentic-plus", "key", parse=times_out)
    (path,) = (out / "llamaparse-agentic-plus").glob("*.json")
    assert json.loads(path.read_text(encoding="utf-8"))["unfinished_job"] == {
        "model": "llamaparse-agentic-plus", "job_id": "job-1", "cost_usd": 0.0375,
    }
    assert not list(path.parent.glob("*.md"))

    # 조회하다 또 실패해도 작업 ID는 남는다.
    with pytest.raises(RouterError, match="작업 job-1을 조회"):
        run_parser(source, 1, out, "llamaparse-agentic-plus", "key", parse=lambda *a, **k: (_ for _ in ()).throw(RouterError("아직 진행 중")))
    md = run_parser(source, 1, out, "llamaparse-agentic-plus", "key", parse=resumes)

    assert seen == [None, "job-1"]
    assert md.read_text(encoding="utf-8") == "차트 결과"
    record = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert "unfinished_job" not in record and record["cost_usd"] == 0.0375

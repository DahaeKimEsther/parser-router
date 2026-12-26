"""접속 코드 관리 명령(`python -m parser_router.server.codes`)."""

import pytest

from parser_router.server import codes
from parser_router.server.config import DATA_DIR_ENV
from parser_router.server.db import DEFAULT_LIMIT_USD, Database


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path))
    return tmp_path


def run(*argv):
    return codes.main(list(argv))


def test_add는_코드를_한_번_보여_주고_기본_한도는_5달러(data_dir, capsys):
    assert run("add", "민수") == 0
    output = capsys.readouterr().out
    code = next(word for word in output.split() if len(word) == 32)
    user = Database(data_dir).user_by_code(code)
    assert user.name == "민수" and user.limit_usd == DEFAULT_LIMIT_USD == 5.0 and user.spent_usd == 0
    assert "$5" in output


def test_add는_한도를_정할_수_있고_코드는_해시만_저장한다(data_dir, capsys):
    assert run("add", "지연", "--limit", "2.5") == 0
    code = next(word for word in capsys.readouterr().out.split() if len(word) == 32)
    assert Database(data_dir).user_by_code(code).limit_usd == 2.5
    assert code.encode() not in (data_dir / "app.db").read_bytes()


def test_같은_이름은_거절한다(data_dir, capsys):
    assert run("add", "민수") == 0
    capsys.readouterr()
    assert run("add", "민수") == 2
    assert "이미 있는 이름" in capsys.readouterr().err
    assert len(Database(data_dir).users()) == 1


def test_list는_이름과_사용액과_한도를_보여_주고_코드는_없다(data_dir, capsys):
    run("add", "민수", "--limit", "3")
    code = next(word for word in capsys.readouterr().out.split() if len(word) == 32)
    assert run("list") == 0
    output = capsys.readouterr().out
    assert "민수" in output and "사용 $0.0000 / 한도 $3" in output and code not in output


def test_limit은_한도를_바꾸고_서버가_켜져_있어도_바로_반영된다(data_dir, capsys):
    run("add", "민수")
    capsys.readouterr()
    db = Database(data_dir)  # 이미 열려 있는 연결(서버)
    assert run("limit", "민수", "5") == 0
    assert [user.limit_usd for user in db.users()] == [5.0]


def test_없는_이름의_한도_변경은_거절한다(data_dir, capsys):
    assert run("limit", "없음", "5") == 2
    assert "없는 이름" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["nan", "inf", "-1"])
def test_한도는_0_이상의_유한한_금액만_받는다(data_dir, capsys, value):
    """inf는 한도가 없는 것과 같아 거절한다. nan은 저장하다 '이미 있는 이름' 같은 엉뚱한 오류가 난다."""
    run("add", "민수")
    capsys.readouterr()
    assert run("limit", "민수", value) == 2 and run("add", "지연", "--limit", value) == 2
    assert [user.name for user in Database(data_dir).users()] == ["민수"]
    assert Database(data_dir).users()[0].limit_usd == DEFAULT_LIMIT_USD

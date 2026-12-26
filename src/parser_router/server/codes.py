"""접속 코드 관리. 서버가 켜져 있어도 쓸 수 있고 바로 반영된다.

    uv run python -m parser_router.server.codes add <이름> [--limit 5]   # 새 코드를 한 번 보여 준다
    uv run python -m parser_router.server.codes list
    uv run python -m parser_router.server.codes limit <이름> <금액>
"""

import argparse
import os
import secrets
import sqlite3
import sys
from pathlib import Path

from parser_router.server.config import DATA_DIR_ENV, DEFAULT_DATA_DIR
from parser_router.server.db import DEFAULT_LIMIT_USD, Database


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parser_router.server.codes", description="접속 코드와 한도(USD, 누적) 관리")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("name")
    add.add_argument("--limit", type=float, default=DEFAULT_LIMIT_USD)
    commands.add_parser("list")
    limit = commands.add_parser("limit")
    limit.add_argument("name")
    limit.add_argument("usd", type=float)
    args = parser.parse_args(argv)
    db = Database(Path(os.environ.get(DATA_DIR_ENV, DEFAULT_DATA_DIR)))
    if args.command == "add":
        code = secrets.token_hex(16)
        try:
            db.add_user(args.name, code, args.limit)
        except sqlite3.IntegrityError:
            print(f"이미 있는 이름입니다: {args.name}", file=sys.stderr)
            return 2
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
        print(f"{args.name}의 접속 코드(다시 볼 수 없습니다): {code}\n한도 ${args.limit:g}")
    elif args.command == "list":
        for user in db.users():
            print(f"{user.name}\t사용 ${user.spent_usd:.4f} / 한도 ${user.limit_usd:g}")
    else:
        try:
            found = db.set_limit(args.name, args.usd)
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
        if not found:
            print(f"없는 이름입니다: {args.name}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

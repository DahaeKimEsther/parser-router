"""`parser-router <PDF> --page N` 명령."""

import argparse
import os
import sys
from pathlib import Path

from parser_router.errors import RouterError
from parser_router.pipeline import run

KEY_NAME = "REDUCTO_API_KEY"


def load_api_key() -> str:
    """환경 변수, 없으면 현재 폴더의 `.env`에서 키를 읽는다."""
    key = os.environ.get(KEY_NAME, "")
    env_file = Path(".env")
    if not key and env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == KEY_NAME:
                key = value.strip().strip("\"'")
    if not key:
        raise RouterError(f"{KEY_NAME}가 없습니다. 환경 변수나 .env 파일에 넣으세요.")
    return key


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parser-router", description="PDF 한 페이지를 .md로 바꾼다(유료 API 호출).")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--page", type=int, required=True, help="페이지 번호(1부터)")
    parser.add_argument("--out", type=Path, default=Path("data/output"))
    args = parser.parse_args(argv)
    try:
        md_path = run(args.pdf, args.page, args.out, load_api_key())
    except RouterError as error:
        print(error, file=sys.stderr)
        return 2
    print(md_path)
    return 0

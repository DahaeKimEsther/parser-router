"""`parser-router <PDF> --page N` 명령."""

import argparse
import os
import sys
from pathlib import Path

from parser_router.errors import RouterError
from parser_router.parsers import get_parser
from parser_router.pipeline import run, run_parser

KEY_NAME = get_parser("r-1-mini").key_name


def _find_api_key(name: str) -> str:
    """환경 변수, 없으면 현재 폴더의 `.env`에서 키를 찾는다. 없으면 빈 글을 돌려준다(`.env`를 읽지 못하면 오류)."""
    key = os.environ.get(name, "")
    env_file = Path(".env")
    if not key and env_file.is_file():
        lines = None
        try:
            lines = env_file.read_text(encoding="utf-8-sig").splitlines()
        except UnicodeDecodeError:
            pass  # 원인 예외에 키 값이 담길 수 있어, except 블록 밖에서 오류를 던져 예외 체인에 남기지 않는다.
        if lines is None:
            raise RouterError(".env를 읽을 수 없습니다. .env를 UTF-8로 저장하세요.")
        for line in lines:
            found, _, value = line.partition("=")
            if found.strip() == name:
                key = value.strip().strip("\"'")
    return key


def load_api_key(name: str = KEY_NAME) -> str:
    """환경 변수, 없으면 현재 폴더의 `.env`에서 키를 읽는다."""
    key = _find_api_key(name)
    if not key:
        raise RouterError(f"{name}가 없습니다. 환경 변수나 .env 파일에 넣으세요.")
    return key


def load_api_keys(*names: str) -> list[str]:
    """유료 호출 전에 필요한 키를 한꺼번에 읽는다. 없는 키는 모두 알린다."""
    keys, missing = [], []
    for name in names:
        key = _find_api_key(name)  # .env 인코딩 오류는 "키 없음"으로 묶지 않고 그대로 올린다
        if key:
            keys.append(key)
        else:
            missing.append(name)
    if missing:
        raise RouterError(f"{', '.join(missing)}가 없습니다. 환경 변수나 .env 파일에 넣으세요.")
    return keys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parser-router", description="PDF 한 페이지를 .md로 바꾼다(유료 API 호출).")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--page", type=int, required=True, help="페이지 번호(1부터)")
    parser.add_argument("--out", type=Path, default=Path("data/output"))
    parser.add_argument("--parser", help="이 파서 하나로만 파싱하고 저장한다(Jev 판정과 재파싱 없음). 결과는 <out>/<파서 이름>/에 쓴다")
    args = parser.parse_args(argv)
    try:
        if args.parser:
            (key,) = load_api_keys(get_parser(args.parser).key_name)
            md_path = run_parser(args.pdf, args.page, args.out, args.parser, key)
        else:
            api_key, jev_key, llama_key = load_api_keys(KEY_NAME, "JEV_API_KEY", get_parser("llamaparse-agentic-plus").key_name)
            md_path = run(args.pdf, args.page, args.out, api_key, jev_key=jev_key, llama_key=llama_key)
    except RouterError as error:
        print(error, file=sys.stderr)
        return 2
    print(md_path)
    return 0

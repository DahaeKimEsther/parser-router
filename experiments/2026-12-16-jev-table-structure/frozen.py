# 실험 당시 값을 고정한 것이라 src와 연결하지 않는다. src/parser_router가 바뀌어도 이 파일은 고치지 않는다.
# 출처: src/parser_router의 decider.py(정규식), jev.py(URL·MODEL·MAX_TEXT_CHARS), pricing.py(jev_cost), cli.py(load_api_key(s)), errors.py(RouterError).
"""실험 당시 src의 값을 그대로 복사해 둔 모음."""

import os
import re
from pathlib import Path

_TABLE = re.compile(
    r"<table\b|^[ \t]*(?=[^\n]*\|)\|?(?:[ \t]*:?-+:?[ \t]*\|)*(?:[ \t]*:?-+:?)?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)

_MERGED_CELL = re.compile(r"""<t[dh]\b[^>]*\b(?:row|col)span\s*=\s*["']?\s*(?:[2-9]|[1-9]\d)""", re.IGNORECASE)

URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-1.14.0"
MAX_TEXT_CHARS = 20_000

# 입력 토큰만 과금한다 (docs.typesafe.ai/models, 2026-12-11)
_JEV_USD_PER_INPUT_TOKEN = 0.042 / 1_000_000

KEY_NAME = "REDUCTO_API_KEY"


class RouterError(Exception):
    """CLI는 이 오류를 메시지만 출력하고 종료 코드 2로 끝낸다."""


def jev_cost(input_tokens: int) -> float:
    """Jev 판정 한 번의 비용(USD)을 돌려준다."""
    return input_tokens * _JEV_USD_PER_INPUT_TOKEN


def load_api_key(name: str = KEY_NAME) -> str:
    """환경 변수, 없으면 현재 폴더의 `.env`에서 키를 읽는다."""
    key = os.environ.get(name, "")
    env_file = Path(".env")
    if not key and env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            found, _, value = line.partition("=")
            if found.strip() == name:
                key = value.strip().strip("\"'")
    if not key:
        raise RouterError(f"{name}가 없습니다. 환경 변수나 .env 파일에 넣으세요.")
    return key


def load_api_keys(*names: str) -> list[str]:
    """유료 호출 전에 필요한 키를 한꺼번에 읽는다. 없는 키는 모두 알린다."""
    keys, missing = [], []
    for name in names:
        try:
            keys.append(load_api_key(name))
        except RouterError:
            missing.append(name)
    if missing:
        raise RouterError(f"{', '.join(missing)}가 없습니다. 환경 변수나 .env 파일에 넣으세요.")
    return keys

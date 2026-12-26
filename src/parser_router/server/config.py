"""서버 설정. 제한값은 명세(`docs/2026-12-19-backend-api-spec.md`)의 제안값이며 이 파일에만 둔다."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from parser_router.cli import _find_api_key
from parser_router.parsers import PARSERS

MIN_SAMPLE_PAGES = 2  # 2쪽 미만이면 규칙을 내놓지 않는다(엔진과 같은 값)
MAX_SAMPLE_PAGES = 50  # 한 작업에서 고를 수 있는 샘플 쪽 수
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 파일당
MAX_CONCURRENT_JOBS = 2  # 동시에 도는 작업 수. 넘치면 queued로 기다린다
MAX_ITERATIONS = 3  # 반복 횟수 1~3(엔진의 MAX_ITERATIONS와 같은 값)
IMAGE_MAX_EDGE_PX = 1200  # 쪽 그림(PNG)의 긴 변. 화면용이라 원본보다 줄여 준다
POLL_INTERVAL_SECONDS = (2, 3)  # 화면이 진행 상황을 묻는 간격. 서버는 쓰지 않고 화면이 참고한다

FAKE_PAGE_DELAY_SECONDS = 0.3  # 가짜 엔진이 쪽마다 쉬는 시간

ACCESS_CODE_ENV = "PARSER_ROUTER_ACCESS_CODE"
DATA_DIR_ENV = "PARSER_ROUTER_DATA_DIR"
DEFAULT_DATA_DIR = "data/server"
JEV_KEY_NAME = "JEV_API_KEY"
ANTHROPIC_KEY_NAME = "ANTHROPIC_API_KEY"
KEY_NAMES = (*sorted({parser.key_name for parser in PARSERS.values()}), JEV_KEY_NAME, ANTHROPIC_KEY_NAME)
ENGINE_ENV = "PARSER_ROUTER_ENGINE"
ENGINES = ("fake", "real")  # 기본은 fake: 실수로 유료 API가 불리지 않게, real은 일부러 골라야 한다


@dataclass(frozen=True)
class Settings:
    access_code: str
    data_dir: Path
    engine: str = "fake"
    keys: Mapping[str, str] = field(default_factory=dict, repr=False)  # 서비스의 API 키(이름 → 값). 환경 변수나 .env에서 읽는다

    @classmethod
    def from_env(cls) -> "Settings":
        code = os.environ.get(ACCESS_CODE_ENV, "")
        if not code:
            raise RuntimeError(f"환경 변수 {ACCESS_CODE_ENV}가 없습니다. 접속 코드를 정해 주세요.")
        engine = os.environ.get(ENGINE_ENV, "fake")
        if engine not in ENGINES:
            raise RuntimeError(f"환경 변수 {ENGINE_ENV}는 {' 또는 '.join(ENGINES)}여야 합니다.")
        keys = {name: _find_api_key(name) for name in KEY_NAMES}
        return cls(code, Path(os.environ.get(DATA_DIR_ENV, DEFAULT_DATA_DIR)), engine, keys)

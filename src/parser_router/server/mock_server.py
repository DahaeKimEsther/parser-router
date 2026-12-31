"""모의 서버. `python -m parser_router.server.mock_server`로 띄운다. 기본 서버(`python -m parser_router.server`)는 항상 진짜 엔진이다.

화면 개발과 점검용이다. API 키를 읽지 않고(필요 없다), 유료 호출·요금·한도 차감이 없다.
저장 폴더는 `data/server-mock`으로 고정해 진짜 서버의 DB와 섞이지 않는다(`PARSER_ROUTER_DATA_DIR`은 쓰지 않는다).
"""

import os
from pathlib import Path

import uvicorn

from parser_router.server.app import create_app
from parser_router.server.config import ACCESS_CODE_ENV, MOCK_DATA_DIR, Settings
from parser_router.server.logs import setup_logging, uvicorn_log_config
from parser_router.server.mock_runner import MockRunner


def mock_settings() -> Settings:
    """접속 코드만 환경 변수에서 받는다. 키는 비워 두고, 저장 폴더는 고정이다."""
    code = os.environ.get(ACCESS_CODE_ENV, "")
    if not code:
        raise RuntimeError(f"환경 변수 {ACCESS_CODE_ENV}가 없습니다. 접속 코드를 정해 주세요.")
    return Settings(code, Path(MOCK_DATA_DIR))


def main() -> None:
    setup_logging()
    app = create_app(mock_settings(), MockRunner())
    # 진짜 서버(8000)와 함께 띄울 수 있게 기본 포트는 8001이고, 이 컴퓨터에서만 받는다. 프로세스는 1개다(--workers 금지).
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8001")), log_config=uvicorn_log_config())


if __name__ == "__main__":
    main()

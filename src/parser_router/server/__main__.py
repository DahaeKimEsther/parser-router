"""`python -m parser_router.server`로 서버를 띄운다. 프로세스 하나로만 띄운다(runner.py 참고)."""

import os

import uvicorn

from parser_router.server.app import create_app
from parser_router.server.config import Settings
from parser_router.server.logs import setup_logging, uvicorn_log_config


def main() -> None:
    setup_logging()
    app = create_app(Settings.from_env())
    # workers는 일부러 쓰지 않는다: 작업 스레드, 동시 작업 상한, 한도·업로드 잠금이 프로세스 안에 있어 프로세스가 둘이면 어긋난다(작업 상태는 DB에 있다).
    uvicorn.run(app, host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", "8000")), log_config=uvicorn_log_config())


if __name__ == "__main__":
    main()

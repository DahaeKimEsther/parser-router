FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
RUN pip install --no-cache-dir uv==0.13.13

WORKDIR /app
# 의존성 층: pyproject와 uv.lock이 바뀔 때만 다시 만든다. 엔진 쪽 선택 의존성(eval)과 dev는 넣지 않는다.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --extra server
COPY src ./src
RUN uv sync --frozen --no-dev --extra server

ENV PATH="/app/.venv/bin:$PATH" PARSER_ROUTER_DATA_DIR=/data
RUN useradd --system --create-home app && mkdir /data && chown app /data
USER app
VOLUME /data
EXPOSE 8000

# 프로세스 하나로만 띄운다. --workers를 쓰지 않는다(작업 스레드와 동시 상한, 한도 잠금이 프로세스 안에 있다. 작업 상태는 DB에 있다).
CMD ["python", "-m", "parser_router.server"]

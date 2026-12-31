"""API 오류. 형식은 `{"error": {"code": ..., "message": ...}}`이다. 메시지에 키·서버 경로·요청 값을 넣지 않는다."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from parser_router.errors import describe_error
from parser_router.server.logs import logger


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message


def bad_request(message: str) -> ApiError:
    return ApiError(400, "bad_request", message)


def not_found(what: str) -> ApiError:
    return ApiError(404, "not_found", f"{what}을(를) 찾을 수 없습니다.")


def conflict(message: str) -> ApiError:
    return ApiError(409, "conflict", message)


def too_large(message: str) -> ApiError:
    return ApiError(413, "too_large", message)


def _response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


_HTTP_CODES = {404: ("not_found", "없는 주소입니다."), 405: ("bad_request", "허용하지 않는 요청 방식입니다.")}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, error: ApiError):
        return _response(error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        # 기본 응답은 입력 값을 되돌려 주므로(키가 들어 있을 수 있다) 위치만 알린다.
        fields = sorted({".".join(str(part) for part in item["loc"][1:]) or "본문" for item in error.errors()})
        return _response(400, "bad_request", f"요청 값이 올바르지 않습니다: {', '.join(fields)}")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException):
        code, message = _HTTP_CODES.get(error.status_code, ("internal", "요청을 처리하지 못했습니다."))
        return _response(error.status_code, code, message)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception):
        logger.error("처리하지 못한 오류: %s", describe_error(error))  # 원인 글에 파일 이름 등이 있을 수 있어 종류와 위치만 남긴다
        return _response(500, "internal", "서버 내부 오류입니다.")

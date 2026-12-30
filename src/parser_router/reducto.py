"""Reducto REST API로 한 페이지짜리 PDF를 마크다운으로 바꾼다.

참고: https://docs.reducto.ai (upload, parse, response format)
"""

import json
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from parser_router import retry
from parser_router.errors import RouterError

BASE_URL = "https://platform.reducto.ai"
TIMEOUT_SECONDS = 300


@dataclass(frozen=True)
class Box:
    """파서가 낸 영역 상자. x, y, w, h는 쪽 크기 대비 0~1 비율(왼쪽 위 기준)이다.

    `label`은 파서가 붙인 이름 그대로다(Reducto 블록의 `type`, LlamaParse 상자의 `label`). 파서끼리 이름을 맞추지 않는다.
    """

    label: str
    x: float
    y: float
    w: float
    h: float
    confidence: float | None = None


@dataclass(frozen=True)
class ParsedPage:
    markdown: str
    # 그림 블록의 설명 글. 마크다운에는 일반 글로 섞여 있어 따로 둔다.
    figures: tuple[str, ...] = ()
    # 영역 상자. 응답에 상자가 없으면 빈 튜플이다(오류가 아니다).
    boxes: tuple[Box, ...] = ()


def _boxes(chunks: Any) -> tuple[Box, ...]:
    """블록의 `bbox`(left, top, width, height, 쪽 크기 대비 비율)를 상자로 바꾼다. 읽을 수 없는 블록은 건너뛴다."""
    boxes = []
    for chunk in chunks:
        for block in chunk.get("blocks") or []:
            try:
                bbox = block["bbox"]
                confidence = (block.get("granular_confidence") or {}).get("parse_confidence")
                boxes.append(Box(
                    str(block["type"]), float(bbox["left"]), float(bbox["top"]), float(bbox["width"]), float(bbox["height"]),
                    float(confidence) if isinstance(confidence, (int, float)) else None,
                ))
            except (KeyError, TypeError, ValueError):
                continue
    return tuple(boxes)


def _send(request: urllib.request.Request, opener: Callable) -> Any:
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise RouterError(f"Reducto 요청 실패(HTTP {error.code}): {detail}") from error
    except (OSError, ValueError) as error:  # URLError, 시간 초과, JSON이 아닌 응답
        raise RouterError(f"Reducto 요청 실패: {error}") from error


def _upload(page_pdf: bytes, api_key: str, opener: Callable) -> str:
    boundary = uuid.uuid4().hex
    # 파일 이름은 서버에서 필요 없으므로 고정값을 보낸다(원래 이름을 밖으로 보내지 않는다).
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="document.pdf"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode() + page_pdf + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        f"{BASE_URL}/upload",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    response = _send(request, opener)
    file_id = response.get("file_id") if isinstance(response, dict) else None
    if not file_id:
        raise RouterError("Reducto 업로드 응답에 file_id가 없습니다.")
    return file_id if file_id.startswith("reducto://") else f"reducto://{file_id}"


def _parsed(response: Any, opener: Callable) -> ParsedPage:
    try:
        result = response["result"]
        if result["type"] == "url":
            # 결과 URL은 서명된 외부 주소이므로 API 키를 붙이지 않는다.
            result = _send(urllib.request.Request(result["url"]), opener)
        if isinstance(result, dict) and "result" in result:
            result = result["result"]
        chunks = result["chunks"] if isinstance(result, dict) else result
        markdown = "\n\n".join(chunk["content"] for chunk in chunks)
        figures = tuple(
            block.get("content") or ""
            for chunk in chunks
            for block in chunk.get("blocks") or []
            if block.get("type") == "Figure"
        )
    except (KeyError, TypeError) as error:
        raise RouterError(f"Reducto 응답 형식을 알 수 없습니다: {error!r}") from error
    if not markdown.strip():
        raise RouterError("Reducto가 빈 결과를 돌려줬습니다.")
    return ParsedPage(markdown, figures, _boxes(chunks))


def parse_page(page_pdf: bytes, model: str, api_key: str, opener: Callable = retry.urlopen) -> ParsedPage:
    """잘라낸 한 페이지 PDF를 업로드해 `model`로 파싱한다."""
    file_id = _upload(page_pdf, api_key, opener)
    payload = {"input": file_id, "settings": {"model": model}}
    request = urllib.request.Request(
        f"{BASE_URL}/parse",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    return _parsed(_send(request, opener), opener)

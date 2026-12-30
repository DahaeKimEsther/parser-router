"""LlamaParse API v2(Agentic Plus)로 한 페이지짜리 PDF를 마크다운으로 바꾼다.

참고: https://developers.llamaindex.ai/llamaparse/parse/guides/api-reference/ , .../guides/tiers/
"""

import json
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from typing import Any

from parser_router import retry
from parser_router.errors import RouterError
from parser_router.reducto import Box

BASE_URL = "https://api.cloud.llamaindex.ai/api/v2/parse"
CONFIGURATION = {"tier": "agentic_plus", "version": "latest"}
TIMEOUT_SECONDS = 300
POLL_SECONDS = 2


def _send(request: urllib.request.Request, opener: Callable) -> Any:
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise RouterError(f"LlamaParse 요청 실패(HTTP {error.code}): {detail}") from error
    except (OSError, ValueError) as error:
        raise RouterError(f"LlamaParse 요청 실패: {error}") from error


def _upload(page_pdf: bytes, api_key: str, opener: Callable) -> str:
    boundary = uuid.uuid4().hex
    # 파일 이름은 고정값을 보낸다(원래 이름을 밖으로 보내지 않는다).
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="configuration"\r\n\r\n'
        f"{json.dumps(CONFIGURATION)}\r\n"
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="document.pdf"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode() + page_pdf + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        f"{BASE_URL}/upload",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    response = _send(request, opener)
    job_id = response.get("id") if isinstance(response, dict) else None
    if not job_id:
        raise RouterError("LlamaParse 업로드 응답에 id가 없습니다.")
    return job_id


def boxes_of(response: dict) -> tuple[Box, ...]:
    """완료 응답의 `items`에서 영역 상자를 뽑아 쪽 크기 대비 비율로 바꾼다. 없거나 읽을 수 없으면 빈 튜플이다.

    좌표는 page point이고 쪽 크기는 `page_width`, `page_height`(같은 쪽의 `items.pages[]`)다. 쪽 크기를 알 수 없으면
    비율로 바꿀 수 없으므로 그 쪽의 상자는 만들지 않는다(point 값을 그대로 저장하면 Reducto의 비율과 섞여 잘못 겹쳐 보인다).
    라벨이 없는 상자는 항목의 `type`을 쓴다(공식 문서 예시의 `bbox`에는 x, y, w, h만 있다). 묶음 항목(목록, 머리글 등)은 안의 항목을 꺼낸다.
    """
    boxes: list[Box] = []

    def walk(items, width: float, height: float) -> None:
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("items"):
                walk(item["items"], width, height)
                continue
            for box in item.get("bbox") or []:
                try:
                    confidence = box.get("confidence")
                    boxes.append(Box(
                        str(box.get("label") or item["type"]), float(box["x"]) / width, float(box["y"]) / height,
                        float(box["w"]) / width, float(box["h"]) / height,
                        float(confidence) if isinstance(confidence, (int, float)) else None,
                    ))
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue

    try:
        for page in (response.get("items") or {}).get("pages") or []:
            width, height = page.get("page_width"), page.get("page_height")
            if isinstance(width, (int, float)) and isinstance(height, (int, float)) and width > 0 and height > 0:
                walk(page.get("items") or [], float(width), float(height))
    except (AttributeError, TypeError):
        return ()
    return tuple(boxes)


def parse_page(
    page_pdf: bytes,
    api_key: str,
    opener: Callable = retry.urlopen,
    sleep: Callable = time.sleep,
    on_job: Callable[[str], None] = lambda job_id: None,
    job_id: str | None = None,
    on_result: Callable[[dict], None] = lambda response: None,
) -> str:
    """업로드해 작업을 만들고, 끝날 때까지 기다려 마크다운을 돌려준다.

    작업이 만들어지면 바로 `on_job(작업 ID)`를 부른다. 그 뒤에 실패해도 과금된 작업을 다시 조회할 수 있게 하기 위해서다.
    `job_id`를 주면 업로드하지 않고 그 작업의 결과만 조회한다.
    완료 응답 원본(요소별 상자 `items` 포함)은 `on_result`로 넘긴다.
    """
    if not api_key:
        raise RouterError("LLAMA_CLOUD_API_KEY가 없습니다. 환경 변수나 .env 파일에 넣으세요.")
    if job_id is None:
        job_id = _upload(page_pdf, api_key, opener)
        on_job(job_id)
    request = urllib.request.Request(f"{BASE_URL}/{job_id}?expand=markdown,items", headers={"Authorization": f"Bearer {api_key}"})
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while True:
        try:
            response = _send(request, opener)
        except RouterError as error:
            raise RouterError(f"{error} (작업 {job_id})") from error
        try:
            status = response["job"]["status"]
            if status == "COMPLETED":
                markdown = "\n\n".join(page["markdown"] for page in response["markdown"]["pages"])
                break
        except (KeyError, TypeError) as error:
            raise RouterError(f"LlamaParse 응답 형식을 알 수 없습니다(작업 {job_id}): {error!r}") from error
        if status in ("FAILED", "CANCELLED"):
            raise RouterError(f"LlamaParse 작업 {status}(작업 {job_id}): {response['job'].get('error_message')}")
        if time.monotonic() >= deadline:
            raise RouterError(f"LlamaParse 작업이 {TIMEOUT_SECONDS}초 안에 끝나지 않았습니다(작업 {job_id}).")
        sleep(POLL_SECONDS)
    if not markdown.strip():
        raise RouterError(f"LlamaParse가 빈 결과를 돌려줬습니다(작업 {job_id}).")
    on_result(response)
    return markdown

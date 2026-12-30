"""서비스가 "요청이 너무 많다"(HTTP 429)며 거절하면 잠시 뒤 다시 보낸다. 거절된 요청은 처리되지 않았으므로 다시 보내도 된다."""

import logging
import time
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

RETRY_SECONDS = (2, 4, 8)  # 다시 보내기 전에 기다리는 시간. 다 쓰고도 거절되면 오류를 그대로 낸다


def urlopen(request: urllib.request.Request, *, timeout: float):
    for seconds in RETRY_SECONDS:
        try:
            return urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise
            logger.warning("요청이 거절됐습니다(429). %d초 뒤 다시 보냅니다", seconds)
            time.sleep(seconds)
    return urllib.request.urlopen(request, timeout=timeout)

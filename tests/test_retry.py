import io
import urllib.error
import urllib.request

import pytest

from parser_router import retry


def fake(monkeypatch, codes):
    calls, waits = [], []

    def urlopen(request, timeout):
        calls.append(1)
        if codes:
            raise urllib.error.HTTPError("u", codes.pop(0), "no", {}, io.BytesIO(b""))
        return "ok"

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(retry.time, "sleep", waits.append)
    return calls, waits


def test_429는_기다렸다가_다시_보낸다(monkeypatch):
    calls, waits = fake(monkeypatch, [429, 429])
    assert retry.urlopen(urllib.request.Request("https://example.com"), timeout=1) == "ok"
    assert len(calls) == 3 and waits == [2, 4]


@pytest.mark.parametrize(("codes", "tries"), [([401], 1), ([429] * 4, 4)])
def test_다른_오류는_바로_내고_계속_거절되면_포기한다(monkeypatch, codes, tries):
    calls, _ = fake(monkeypatch, codes)
    with pytest.raises(urllib.error.HTTPError):
        retry.urlopen(urllib.request.Request("https://example.com"), timeout=1)
    assert len(calls) == tries

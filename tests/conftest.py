"""모든 테스트가 쓰는 fixture."""

import pytest


@pytest.fixture
def sequential(monkeypatch):
    """쪽을 하나씩 처리한다. 호출 차례를 정해 두고 확인하는 테스트용."""
    monkeypatch.setattr("parser_router.sampling.MAX_PAGES_PER_JOB", 1)
